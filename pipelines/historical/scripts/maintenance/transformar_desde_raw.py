"""Corre solo los pasos 3-9 (transformación) sobre lo que ya está en raw, sin leer Excel.
Mantiene el PC despierto mientras dura."""
import ctypes
import sys

from ihungo_etl import cli, config, db

ES_CONTINUOUS, ES_SYSTEM_REQUIRED = 0x80000000, 0x00000001
ctypes.windll.kernel32.SetThreadExecutionState(ES_CONTINUOUS | ES_SYSTEM_REQUIRED)
try:
    config.cargar_env()
    cfg = config.cargar()
    con = db.conectar()
    db.exigir_solo_historico(con)
    corrida_id = con.execute("""INSERT INTO control.corrida (modo, version_etl, version_modelo)
                                VALUES ('DESDE_RAW', %s, %s) RETURNING corrida_id""",
                             (cfg.version_etl, cfg.version_modelo)).fetchone()[0]
    con.commit()
    cli.log(f"Corrida {corrida_id} (DESDE_RAW): pasos 3 a 9 sobre raw")
    try:
        cli.transformar(con, cfg, corrida_id)
    except Exception:
        con.rollback()
        con.execute("UPDATE control.corrida SET fin = now(), estado = 'FALLIDA' WHERE corrida_id = %s", (corrida_id,))
        con.commit()
        raise
    estado = cli.cerrar_corrida(con, corrida_id, 0)
    cli.log(f"Corrida {corrida_id} terminada: {estado}")
    cli.resumen(con, corrida_id)
finally:
    ctypes.windll.kernel32.SetThreadExecutionState(ES_CONTINUOUS)
sys.exit(0)
