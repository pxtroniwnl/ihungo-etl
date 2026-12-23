# 3. Architecture

## In one sentence

Python reads the Excel workbooks **without modifying them** and copies every row, as-is, into PostgreSQL. From there **SQL inside the database does all the work**: cleaning, unifying formats, deduplicating, loading the star schema, checking quality and publishing query-ready views. That pattern is **ELT**: extract, load, then transform.

> This is the **Phase 1 architecture** (historical consolidation ETL). Its database model, batch registry, contracts and governance are meant to be reused by the production ingestion system; its runtime (one Windows PC, `G:` mount, full re-transformation per run) is not. See [12-roadmap-to-production](12-roadmap-to-production.md).

## Design decisions

| Decision | Why |
|---|---|
| **ELT, not classic ETL** | The raw copy (`raw`) is kept whole. When a cleaning rule changes, the pipeline re-transforms from `raw` without re-reading 24 GB of Excel. Every figure traces back to file, sheet and row. |
| **Python only for reading** | `python-calamine` reads Excel fast and read-only. Business logic stays in SQL, where anyone can read and test it. |
| **PostgreSQL 16 in Docker on ihungo's PC** | Data is sensitive and stays in the company. Docker makes the install identical on any PC and easy to move to a server. |
| **Native Python on Windows** | The Google Drive `G:` mount only exists on Windows; Docker cannot see it. |
| **Incremental by fingerprint** | Hundreds of files, some 100 MB. A file is re-read only if size/mtime change and its SHA-256 differs. |
| **Idempotent transforms** | Staging is rebuilt from `raw` every run; facts are upserted by natural key or fully rebuilt. Running twice yields the same warehouse. |
| **Governance as code** | Dictionary, quality rules, owners and grants are generated from the same model definition, so they cannot drift. |
| **Contracts for new sources** | JSON producers deliver against a versioned JSON Schema; a non-compliant batch is rejected whole. |

## Database layers

Each layer is a PostgreSQL schema. Data flows left to right.

```mermaid
flowchart LR
  RAW["raw<br/>faithful copy of each row<br/>(jsonb per row)"] --> STG["stg<br/>typed & unified<br/>(rebuilt every run)"]
  STG --> CUA["cuarentena<br/>rows that fail checks<br/>+ reason"]
  STG --> DW["dw<br/>star schema<br/>facts & dimensions"]
  DW --> MART["mart<br/>consumption views<br/>no personal data"]
  CTRL["control<br/>runs, seen files, priority,<br/>duplicates, reconciliation"] -.-> RAW & DW
  GOB["gobierno<br/>catalog, glossary, rules,<br/>lineage, incidents, access"] -.-> DW
  UTIL["util<br/>cleaning functions"] -.-> STG
```

| Schema | Holds | Read by |
|---|---|---|
| `raw` | One table per raw target (`raw.liq_quincenal`, `raw.allocator`, `raw.fac_*`, `raw.json_*`…): `(lote_id, hoja, fila, datos jsonb)`. | ETL only |
| `stg` | Typed, unified tables (`stg.liquidacion`, `turno`, `pedido`, `pdv`, `facturacion`), rebuilt every run, each row with a `motivo` if excluded. | ETL only |
| `cuarentena` | `cuarentena.fila`: rejected rows with rule and reason; the original stays in `raw`. | ETL, `gobierno_admin` |
| `dw` | The star: 4 facts, 8 dimensions, store-provider bridge, 2 metadata tables. | every role, per column classification |
| `mart` | Views: orders, shifts, payroll, billing, regression base, KPI per store & fortnight, margin, yearly check, providers. | `analista`, `datos_personales` |
| `control` | Operational log: runs, seen files, batch priority, discarded duplicates, reconciliation, `borrar_lote()`. | ETL, `gobierno_admin` |
| `gobierno` | Catalog, glossary, contracts, quality rules and results, lineage, incidents, access policies. | every role |
| `util` | Cleaning functions: numbers, dates, hours, IDs, store codes, client, program, billing period. | ETL only |

## Python components (C4 level 3)

