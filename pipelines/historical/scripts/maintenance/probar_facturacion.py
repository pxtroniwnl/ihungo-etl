"""Corre solo la parte de facturación de la transformación (paso 34 + carga de fact_facturacion + vistas del mart)
y muestra el cuadre facturado vs liquidado. Sirve para revisar las reglas sin correr la transformación completa (~1 h).
La transformación completa vuelve a hacer todo esto igual.

Uso:  .venv\\Scripts\\python.exe scripts\\maintenance\\probar_facturacion.py
"""
import sys
from pathlib import Path

RAIZ_PIPELINE = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(RAIZ_PIPELINE / "src"))
from ihungo_etl import config, db  # noqa: E402


def seccion(ruta: Path, marca: str) -> str:
    texto = ruta.read_text(encoding="utf-8")
    return "SET search_path = dw;\n" + texto[texto.index(marca):]


def main():
    config.cargar_env()
    cfg = config.cargar()
    con = db.conectar()
    db.exigir_solo_historico(con)
    corrida = con.execute("SELECT max(corrida_id) FROM control.corrida").fetchone()[0]
    params = {"corrida_id": corrida, "max_pct_cuarentena": cfg.calidad["max_pct_cuarentena_lote"],
              "tolerancia_cop": cfg.calidad["tolerancia_conciliacion_cop"],
              "tolerancia_pct": cfg.calidad["tolerancia_conciliacion_pct"]}
    util = (db.ruta_sql("03_control_util.sql")).read_text(encoding="utf-8")
    ini = util.index("-- ------------------------------------------------------------------ facturación")
    fin = util.index("-- Deja pasar un número")
    with con.cursor() as cur:
        cur.execute(util[ini:fin])          # funciones util.*_factura (idempotentes)
    for nombre in ("06_semillas.sql", "34_stg_facturacion.sql"):
        print("->", nombre, flush=True)
        db.ejecutar_archivo(con, db.ruta_sql(nombre), params)
    print("-> fact_facturacion", flush=True)
    sql = seccion(db.ruta_sql("70_hechos.sql"), "-- ================================================================ fact_facturacion")
    with con.cursor() as cur:
        cur.execute(sql)
    print("-> mart", flush=True)
    db.ejecutar_archivo(con, db.ruta_sql("90_mart.sql"), params)
    con.commit()
    for titulo, q in [
        ("Filas de stg.facturacion por motivo", "SELECT coalesce(motivo, '(se carga)'), count(*), round(sum(valor)/1e6, 1) FROM stg.facturacion GROUP BY 1 ORDER BY 2 DESC"),
        ("Cuadre anual por cliente (millones)", "SELECT anio, cliente, round(sum(facturado)/1e6, 1) fact, round(sum(pagado)/1e6, 1) pag, round(sum(margen)/1e6, 1) margen FROM mart.vw_cuadre_anual WHERE anio BETWEEN 2024 AND 2026 GROUP BY 1, 2 ORDER BY 1, 3 DESC"),
    ]:
        print(f"\n== {titulo}")
        for fila in con.execute(q).fetchall():
            print("  ", " | ".join(str(x) for x in fila))
    return 0


if __name__ == "__main__":
    sys.exit(main())
