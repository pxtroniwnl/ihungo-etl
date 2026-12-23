# `sql/` — the database

Only what **defines** the database lives here: schemas, tables, functions, governance, grants and mart views. Both pipelines use it. Steps that load or transform data live inside each pipeline ([historical `sql/`](../pipelines/historical/sql/README.md)).

The two-digit **file prefix is the execution order**: the historical CLI (`db.archivos_sql()`) searches this folder and its own, and sorts by file name, so folders are for humans, prefixes are for the machine. Keep prefixes unique.

| Folder | Files | Run by | Purpose |
|---|---|---|---|
| `00_setup/` | `00_esquemas` · `01_dw` *(generated)* · `02_gobierno` · `03_control_util` · `04_catalogo` *(generated)* · `05_permisos` *(generated)* · `06_semillas` · `07_permisos_capas` | `iniciar-base` | Schemas and extensions, star DDL, control + governance tables/views/`ejecutar_reglas`, `util.*` cleaning functions and `control.borrar_lote`, catalog, column grants, seed rows, layer grants. |
| `40_marts/` | `90_mart` | `iniciar-base`, `correr` | Consumption views without personal data. |

Conventions:

- Files are **idempotent**: re-running a step gives the same result (`CREATE … IF NOT EXISTS`, `CREATE OR REPLACE`, rebuild/upsert).
- Parameters use `{{name}}` placeholders, substituted by `db.ejecutar_archivo()` (`corrida_id`, `max_pct_cuarentena`, `tolerancia_cop`, `tolerancia_pct`).
- **Never edit generated files** (`01_dw.sql`, `04_catalogo.sql`, `05_permisos.sql`); change `model/` or `governance/` and regenerate.
- Comments and object names are Spanish (they are the real database names).

Step-by-step behavior: [docs/pipeline-dag](../pipelines/historical/docs/pipeline-dag.md).
