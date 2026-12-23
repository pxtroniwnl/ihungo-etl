"""Extracción dirigida de las hojas de facturación (formatos con destino fact_facturacion).

Por qué existe: los archivos de HISTORICO FACTURACION ya están registrados (OMITIDO o EXTRAIDO por otra familia).
Una corrida incremental no los vuelve a abrir porque no cambiaron, y una corrida --completo relee 24 GB.
Este script abre solo los archivos que pueden traer facturación y copia a raw únicamente las hojas de los
formatos de facturación, sin tocar lo que ese mismo archivo ya aportó a otras tablas raw.

  - Lote existente: conserva su estado (OK/EXTRAIDO); si estaba OMITIDO pasa a EXTRAIDO.
  - Archivo nuevo (p. ej. .xls que antes no se miraba): se registra como lote nuevo, igual que en el inventario.
Solo lectura sobre el Drive.

Uso:  .venv\\Scripts\\python.exe scripts\\maintenance\\extraer_facturacion.py [--simular]
"""
import ctypes
import json
import sys
from pathlib import Path

RAIZ_PIPELINE = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(RAIZ_PIPELINE / "src"))
from ihungo_etl import cli, config, db, extractor, inventario, lector_excel  # noqa: E402

ES_CONTINUOUS, ES_SYSTEM_REQUIRED = 0x80000000, 0x00000001


def familias_facturacion(cfg):
    return [f for f in cfg.familias if "fact_facturacion" in f.destino]


def candidatos(cfg, fams):
    """Archivos de las raíces donde aplica algún formato de facturación (usa las mismas reglas del inventario)."""
    ids = {f.id for f in fams}
    todos, _ = inventario.recorrer(cfg)
    out = []
    for a in todos:
        fa = [f for f in a.familias if f.id in ids]
        if fa:
            a.familias = fa
            out.append(a)
    return out


def lote_de(cur, cfg, corrida_id, a):
    """lote_id vigente del archivo; si no existe lo registra (como inventario.registrar)."""
    cur.execute("""SELECT lote_id, estado_carga FROM dw.meta_lote
                   WHERE ubicacion = %s AND estado_carga NOT IN ('REEMPLAZADO') ORDER BY lote_id DESC LIMIT 1""",
                (str(a.ruta),))
    r = cur.fetchone()
    if r:
        return r[0], r[1]
    h = inventario.sha256(a.ruta)
    cur.execute("""INSERT INTO control.archivo_visto (ubicacion, tamano, mtime, sha256, visto_en) VALUES (%s,%s,%s,%s, now())
                   ON CONFLICT (ubicacion) DO UPDATE SET tamano=EXCLUDED.tamano, mtime=EXCLUDED.mtime,
                   sha256=EXCLUDED.sha256, visto_en=now()""", (str(a.ruta), a.tamano, a.mtime, h))
    cur.execute("SELECT lote_id, estado_carga FROM dw.meta_lote WHERE sha256 = %s ORDER BY lote_id LIMIT 1", (h,))
    r = cur.fetchone()
    if r:  # copia exacta de otro archivo: se usa el mismo lote, la regla de versiones la descarta
        return r[0], r[1]
    cur.execute("""INSERT INTO dw.meta_lote (tipo_fuente, sistema_origen, contrato, contrato_version, ubicacion,
                       carpeta, sha256, recibido_en, version_regla, estado_carga)
                   VALUES ('EXCEL', %s, %s, 'excel', %s, %s, %s, %s, %s, 'PENDIENTE') RETURNING lote_id""",
                (a.familias[0].sistema_origen, ",".join(f.id for f in a.familias)[:60], str(a.ruta),
                 a.raiz, h, a.mtime, a.version))
    lote = cur.fetchone()[0]
    cur.execute("INSERT INTO control.lote_prioridad VALUES (%s,%s) ON CONFLICT (lote_id) DO UPDATE SET prioridad = EXCLUDED.prioridad",
                (lote, a.prioridad))
    return lote, "PENDIENTE"


