"""Paso 1: recorre las carpetas de origen sin abrir los Excel, clasifica y registra cada archivo como lote.

Un archivo se vuelve a leer solo si cambió (tamaño o fecha distintos y, si es así, huella SHA-256 distinta).
Nunca se modifica, mueve ni borra nada en las carpetas de origen.
"""
import datetime as dt
import hashlib
import os
from dataclasses import dataclass
from pathlib import Path

from .normalizar import texto


@dataclass
class Archivo:
    raiz: str
    ruta: Path
    rel_norm: str
    tamano: int
    mtime: dt.datetime
    familias: list
    prioridad: int
    version: str


def sha256(ruta: Path, bloque=4 * 1024 * 1024) -> str:
    h = hashlib.sha256()
    with open(ruta, "rb") as f:          # apertura de solo lectura
        while True:
            b = f.read(bloque)
            if not b:
                break
            h.update(b)
    return h.hexdigest()


def recorrer(cfg):
    """Devuelve (archivos_candidatos, excluidos) sin leer el contenido."""
    candidatos, excluidos = [], []
    for raiz, base in cfg.raices.items():
        if raiz == "entrada_json" or not base:
            continue
        base = Path(base)
        if not base.exists():
            raise SystemExit(f"No encuentro la carpeta {base}. ¿Está abierto Google Drive para escritorio?")
        for dirpath, _dirs, files in os.walk(base):
            for nombre in files:
                p = Path(dirpath) / nombre
                if p.suffix.lower() not in cfg.extensiones:
                    continue
                rel = texto(str(p.relative_to(base)).replace("\\", "/"))
                rel_full = "/" + rel
                if cfg.excluido(rel_full):
                    excluidos.append((raiz, p))
                    continue
                fams = [f for f in cfg.familias if f.aplica_a_ruta(raiz, rel_full)]
                if not fams:
                    continue
                st = p.stat()
                prio, ver = cfg.precedencia_de(rel_full)
                candidatos.append(Archivo(raiz, p, rel_full, st.st_size,
                                          dt.datetime.fromtimestamp(st.st_mtime), fams, prio, ver))
    return candidatos, excluidos


def registrar(con, cfg, corrida_id, archivos, completo=False, log=print):
    """Registra lotes nuevos o cambiados en dw.meta_lote. Devuelve la lista de (lote_id, Archivo) por extraer."""
    por_extraer = []
    with con.cursor() as cur:
        for a in archivos:
            ubic = str(a.ruta)
            cur.execute("SELECT tamano, mtime, sha256 FROM control.archivo_visto WHERE ubicacion = %s", (ubic,))
            visto = cur.fetchone()
            if visto and not completo and visto[0] == a.tamano and visto[1] == a.mtime:
                continue                      # sin cambios: ni siquiera se recalcula la huella
            h = sha256(a.ruta)
            cur.execute("""INSERT INTO control.archivo_visto (ubicacion, tamano, mtime, sha256, visto_en)
                           VALUES (%s,%s,%s,%s, now())
                           ON CONFLICT (ubicacion) DO UPDATE SET tamano=EXCLUDED.tamano, mtime=EXCLUDED.mtime,
                                  sha256=EXCLUDED.sha256, visto_en=now()""", (ubic, a.tamano, a.mtime, h))
            cur.execute("SELECT lote_id, ubicacion, estado_carga FROM dw.meta_lote WHERE sha256 = %s", (h,))
            existe = cur.fetchone()
            if existe and not completo:
                if existe[1] != ubic:
                    log(f"  duplicado exacto de otro archivo, se omite: {a.rel_norm}")
                continue
            if existe and completo:
                por_extraer.append((existe[0], a))
                continue
            # Si la misma ruta tenía otra versión, esa versión queda reemplazada
            cur.execute("""UPDATE dw.meta_lote SET estado_carga = 'REEMPLAZADO'
                           WHERE ubicacion = %s AND estado_carga <> 'REEMPLAZADO' RETURNING lote_id""", (ubic,))
            for (viejo,) in cur.fetchall():
                cur.execute("SELECT control.borrar_lote(%s)", (viejo,))
                log(f"  archivo corregido, se reemplaza la carga anterior (lote {viejo}): {a.rel_norm}")
            cur.execute("""INSERT INTO dw.meta_lote (tipo_fuente, sistema_origen, contrato, contrato_version, ubicacion,
                               carpeta, sha256, recibido_en, version_regla, estado_carga)
                           VALUES ('EXCEL', %s, %s, 'excel', %s, %s, %s, %s, %s, 'PENDIENTE') RETURNING lote_id""",
                        (a.familias[0].sistema_origen, ",".join(f.id for f in a.familias)[:60], ubic,
                         a.raiz, h, a.mtime, a.version))
            lote_id = cur.fetchone()[0]
            cur.execute("INSERT INTO control.lote_prioridad VALUES (%s,%s) ON CONFLICT (lote_id) DO UPDATE SET prioridad = EXCLUDED.prioridad",
                        (lote_id, a.prioridad))
            por_extraer.append((lote_id, a))
    con.commit()
    return por_extraer
