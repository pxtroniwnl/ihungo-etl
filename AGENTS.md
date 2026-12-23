# AGENTS.md

Instructions for anyone, human or AI agent, changing this repository. Start with the [README](README.md).

Three parts that must not mix:

- **Database** (root: `model/`, `governance/`, `sql/`, `docs/`): the only thing the pipelines share.
- **Historical pipeline** (`pipelines/historical/`): closed, Excel only. Touch it only to correct history.
- **Production pipeline** (`pipelines/production/`): WUALA + ALLOCATOR. Design only for now; new ingestion work goes here.

## Commands

```bash
# Tests (from pipelines/historical); SQL tests are skipped without a test database
uv sync --extra dev && uv run pytest -q
IHUNGO_TEST_DB_URL=postgresql://user:pass@127.0.0.1:PORT/test_db uv run pytest -q

# After changing model/, governance/ or a contract (from the root)
uv run python model/generar.py && uv run python governance/generar.py && uv run python docs/generar_docs.py
```

## Keeping docs in sync

Code is not done until the docs describe it. In every PR, check:

| If you change... | Update |
|---|---|
| A table, column, relation or classification | `model/esquema.py` and `model/descripciones.py`, then run the three generators |
| A quality rule, glossary term, data owner or role | `governance/generar.py`, then the generators; `docs/governance.md` if the process changes |
| `sql/00_setup/02_gobierno.sql` | Its copy `governance/estructura.sql` (they must be identical) and `docs/governance.md` |
| Mart views, or which SQL lives in the root | `sql/README.md` and the "Consumption" section of `pipelines/historical/docs/overview.md` |
| Historical SQL steps, their order, deduplication or precedence | `pipelines/historical/docs/pipeline-dag.md` and `pipelines/historical/sql/README.md` |
| An Excel format (family), source folder or column mapping | `pipelines/historical/docs/overview.md`; `config/README.md` there if the YAML fields change |
| A historical CLI command, module or script | `pipelines/historical/README.md`, `docs/architecture.md`, `docs/sequence-diagrams.md`, and the README of its folder |
| Installation, `.ps1` scripts, VS Code tasks or historical environment variables | `pipelines/historical/docs/operations.md` |
| `docker-compose.yml`, `.env.example`, backups or server deployment | `docs/migration.md` and the root `README.md` |
| Production stages, tools, frequency or boundaries | `pipelines/production/README.md` (diagram included) |
| A WUALA or ALLOCATOR contract | `pipelines/production/contracts/README.md`, then the generators |
| A payroll or billing rule, rate, tolerance or rounding | The docs of the pipeline that applies it, with a worked example that is also a test |
| A business or architecture decision | Historical: `pipelines/historical/docs/decisions-and-backlog.md`. Production: `pipelines/production/README.md` |
| What is built vs planned | The status table in the root `README.md` |
| You find docs that no longer match the code | Fix them, or list them under "Known risks" in `decisions-and-backlog.md` |

## Rules

- **Language:** docs, commits, comments and docstrings in English. Keep Spanish for database objects, business terms, CLI commands and existing identifiers. Text in `model/` and `governance/` is Spanish because it is loaded into the database catalog.
- **Commits:** small, Conventional Commits (`feat:`, `fix:`, `refactor:`, `docs:`...). Work on a branch and open a PR to `main`.
- **Verify before claiming done:** run the tests and, for SQL or load changes, a run against a **disposable** PostgreSQL 16 with synthetic data. Never test against the real database. New non-trivial logic gets a test.
- **Generated files are never edited by hand:** `sql/00_setup/01_dw.sql`, `04_catalogo.sql`, `05_permisos.sql`, `docs/data-model.md`, `docs/data-dictionary.md`, `docs/governance-catalog.md`, `docs/html/modelo_estrella.html`.
- **The real database is not recreated.** Never run `iniciar-base --forzar` on it. Editing the DDL does not change it: a schema change also needs an explicit, reviewed `ALTER` and a backup first.
- **Pipelines stay separate:** no shared imports, configuration or dependencies. Production registers every batch in `dw.meta_lote` with `tipo_fuente` `API` or `JSON`, and does not use the historical `stg.*` tables. Never bypass or weaken the guard (`db.exigir_solo_historico`): without it, a historical run deletes production data.
- **Honest figures:** never present provisional, estimated or unreconciled amounts as final. A run that ends `CON_DIFERENCIAS` is reviewed before its figures are published. Missing data stays empty, not 0. Rejected rows go to quarantine with a reason, never silently dropped. Every fact keeps its lineage (`lote_id`, `sistema_origen`, `id_origen`).
- **Money:** `Decimal` in Python and `NUMERIC` in SQL, never `float`. Payroll (paid to workers) and billing (charged to clients) are different figures. To total by provider, filter on the `proveedores` column; joining `mart.vw_pdv_proveedor` double-counts stores with several providers.
- **Business rules are not guessed:** if a rate, rule or contract field is undefined, ask the business and record the answer.
- **Secrets and personal data:** never commit `.env`, spreadsheets, CSVs, dumps, logs or real API responses. No national IDs, names or phones in code, tests, logs, docs or mart views; tests use invented data. Never change or lose `IHUNGO_SAL_CEDULA`.
- **External sources:** the Excel files on Drive are read-only. Calls to WUALA and ALLOCATOR need timeouts, limited retries and one run at a time; the original response is stored before it is transformed, and receiving it twice must not duplicate data. Dashboards read from the database, never from those systems.
- **Do not move `docker-compose.yml`:** Docker names the data volume after its folder, so moving it starts an empty database.