def extraer(con, cfg, corrida_id, a, log):
    with con.cursor() as cur:
        lote, estado = lote_de(cur, cfg, corrida_id, a)
    con.commit()
    total = 0
    try:
        wb = lector_excel.abrir(a.ruta)
        hojas = lector_excel.detectar(wb, a.familias, cfg.lectura["filas_busqueda_encabezado"])
        with con.cursor() as cur:
            for h in hojas:
                tabla = h.familia.tabla_raw
                extractor.asegurar_tabla(cur, tabla)
                cur.execute(f"DELETE FROM {tabla} WHERE lote_id = %s AND hoja = %s", (lote, h.nombre[:120]))
                n = 0
                with cur.copy(f"COPY {tabla} (lote_id, hoja, fila, datos) FROM STDIN") as cp:
                    for nfila, reg in lector_excel.filas(wb, h, cfg.lectura["max_filas_vacias_seguidas"]):
                        cp.write_row((lote, h.nombre[:120], nfila, json.dumps(reg, ensure_ascii=False)))
                        n += 1
                cur.execute("""INSERT INTO gobierno.linaje (corrida_id, lote_id, tabla_raw, tabla_destino, filas_insertadas)
                               VALUES (%s,%s,%s,%s,%s)""", (corrida_id, lote, tabla, "fact_facturacion", n))
                total += n
                log(f"    {h.nombre!r} -> {tabla}: {n} filas")
            if hojas:
                fams = ",".join(sorted({h.familia.id for h in hojas}))
                cur.execute("""UPDATE dw.meta_lote SET
                                 estado_carga = CASE WHEN estado_carga IN ('OMITIDO', 'PENDIENTE') THEN 'EXTRAIDO' ELSE estado_carga END,
                                 filas_recibidas = coalesce(filas_recibidas, 0) + %s,
                                 contrato = left(CASE WHEN contrato LIKE %s THEN contrato ELSE contrato || ',' || %s END, 60)
                               WHERE lote_id = %s""", (total, f"%{fams}%", fams, lote))
            elif estado == "PENDIENTE":
                cur.execute("UPDATE dw.meta_lote SET estado_carga = 'OMITIDO', filas_recibidas = 0 WHERE lote_id = %s", (lote,))
        con.commit()
    except Exception as e:  # un archivo dañado no detiene la extracción
        con.rollback()
        with con.cursor() as cur:
            cur.execute("""INSERT INTO gobierno.incidente (corrida_id, lote_id, tipo, severidad, descripcion, dominio)
                           VALUES (%s,%s,'CONTRATO','ALERTA',%s,'Facturación')""",
                        (corrida_id, lote, f"No se pudo leer (facturación) {a.rel_norm}: {str(e)[:300]}"))
            if estado == "PENDIENTE":
                cur.execute("UPDATE dw.meta_lote SET estado_carga = 'RECHAZADO' WHERE lote_id = %s", (lote,))
        con.commit()
        log(f"    ERROR leyendo: {e}")
    return total


def main():
    simular = "--simular" in sys.argv
    config.cargar_env()
    cfg = config.cargar()
    fams = familias_facturacion(cfg)
    arch = candidatos(cfg, fams)
    cli.log(f"{len(arch)} archivos con posible facturación ({len(fams)} formatos)")
    if simular:
        for a in arch:
            cli.log(f"  {','.join(f.id for f in a.familias):<40} {a.rel_norm}")
        return 0
    ctypes.windll.kernel32.SetThreadExecutionState(ES_CONTINUOUS | ES_SYSTEM_REQUIRED)
    try:
        con = db.conectar()
        corrida_id = con.execute("""INSERT INTO control.corrida (modo, version_etl, version_modelo)
                                    VALUES ('FACTURACION', %s, %s) RETURNING corrida_id""",
                                 (cfg.version_etl, cfg.version_modelo)).fetchone()[0]
        con.commit()
        cli.log(f"Corrida {corrida_id} (FACTURACION): extracción dirigida")
        filas = 0
        for i, a in enumerate(arch, 1):
            cli.log(f"  [{i}/{len(arch)}] {a.rel_norm}")
            filas += extraer(con, cfg, corrida_id, a, cli.log)
        con.execute("UPDATE control.corrida SET fin = now(), lotes_leidos = %s, estado = 'OK' WHERE corrida_id = %s",
                    (len(arch), corrida_id))
        con.commit()
        cli.log(f"{filas:,} filas de facturación copiadas a raw".replace(",", "."))
    finally:
        ctypes.windll.kernel32.SetThreadExecutionState(ES_CONTINUOUS)
    return 0


if __name__ == "__main__":
    sys.exit(main())
