"""Conexión a PostgreSQL y ejecución de archivos SQL."""
import os
import re
from pathlib import Path

import psycopg

from .config import RAIZ_REPO

DIR_SQL = RAIZ_REPO / "sql"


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
    # SQL lives in layer subfolders (sql/00_setup, sql/10_staging, ...); the numeric prefix sets the order
    return sorted((p for p in DIR_SQL.rglob("*.sql") if p.name[:2] in prefijos), key=lambda p: p.name)


def ruta_sql(nombre: str) -> Path:
    """Path of a SQL step by file name, whatever layer subfolder it lives in."""
    return next(DIR_SQL.rglob(nombre))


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
