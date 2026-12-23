"""Extracción dirigida del pago quincenal 2024 que quedó OMITIDO (formatos que el ETL no reconocía).

Por qué existe: los archivos de LIQUIDACION 2024\\PAGO QUINCENAL ya están registrados como lotes OMITIDO. Una corrida
incremental no los vuelve a abrir porque no cambiaron, y una corrida --completo relee todo el Drive.
Este script abre solo esos lotes y copia a raw únicamente las hojas de las familias `liq_2024_*`
(config/familias.yaml). Un lote que aporte hojas pasa de OMITIDO a EXTRAIDO. Solo lectura sobre el Drive.

Uso:  .venv\\Scripts\\python.exe scripts\\maintenance\\extraer_liquidacion_2024.py [--simular]
"""
import ctypes
import json
import sys
from pathlib import Path

RAIZ_PIPELINE = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(RAIZ_PIPELINE / "src"))
from ihungo_etl import cli, config, db, extractor, lector_excel  # noqa: E402
from ihungo_etl.normalizar import texto  # noqa: E402

ES_CONTINUOUS, ES_SYSTEM_REQUIRED = 0x80000000, 0x00000001
RAIZ = "liquidaciones"


def lotes_omitidos(con, cfg, fams):
    """(lote_id, ruta, rel_norm, familias aplicables) de los lotes OMITIDO del pago quincenal 2024."""
    base = Path(cfg.raices[RAIZ])
    filas = con.execute("""SELECT lote_id, ubicacion FROM dw.meta_lote
                           WHERE estado_carga = 'OMITIDO' AND ubicacion ILIKE %s ORDER BY ubicacion""",
                        ("%LIQUIDACION 2024%PAGO QUINCENAL%",)).fetchall()
    out = []
    for lote, ubic in filas:
        ruta = Path(ubic)
        rel = "/" + texto(str(ruta.relative_to(base)).replace("\\", "/"))
        fa = [f for f in fams if f.aplica_a_ruta(RAIZ, rel)]
        if fa:
            out.append((lote, ruta, rel, fa))
    return out


def extraer(con, cfg, corrida_id, lote, ruta, rel, fams, log):
    total = 0
    try:
        wb = lector_excel.abrir(ruta)
        hojas = lector_excel.detectar(wb, fams, cfg.lectura["filas_busqueda_encabezado"])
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
                               VALUES (%s,%s,%s,%s,%s)""", (corrida_id, lote, tabla, "fact_liquidacion", n))
                total += n
                log(f"    {h.nombre!r} -> {tabla} [{h.familia.id}]: {n} filas")
            if hojas:
                fams_txt = ",".join(sorted({h.familia.id for h in hojas}))
                cur.execute("""UPDATE dw.meta_lote SET estado_carga = 'EXTRAIDO', filas_recibidas = %s,
                                 contrato = left(contrato || ',' || %s, 60)
                               WHERE lote_id = %s""", (total, fams_txt, lote))
        con.commit()
    except Exception as e:  # un archivo dañado no detiene la extracción; el lote queda como estaba
        con.rollback()
        with con.cursor() as cur:
            cur.execute("""INSERT INTO gobierno.incidente (corrida_id, lote_id, tipo, severidad, descripcion, dominio)
                           VALUES (%s,%s,'CONTRATO','ALERTA',%s,'Liquidación')""",
                        (corrida_id, lote, f"No se pudo leer (pago 2024) {rel}: {str(e)[:300]}"))
        con.commit()
        log(f"    ERROR leyendo: {e}")
    return total


def main():
    simular = "--simular" in sys.argv
    config.cargar_env()
    cfg = config.cargar()
    fams = [f for f in cfg.familias if f.id.startswith("liq_2024_")]
    con = db.conectar()
    lotes = lotes_omitidos(con, cfg, fams)
    cli.log(f"{len(lotes)} lotes OMITIDO del pago quincenal 2024 con formato aplicable ({len(fams)} formatos)")
    if simular:
        for lote, _r, rel, fa in lotes:
            cli.log(f"  {lote:>5} {','.join(f.id for f in fa)[:60]:<60} {rel}")
        return 0
    ctypes.windll.kernel32.SetThreadExecutionState(ES_CONTINUOUS | ES_SYSTEM_REQUIRED)
    try:
        corrida_id = con.execute("""INSERT INTO control.corrida (modo, version_etl, version_modelo)
                                    VALUES ('LIQ_2024', %s, %s) RETURNING corrida_id""",
                                 (cfg.version_etl, cfg.version_modelo)).fetchone()[0]
        con.commit()
        cli.log(f"Corrida {corrida_id} (LIQ_2024): extracción dirigida")
        filas = 0
        for i, (lote, ruta, rel, fa) in enumerate(lotes, 1):
            cli.log(f"  [{i}/{len(lotes)}] {rel}")
            filas += extraer(con, cfg, corrida_id, lote, ruta, rel, fa, cli.log)
        n_ok = con.execute("SELECT count(*) FROM dw.meta_lote WHERE lote_id = ANY(%s) AND estado_carga = 'EXTRAIDO'",
                           ([x[0] for x in lotes],)).fetchone()[0]
        con.execute("""UPDATE control.corrida SET fin = now(), lotes_leidos = %s, lotes_cargados = %s, estado = 'OK'
                       WHERE corrida_id = %s""", (len(lotes), n_ok, corrida_id))
        con.commit()
        cli.log(f"{n_ok} de {len(lotes)} lotes con hojas; {filas:,} filas copiadas a raw".replace(",", "."))
    finally:
        ctypes.windll.kernel32.SetThreadExecutionState(ES_CONTINUOUS)
    return 0


if __name__ == "__main__":
    sys.exit(main())
