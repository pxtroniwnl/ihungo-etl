# Historical pipeline (closed)

Read years of Excel workbooks (2024–2026) from Google Drive, consolidated them and loaded the [database](../../README.md). **That job is done.** The folder stays for three reasons: tracing a figure back to its Excel row, correcting history, and rebuilding a test database.

It is **not** the pipeline that feeds the database day to day. That is [`pipelines/production/`](../production/README.md), which shares only the database with this one.

```mermaid
flowchart LR
  G["Excel on G:<br/>read-only"] --> PY["Python<br/>inventory + extraction"] --> RAW[("raw")]
  RAW --> ST["sql/10_staging"] --> Q["sql/20_quarantine"] --> W["sql/30_warehouse"] --> DW[("dw facts<br/>and dimensions")]
  DW --> M["root sql/40_marts"]
```

## The guard

Every run recomputes `dw.fact_*` **from Excel only**: it empties payroll and billing, and deletes orders and shifts that are not in its staging. Next to production data that would be data loss, so the pipeline **stops before writing** if `dw.meta_lote` has any batch whose `tipo_fuente` is not `EXCEL`.

It covers `correr`, `iniciar-base --forzar` and the scripts that transform data (`transformar_desde_raw`, `probar_liquidacion`, `probar_facturacion`). If you see `FRENO`, use a separate database; do not work around it.

## Layout

| Folder | Contents |
|---|---|
| [`src/ihungo_etl/`](src/ihungo_etl/README.md) | Python package and the `ihungo-etl` command |
| [`config/`](config/README.md) | Drive folders, precedence, thresholds and the 44 sheet formats (families) |
| [`sql/`](sql/README.md) | Transformation steps 10 → 30 |
| [`scripts/`](scripts/README.md) | Windows operations and one-off maintenance |
| [`tests/`](tests/README.md) | pytest suite with synthetic workbooks |
| [`docs/`](docs/README.md) | Architecture, lineage, operations, decisions |

## Use

Run from this folder. `.env` and `docker-compose.yml` are read from the repository root.

```bash
uv sync --extra dev
uv run pytest -q
uv run ihungo-etl correr --simular     # lists what it would read, writes nothing
uv run ihungo-etl estado
```

| Command | What it does |
|---|---|
| `ihungo-etl correr [--completo] [--familia F] [--limite N] [--simular] [--raiz-*]` | Inventory → extraction → SQL transformation → quality rules |
| `ihungo-etl estado` | Rows per table, batches, incidents |
| `ihungo-etl iniciar-base [--forzar]` | Creates an empty database. Only for test databases or a rebuild: the real one moves by [migration](../../docs/migration.md) |

On the Windows PC with `G:`, follow [docs/operations](docs/operations.md).
