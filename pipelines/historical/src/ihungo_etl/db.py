"""Conexión a PostgreSQL y ejecución de archivos SQL."""
import os
import re
from pathlib import Path

import psycopg

from .config import RAIZ_PIPELINE, RAIZ_REPO

# Database definition (00_setup, 40_marts) at the repo root; this pipeline's own steps (10-30) next to it
DIRS_SQL = (RAIZ_REPO / "sql", RAIZ_PIPELINE / "sql")


def exigir_solo_historico(con):
    """Frena si la base ya tiene lotes de otro pipeline: la transformación histórica recalcula dw.fact_* completas
    solo con los Excel, así que borraría esos datos."""
    ajenos = con.execute("SELECT count(*) FROM dw.meta_lote WHERE tipo_fuente IS DISTINCT FROM 'EXCEL'").fetchone()[0]
    if ajenos:
        raise SystemExit(f"FRENO: la base tiene {ajenos} lotes que no son del histórico (tipo_fuente distinto de EXCEL). "
                         "Este pipeline los borraría de dw. No se hizo ningún cambio en los datos.")


def _todos_sql():
    return (p for d in DIRS_SQL for p in d.rglob("*.sql"))


def conectar(url: str | None = None) -> psycopg.Connection:
    url = url or os.environ.get("IHUNGO_DB_URL")
    if not url:
        raise SystemExit("Falta IHUNGO_DB_URL (revisa el archivo .env).")
    con = psycopg.connect(url, autocommit=False)
    sal = os.environ.get("IHUNGO_SAL_CEDULA", "")
    if len(sal) < 16:
        raise SystemExit("IHUNGO_SAL_CEDULA debe tener al menos 16 caracteres (revisa .env).")
    # La sal vive solo en la sesión: no se guarda en ninguna tabla.
    con.execute("SELECT set_config('ihungo.sal', %s, false)", (sal,))
    con.execute("SET TIME ZONE 'America/Bogota'")
    con.commit()
    return con


def archivos_sql(prefijos: tuple[str, ...]) -> list[Path]:
    # The numeric prefix sets the order, whatever folder the file lives in
    return sorted((p for p in _todos_sql() if p.name[:2] in prefijos), key=lambda p: p.name)


def ruta_sql(nombre: str) -> Path:
    """Path of a SQL step by file name, whatever folder it lives in."""
    return next(p for p in _todos_sql() if p.name == nombre)


def ejecutar_archivo(con, ruta: Path, params: dict | None = None):
    sql = ruta.read_text(encoding="utf-8")
    if params:
        for k, v in params.items():
            sql = sql.replace("{{" + k + "}}", str(v))
    if re.search(r"\{\{\w+\}\}", sql):
        raise ValueError(f"Parámetro sin reemplazar en {ruta.name}")
    with con.cursor() as cur:
        cur.execute(sql)
        cur.execute("RESET search_path")   # un archivo no debe cambiarle el contexto al siguiente
