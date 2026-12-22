# `ihungo_etl` — Python package

Runtime code of the pipeline. Python only **discovers, reads and loads**; every business transformation is SQL in [`sql/`](../../sql/README.md). See [docs/03-architecture](../../docs/03-architecture.md#python-components-c4-level-3) for the component diagram.

| Module | Responsibility |
|---|---|
| `__main__.py` | `python -m ihungo_etl` entry point (same as the `ihungo-etl` script). |
| `cli.py` | Commands `iniciar-base`, `correr`, `estado`, `recibir-json`; ordered SQL steps (`PASOS_BASE`, `PASOS_TRANSFORMACION`); run open/close; contract intake. |
| `config.py` | Repo root (`RAIZ_REPO`), `.env` loading, `config/config.yaml` + `config/familias.yaml` → `Config` / `Familia` dataclasses. |
| `inventario.py` | `recorrer()` walks the roots and matches families/priority without opening files; `registrar()` checks `control.archivo_visto`, fingerprints with SHA-256 and creates `dw.meta_lote` batches. |
| `lector_excel.py` | calamine wrapper: `detectar()` finds sheet + header row per family; `filas()` yields canonical-text rows, skipping template rows. |
| `extractor.py` | `extraer_lote()` COPYs rows into `raw.<table>`, writes lineage, isolates per-file errors (`RECHAZADO` + incident). |
| `normalizar.py` | Column-name normalization (lowercase, no accents, `_`, unique suffixes). |
| `calendario.py` | Colombian holidays (Easter-based + Emiliani law) and Olímpica billing fortnights → rows for `dw.dim_fecha`. |
| `db.py` | `conectar()` (sets the HMAC salt as session setting `ihungo.sal`), `archivos_sql()` / `ruta_sql()` (find SQL steps in `sql/**` by numeric prefix / name), `ejecutar_archivo()` with `{{param}}` substitution. |

Identifiers are Spanish by design (they mirror the business vocabulary and the database). See the [glossary](../../docs/01-overview.md#glossary-spanish--english).

`RAIZ_REPO` resolves to the repository root, because the package reads `config/`, `contracts/` and `sql/` from there. Install it editable (`uv sync` or `pip install -e .`), not as a wheel.
