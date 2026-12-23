# Operations runbook

> This pipeline is **closed**: its load is done and the database moves on by [migration](../../../docs/migration.md), not by re-running it. This runbook is for corrections and rebuilds. Commands run from `pipelines\historical` unless noted; `.env`, `docker-compose.yml` and `respaldos\` live at the repository root.

## Install (once, on the PC that has Google Drive)

Requirements: Docker Desktop (WSL 2), Python ≥ 3.11 ("Add to PATH" checked), Google Drive for desktop with `G:` and the shared drives synced or available offline.

```powershell
cd C:\ihungo-etl\pipelines\historical
powershell -ExecutionPolicy Bypass -File scripts\ops\instalar.ps1
```

`instalar.ps1`:

1. checks Docker and Python;
2. creates `.env` from `.env.example` with a random DB password and salt;
3. runs `docker compose up -d` and waits for a healthy PostgreSQL;
4. creates `.venv` and installs the package;
5. runs `ihungo-etl iniciar-base`.

> **Keep a copy of `IHUNGO_SAL_CEDULA` off the PC** (e.g. the company password manager). Without it a rebuilt database gets different pseudonyms and will not join with earlier analyses.

Key `.env` variables: `IHUNGO_DB_URL`, `IHUNGO_SAL_CEDULA` (≥ 16 chars), `POSTGRES_USER`, `POSTGRES_PASSWORD`, `POSTGRES_DB`, `POSTGRES_PORT`.

## First load

```powershell
.\.venv\Scripts\ihungo-etl correr --simular       # files it would read and their priority
.\.venv\Scripts\ihungo-etl correr --limite 5      # end-to-end with 5 files
powershell -ExecutionPolicy Bypass -File scripts\ops\correr.ps1   # full load (large files take time)
```

The run prints rows per table, batches by status, every quality rule and open incidents. The full log lands in `logs\corrida_YYYYMMDD_HHMM.log`.

> `--limite` registers every new file but extracts only the first N. The rest stay `PENDIENTE` and an incremental run will not pick them up (see [known risks](decisions-and-backlog.md#known-risks)); follow a `--limite` test with `--completo`.

## Day to day

| Task | Command |
|---|---|
| Incremental run (new or changed files only) | `powershell -File scripts\ops\correr.ps1` |
| Re-read everything | `powershell -File scripts\ops\correr.ps1 --completo` |
| One family only | `.\.venv\Scripts\ihungo-etl correr --familia allocator` |
| Database status | `.\.venv\Scripts\ihungo-etl estado` |
| Back up | `powershell -File ..\..\scripts\respaldar.ps1` (keeps the 14 most recent in the root `respaldos\`) |
| Restore | `docker exec -i ihungo-postgres pg_restore -U <user> -d <db> --clean < respaldos\file.dump` |
| Schedule daily run + backup at 06:30 | `powershell -File scripts\ops\programar_tarea.ps1` |
| Rebuild from scratch (test databases) | `.\.venv\Scripts\ihungo-etl iniciar-base --forzar`, then `correr` (Excel is never touched) |
| Load the store-provider matrix | `.\.venv\Scripts\python.exe scripts\maintenance\cargar_proveedores.py [file.xlsx] [--desde YYYY-MM-DD] [--simular]` |

## After every run, check

```sql
SELECT * FROM gobierno.vw_resumen_corrida LIMIT 5;                          -- did it end OK?
SELECT * FROM gobierno.vw_incidentes_abiertos;                              -- what needs attention?
SELECT * FROM control.conciliacion WHERE NOT dentro_umbral;                 -- any file not reconciling?
SELECT estado_carga, count(*) FROM dw.meta_lote GROUP BY 1;                 -- batches by status
SELECT right(ubicacion, 90) FROM dw.meta_lote WHERE estado_carga = 'OMITIDO';   -- formats not supported yet
SELECT regla, count(*) FROM cuarentena.fila GROUP BY 1;                     -- why rows were set aside
```

## Connect to the database

| Setting | Value |
|---|---|
| Host | `127.0.0.1` |
| Port | `POSTGRES_PORT` (5432) |
| Database | `POSTGRES_DB` (ihungo_dw) |
| User / password | from `.env` (database owner) or a role-based user ([governance](../../../docs/governance.md#2-classification-and-access)) |

Works with DBeaver, pgAdmin, Power BI (PostgreSQL connector), Excel (Get Data → PostgreSQL) and Python (`psycopg`, `pandas.read_sql`).

## Visual Studio Code

`.vscode/` ships named tasks, debug configurations and recommended extensions (Python, Docker, PostgreSQL, Markdown Preview Mermaid, YAML).

1. **File → Open Folder…** → `C:\ihungo-etl`, trust the authors, install the recommended extensions.
2. **Terminal → Run Task…** and pick a task. After installing, select the `pipelines\historical\.venv` interpreter in the status bar.

| Task (Spanish label) | Purpose |
|---|---|
| `1. Instalar (una sola vez)` | Install (runs `pipelines\historical\scripts\ops\instalar.ps1`). |
| `2. Simular: ver qué archivos leería` | Dry run: files, family, priority. |
| `3. Prueba con 5 archivos` | End-to-end with 5 files. |
| `4. Correr ETL (incremental)` | Normal run (also `Ctrl+Shift+B`). |
| `5. Correr ETL completo (relee todo)` | Full reload. |
| `Estado de la base` | Status summary. |
| `Levantar PostgreSQL (Docker)` / `Detener PostgreSQL` | Start / stop the container (data is kept). |
| `Respaldar la base` | Backup. |
| `Programar corrida diaria 6:30 a. m.` | Windows scheduled task. |
| `Pruebas automáticas` | pytest. |
| `Regenerar modelo, gobernanza y documentación` | Run the three generators. |
| `RECREAR la base desde cero` | `iniciar-base --forzar`. |

Debugging (`Ctrl+Shift+D`, F5): `ETL: simular`, `ETL: correr (incremental)`, `ETL: correr una familia`, `ETL: estado`, `Pruebas (pytest)`. Breakpoints work in `pipelines/historical/src/ihungo_etl/*.py`; secrets are read from `.env`.

Query from VS Code: PostgreSQL extension → **Add Connection** with the values above → **New Query** → `Ctrl+Shift+E`.

## Troubleshooting

| Symptom | Likely cause | Fix |
|---|---|---|
| `No encuentro la carpeta G:\...` | Drive closed or shared drive unavailable | Open Google Drive for desktop and wait for sync. |
| `Falta IHUNGO_DB_URL` / `IHUNGO_SAL_CEDULA debe tener al menos 16 caracteres` | `.env` missing or incomplete | Re-run `instalar.ps1` or copy `.env.example` and complete it. |
| `connection refused` | Container stopped | `docker compose up -d` (or open Docker Desktop). |
| "running scripts is disabled" | PowerShell policy | `Set-ExecutionPolicy -Scope CurrentUser RemoteSigned`. |
| A file ends `RECHAZADO` | Corrupt, protected or locked file, or a Drive network cut | See the incident; close/repair the file, then `--completo` (an unchanged file is not retried incrementally). |
| A file ends `OMITIDO` | No family matches its format | Expected for second-wave formats; otherwise add/adjust a family ([adding-a-source](adding-a-source.md)). |
| CNC-01 / CNC-02 fails | A pay or billing file does not reconcile | `SELECT * FROM control.conciliacion WHERE NOT dentro_umbral;` and check that batch's quarantine. |
| Run ends `CON_DIFERENCIAS` | A BLOQUEO rule failed | Review incidents before publishing figures. |
| `FRENO: la base tiene N lotes que no son del histórico` | The database already holds production batches | Do not force it: a historical run would delete them from `dw`. Use a separate database for historical rebuilds. |
| A VS Code task is missing | Wrong folder opened | Open the folder that contains `.vscode`. |

## Moving to a server

See [docs/migration](../../../docs/migration.md).
