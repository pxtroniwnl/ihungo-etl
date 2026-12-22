# `sql/` — database steps

All SQL executed by the CLI, grouped by **layer**. The two-digit **file prefix is the execution order**: `db.archivos_sql()` searches every subfolder and sorts by file name, so folders are for humans, prefixes are for the machine. Keep prefixes unique.

| Folder | Files | Run by | Purpose |
|---|---|---|---|
| `00_setup/` | `00_esquemas` · `01_dw` *(generated)* · `02_gobierno` · `03_control_util` · `04_catalogo` *(generated)* · `05_permisos` *(generated)* · `06_semillas` · `07_permisos_capas` | `iniciar-base` | Schemas and extensions, star DDL, control + governance tables/views/`ejecutar_reglas`, `util.*` cleaning functions and `control.borrar_lote`, catalog, column grants, seed rows, layer grants. |
| `10_staging/` | `30_stg_liquidacion` · `31_stg_turno` · `32_stg_pedido` · `33_stg_pdv` · `34_stg_facturacion` | `correr` | Rebuild typed, unified `stg.*` from `raw.*` (all format variants + JSON contracts). |
| `20_quarantine/` | `40_cuarentena` | `correr` | Tag invalid staging rows with a reason and rebuild `cuarentena.fila`. |
| `30_warehouse/` | `50_dimensiones` · `70_hechos` · `80_lotes` | `correr` | Dimensions (SCD2 stores, pseudonymized workers), facts (dedup by precedence, upsert/rebuild), batch close, lineage and reconciliation. |
| `40_marts/` | `90_mart` | `iniciar-base`, `correr` | Consumption views without personal data. |

Conventions:

- Files are **idempotent**: re-running a step gives the same result (`CREATE … IF NOT EXISTS`, `CREATE OR REPLACE`, rebuild/upsert).
- Parameters use `{{name}}` placeholders, substituted by `db.ejecutar_archivo()` (`corrida_id`, `max_pct_cuarentena`, `tolerancia_cop`, `tolerancia_pct`).
- **Never edit generated files** (`01_dw.sql`, `04_catalogo.sql`, `05_permisos.sql`); change `model/` or `governance/` and regenerate.
- Comments and object names are Spanish (they are the real database names).

Step-by-step behavior: [docs/04-pipeline-dag](../docs/04-pipeline-dag.md).
