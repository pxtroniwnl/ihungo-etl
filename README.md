# ihungo-etl

Data platform for **ihungo**, a last-mile delivery staffing operator in Colombia. This repository holds three separate things:

| Part | Where | Status |
|---|---|---|
| **The database**: PostgreSQL 16 star schema (v2.2) with built-in governance | repository root: [`model/`](model/README.md), [`governance/`](governance/README.md), [`sql/`](sql/README.md), [`docs/`](docs/README.md) | Built and loaded with the 2024–2026 history. It is not created again: it [moves to a server](docs/migration.md). |
| **Historical pipeline**: Excel workbooks → database | [`pipelines/historical/`](pipelines/historical/README.md) | **Closed.** It did its job; kept for traceability, corrections and rebuilds. |
| **Production pipeline**: WUALA + ALLOCATOR every X minutes → cleaning → payroll and billing rules | [`pipelines/production/`](pipelines/production/README.md) | **Planned.** Design only, no code yet. |

```mermaid
flowchart LR
  XL["Excel 2024–2026<br/>Google Drive"] --> HIST["pipelines/historical<br/><b>closed</b>"]
  W["WUALA<br/>orders"] -.-> PROD["pipelines/production<br/><b>planned</b>"]
  A["ALLOCATOR<br/>shifts"] -.-> PROD
  HIST --> DB[("Database<br/>model/ · governance/ · sql/")]
  PROD -.-> DB
  DB --> BI["Dashboards, Power BI,<br/>Excel, SQL clients"]
```

## Rules that keep them apart

1. **The database is the only thing the pipelines share.** Neither imports code, configuration or dependencies from the other; each has its own environment.
2. **What defines the database goes in the root** (tables, functions, grants, mart views). **What loads or transforms data goes in its pipeline.**
3. **The historical pipeline refuses to run once production data exists.** It rebuilds the fact tables from Excel only, so it stops if `dw.meta_lote` has any batch whose `tipo_fuente` is not `EXCEL`.
4. **No data or secrets in Git.** `.env`, spreadsheets, CSVs, logs and backups are ignored. National IDs are pseudonymized with HMAC-SHA256 and the salt `IHUNGO_SAL_CEDULA`; keep a copy of it somewhere safe.

## Layout

```
ihungo-etl/
├── model/               star model, single source of truth → generates sql/00_setup/01_dw.sql
├── governance/          catalog, quality rules and grants → generates 04_catalogo.sql and 05_permisos.sql
├── sql/                 00_setup (definition) and 40_marts (consumption views)
├── docs/                data model, dictionary, governance, migration
├── scripts/             respaldar.ps1: database backup into respaldos/
├── docker-compose.yml   PostgreSQL 16 bound to 127.0.0.1
└── pipelines/
    ├── historical/      code, config, SQL steps, scripts, tests and docs of the Excel load
    └── production/      design, roadmap and draft contracts
```

> Keep `docker-compose.yml` in the root: Docker names the data volume after its folder, so moving it would start an empty database.

## Common tasks

```bash
docker compose up -d                                              # start the database

# after changing model/ or governance/
uv run python model/generar.py && uv run python governance/generar.py && uv run python docs/generar_docs.py

# historical pipeline tests
cd pipelines/historical && uv sync --extra dev && uv run pytest -q
```

Back up on Windows: `powershell -File scripts\respaldar.ps1`. Never edit generated files by hand (`01_dw.sql`, `04_catalogo.sql`, `05_permisos.sql` and the generated docs).
