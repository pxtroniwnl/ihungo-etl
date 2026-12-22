# `scripts/`

## `ops/` — PowerShell, Windows operations

| Script | Does |
|---|---|
| `instalar.ps1` | One-time install: checks Docker/Python, creates `.env` with random secrets, `docker compose up -d`, creates `.venv`, installs the package, runs `iniciar-base`. |
| `correr.ps1` | Runs `ihungo-etl correr` (forwards arguments such as `--completo`) and logs to `logs\corrida_YYYYMMDD_HHMM.log`. |
| `respaldar.ps1` | `pg_dump -Fc` into `respaldos\`, keeping the 14 most recent. |
| `programar_tarea.ps1` | Registers a Windows scheduled task: run + backup daily at 06:30. |

All of them `cd` to the repository root first, so they can be called from anywhere.

## `maintenance/` — one-off Python utilities

Run with the project venv (`.venv\Scripts\python.exe scripts\maintenance\<script>.py`). They import the package from `src/`.

| Script | Does | Writes to DB? |
|---|---|---|
| `cargar_proveedores.py` | Loads `TIENDAS POR PROVEEDOR.xlsx` into `dw.dim_proveedor` / `dw.pdv_proveedor` with validity ranges (`--desde`, `--simular`). | yes |
| `extraer_facturacion.py` | Re-opens already registered billing batches (`OMITIDO`) to extract the `fac_*` families without a full reload. | yes |
| `extraer_liquidacion_2024.py` | Same for the 2024 payroll families (`liq_2024_*`). | yes |
| `transformar_desde_raw.py` | Runs only the SQL transformation (steps 30→90 + rules) over existing raw data. | yes |
| `probar_facturacion.py` | Partial run of the billing chain (util, seeds, 34, billing facts, mart). | yes |
| `probar_liquidacion.py` | Partial run of the payroll chain (30, 40 part, 33, 50, payroll facts, 90, catalog). | yes |
| `censo_facturacion.py` | Read-only census of billing sheets and headers → `logs/censo_facturacion.json`. | no |
| `inventario_facturacion.py` | Read-only inventory of billing files and headers (takes the repo path as argument). | no |

These scripts are operational tools, not part of the scheduled pipeline. `probar_*.py` slice SQL files by comment markers, so update them if those comments change.
