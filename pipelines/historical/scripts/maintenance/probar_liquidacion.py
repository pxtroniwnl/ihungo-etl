"""Corrida corta de liquidación: rehace solo la liquidación (paso 30, su cuarentena, tiendas y asociados nuevos,
fact_liquidacion) y las vistas del mart, sin la transformación completa (~1 h). Una sola transacción.
Pedidos, turnos y facturación no se tocan. La transformación completa vuelve a hacer todo esto igual.

Uso:  .venv\\Scripts\\python.exe scripts\\maintenance\\probar_liquidacion.py
"""
import sys
import time
from pathlib import Path

RAIZ_PIPELINE = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(RAIZ_PIPELINE / "src"))
from ihungo_etl import config, db  # noqa: E402

TABLAS_LIQ = ("'raw.liq_quincenal', 'raw.liq_quincenal_2024_domi', 'raw.liq_quincenal_2024_alis', "
              "'raw.liq_quincenal_2024_total'")


def reemplazar(sql: str, params: dict) -> str:
    for k, v in params.items():
        sql = sql.replace("{{" + k + "}}", str(v))
    return sql


def entre(ruta: Path, desde: str, hasta: str | None = None) -> str:
    texto = ruta.read_text(encoding="utf-8")
    ini = texto.index(desde)
    fin = texto.index(hasta, ini) if hasta else len(texto)
    return texto[ini:fin]


def paso(con, nombre, sql):
    t = time.time()
    print(f"-> {nombre}", end="", flush=True)
    with con.cursor() as cur:
        cur.execute(sql)
        cur.execute("RESET search_path")
    print(f" ({time.time() - t:.0f} s)", flush=True)


def main():
    config.cargar_env()
    cfg = config.cargar()
    con = db.conectar()
    db.exigir_solo_historico(con)
    corrida = con.execute("SELECT max(corrida_id) FROM control.corrida").fetchone()[0]
    params = {"corrida_id": corrida, "max_pct_cuarentena": cfg.calidad["max_pct_cuarentena_lote"],
              "tolerancia_cop": cfg.calidad["tolerancia_conciliacion_cop"],
              "tolerancia_pct": cfg.calidad["tolerancia_conciliacion_pct"]}
    antes = con.execute("SELECT (SELECT count(*) FROM dw.dim_asociado), (SELECT count(*) FROM dw.dim_pdv)").fetchone()
    paso(con, "30_stg_liquidacion.sql", reemplazar((db.ruta_sql("30_stg_liquidacion.sql")).read_text(encoding="utf-8"), params))
    # Cuarentena: solo la parte de liquidación (los ALTER de turno/pedido fallarían: esas columnas ya existen)
    paso(con, "cuarentena de liquidación",
         entre(db.ruta_sql("40_cuarentena.sql"), "ALTER TABLE stg.liquidacion", "ALTER TABLE stg.turno")
         + f"\nDELETE FROM cuarentena.fila WHERE tabla_raw IN ({TABLAS_LIQ});\n"
         + "INSERT INTO cuarentena.fila (corrida_id, lote_id, tabla_raw, hoja, fila, regla, motivo)\n"
         + f"SELECT {corrida}, lote_id, tabla_raw, hoja, fila, split_part(motivo, '|', 1), split_part(motivo, '|', 2)\n"
         + "FROM stg.liquidacion WHERE motivo IS NOT NULL;")
    paso(con, "33_stg_pdv.sql", reemplazar((db.ruta_sql("33_stg_pdv.sql")).read_text(encoding="utf-8"), params))
    paso(con, "50_dimensiones.sql", reemplazar((db.ruta_sql("50_dimensiones.sql")).read_text(encoding="utf-8"), params))
    paso(con, "fact_liquidacion", "SET search_path = dw;\n" + reemplazar(
        entre(db.ruta_sql("70_hechos.sql"), "-- ================================================================ fact_liquidacion",
              "-- ================================================================ fact_facturacion"), params))
    paso(con, "90_mart.sql", reemplazar((db.ruta_sql("90_mart.sql")).read_text(encoding="utf-8"), params))
    paso(con, "04_catalogo.sql + 05_permisos.sql",
         (db.ruta_sql("04_catalogo.sql")).read_text(encoding="utf-8").replace("BEGIN;", "").replace("COMMIT;", "")
         + (db.ruta_sql("05_permisos.sql")).read_text(encoding="utf-8").replace("BEGIN;", "").replace("COMMIT;", ""))
    con.commit()
    despues = con.execute("SELECT (SELECT count(*) FROM dw.dim_asociado), (SELECT count(*) FROM dw.dim_pdv)").fetchone()
    print(f"\nAsociados nuevos: {despues[0] - antes[0]}; versiones de tienda nuevas: {despues[1] - antes[1]}")
    for titulo, q in [
        ("Liquidación 2024 por mes (millones)",
         "SELECT to_char(d.fecha, 'YYYY-MM'), count(*), round(sum(valor_pagado)/1e6, 1) FROM dw.fact_liquidacion l "
         "JOIN dw.dim_fecha d USING (fecha_id) WHERE d.anio = 2024 GROUP BY 1 ORDER BY 1"),
        ("Cuarentena de liquidación por regla",
         "SELECT split_part(motivo, '|', 1), count(*) FROM stg.liquidacion WHERE motivo IS NOT NULL GROUP BY 1 ORDER BY 2 DESC"),
        ("Cuadre anual por cliente (millones)",
         "SELECT anio, cliente, round(sum(facturado)/1e6, 1), round(sum(pagado)/1e6, 1), round(sum(margen)/1e6, 1) "
         "FROM mart.vw_cuadre_anual WHERE anio BETWEEN 2024 AND 2026 GROUP BY 1, 2 ORDER BY 1, 3 DESC"),
    ]:
        print(f"\n== {titulo}")
        for fila in con.execute(q).fetchall():
            print("  ", " | ".join(str(x) for x in fila))
    return 0


if __name__ == "__main__":
    sys.exit(main())