```mermaid
flowchart TB
  subgraph PKG["src/ihungo_etl"]
    MAIN["__main__.py<br/>python -m ihungo_etl"] --> CLI
    CLI["cli.py<br/>iniciar-base · correr · estado · recibir-json<br/>PASOS_BASE / PASOS_TRANSFORMACION"]
    CFG["config.py<br/>loads .env, config.yaml, familias.yaml<br/>→ Config, Familia dataclasses"]
    INV["inventario.py<br/>recorrer(): walk roots, match families, priority<br/>registrar(): seen-file check, SHA-256, meta_lote"]
    EXT["extractor.py<br/>extraer_lote(): sheets → COPY raw + lineage"]
    LEC["lector_excel.py<br/>detectar(): sheet + header row<br/>filas(): canonical text rows"]
    NOR["normalizar.py<br/>column-name normalization"]
    CAL["calendario.py<br/>Colombian holidays, fortnights → dim_fecha"]
    DB["db.py<br/>conectar() (sets HMAC salt), archivos_sql(),<br/>ejecutar_archivo() with {{param}} substitution"]
  end
  CLI --> CFG & INV & EXT & CAL & DB
  INV --> DB
  EXT --> LEC --> NOR
  EXT --> DB
  CFG -.reads.-> Y[("config/*.yaml")]
  CLI -.validates with.-> C[("contracts/*.json")]
  DB -.executes.-> S[("sql/**/NN_*.sql")]
```

| Module | Responsibility | Key functions |
|---|---|---|
| `cli.py` | Command parsing and orchestration; order of SQL steps; JSON contract intake | `cmd_iniciar_base`, `cmd_correr`, `cmd_estado`, `cmd_recibir_json`, `transformar` |
| `config.py` | Repo root, `.env`, YAML config and families | `cargar_env`, `cargar`, `Familia` |
| `inventario.py` | File discovery and batch registration | `recorrer`, `registrar`, `sha256` |
| `lector_excel.py` | Header detection and row iteration with calamine | `detectar`, `filas`, `a_texto` |
| `extractor.py` | Raw tables, COPY, lineage rows, per-file error isolation | `asegurar_tabla`, `extraer_lote` |
| `normalizar.py` | Accent-free, snake_case column names | `columna`, `sin_tildes`, `texto` |
| `calendario.py` | Easter-based and Emiliani holidays, billing fortnight | `pascua`, `al_lunes`, `festivos` |
| `db.py` | Connection (sets `ihungo.sal` session salt), SQL file discovery and execution | `conectar`, `archivos_sql`, `ruta_sql`, `ejecutar_archivo` |

Code generators sit outside the package because they run at development time, not at runtime:

| Generator | Writes |
|---|---|
| `model/generar.py` (from `model/esquema.py`, `descripciones.py`) | `sql/00_setup/01_dw.sql`, `docs/html/modelo_estrella.html` |
| `governance/generar.py` | `sql/00_setup/04_catalogo.sql`, `sql/00_setup/05_permisos.sql` |
| `docs/generar_docs.py` | `docs/05-data-model.md`, `07-data-dictionary.md`, `08b-governance-catalog.md` |

## Stack

| Piece | Version | Purpose |
|---|---|---|
| PostgreSQL | 16 (`postgres:16`) | Warehouse; extensions `unaccent` and `pgcrypto` (HMAC). |
| Docker Desktop | WSL 2 backend | Runs PostgreSQL on Windows; volume `ihungo_pgdata`. |
| Python | ≥ 3.11 | The ETL. |
| python-calamine | ≥ 0.3 | Read-only `.xlsx` / `.xlsm` / `.xls`, no Excel needed. |
| psycopg | ≥ 3.2 | PostgreSQL driver and bulk `COPY`. |
| jsonschema | ≥ 4.21 | Contract validation (Draft 2020-12). |
| PyYAML | ≥ 6 | Configuration. |
| pytest + openpyxl | dev | Tests with synthetic workbooks. |

## Security and privacy

- **Untouchable source.** Excel files are opened read-only (`open(..., "rb")` and calamine). No code path writes, moves or deletes on `G:`.
- **Nothing leaves the network.** PostgreSQL publishes its port on `127.0.0.1` only.
- **Pseudonymized IDs.** `util.hash_cedula()` computes HMAC-SHA256 with the salt from `.env`. The salt lives only in the ETL session (`set_config('ihungo.sal', …)`) and is never stored in a table.
- **Column-level grants** generated from each column's classification (Internal, Confidential, Personal). See [08-governance](08-governance.md).
- **Layer lock-down.** `raw`, `stg`, `cuarentena` and `util` are only accessible to `etl_carga` (`sql/00_setup/07_permisos_capas.sql`).
- **Git without data.** `.env`, spreadsheets, CSVs and data/log/backup folders are git-ignored; tests use invented data.
