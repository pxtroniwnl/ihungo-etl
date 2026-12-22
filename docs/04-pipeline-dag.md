# 4. Pipeline DAG: what each step does

## The DAG

Every `ihungo-etl correr` executes this graph. The order of SQL steps is fixed by `PASOS_TRANSFORMACION` in `src/ihungo_etl/cli.py` and by each file's numeric prefix.

```mermaid
flowchart LR
  subgraph PY["Python (src/ihungo_etl)"]
    INV["1 · inventory<br/>inventario.recorrer"] --> REG["2 · register batches<br/>inventario.registrar"] --> EXT["3 · extract to raw<br/>extractor.extraer_lote"]
  end
  subgraph STG["sql/10_staging"]
    S30["30 stg_liquidacion"]
    S31["31 stg_turno"]
    S32["32 stg_pedido"]
    S34["34 stg_facturacion"]
    S33["33 stg_pdv"]
  end
  subgraph Q["sql/20_quarantine"]
    S40["40 cuarentena"]
  end
  subgraph WH["sql/30_warehouse"]
    S50["50 dimensiones"]
    S70["70 hechos"]
    S80["80 lotes<br/>close + reconcile"]
  end
  subgraph MT["sql/40_marts"]
    S90["90 mart views"]
  end
  QC["quality rules<br/>gobierno.ejecutar_reglas"]
  END(["close run<br/>OK / CON_DIFERENCIAS"])

  EXT --> S30 & S31 & S32 & S34
  S30 & S31 & S32 --> S33
  S30 & S31 & S32 & S33 & S34 --> S40
  S40 --> S50 --> S70 --> S80 --> S90 --> QC --> END
```

The SQL steps run strictly in file order (30 → 31 → 32 → 33 → 34 → 40 → 50 → 70 → 80 → 90). The graph shows **data dependencies**: `33_stg_pdv` reads stores seen in 30–32, `40` tags rows from all staging tables, and facts need dimensions.

### Database bootstrap DAG (`iniciar-base`)

```mermaid
flowchart LR
  F{{"--forzar?"}} -->|yes| DROP["drop every ETL schema"]
  F -->|no| S00
  DROP --> S00
  S00["00 schemas + extensions"] --> S01["01 dw DDL<br/>(generated)"] --> S02["02 control + gobierno"] --> S03["03 control/util functions"] --> S04["04 catalog<br/>(generated)"] --> S05["05 grants<br/>(generated)"] --> S06["06 seeds"] --> S07["07 layer grants"] --> CAL["dim_fecha 2023-2027<br/>calendario.py"] --> RAWT["raw tables for every<br/>family + contract"] --> S90["90 mart views"]
```

## Decision flow of one run

```mermaid
flowchart TD
  A(["ihungo-etl correr"]) --> P0["Open run<br/>control.corrida = EN_CURSO"]
  P0 --> P1["Inventory: walk G: without opening files"]
  P1 --> Q1{"New or changed file?<br/>(size + mtime vs control.archivo_visto)"}
  Q1 -- "no" --> SKIP["skip"]
  Q1 -- "yes" --> H{"SHA-256 already loaded?"}
  H -- "yes, at another path" --> DUP["exact duplicate: skip"]
  H -- "no" --> REP{"Same path had<br/>another version?"}
  REP -- "yes" --> BOR["old batch = REEMPLAZADO<br/>control.borrar_lote()"]
  REP -- "no" --> NEW
  BOR --> NEW["new meta_lote = PENDIENTE<br/>+ priority"]
  NEW --> P2["Extract recognized sheets → raw"]
  P2 --> Q2{"Readable?"}
  Q2 -- "no" --> RECH["RECHAZADO<br/>+ CONTRATO incident"]
  Q2 -- "no recognized sheet" --> OMI["OMITIDO"]
  Q2 -- "yes" --> EXTR["EXTRAIDO"]
  EXTR --> T
  SKIP --> T
  T["SQL steps 30 → 90"] --> QC["Quality rules"]
  QC --> FIN{"Any BLOQUEO rule failed?"}
  FIN -- "no" --> OK(["run OK"])
  FIN -- "yes" --> DIF(["run CON_DIFERENCIAS<br/>+ incidents"])
```

If anything fails mid-way, the transaction rolls back and the run is marked `FALLIDA`. Excel files are never touched, so you fix the problem and run again.

## Step 1–2 · Inventory and registration (`inventario.py`)

1. Walk each root with `os.walk`. **No workbook is opened here.**
2. Drop extensions other than `.xlsx` / `.xlsm` / `.xls`, then apply `excluir_global`.
3. Assign families by path and a **priority** by the precedence rule.
4. Compare with `control.archivo_visto`. Same size and mtime → skip. Otherwise compute SHA-256 (binary read).
5. Fingerprint already in `dw.meta_lote` → exact duplicate, skipped.
6. Same path with a different fingerprint → the file was corrected: the old batch becomes `REEMPLAZADO` and `control.borrar_lote()` removes everything it contributed (facts, quarantine, raw). The batch record is kept as history.
7. Register the batch in `dw.meta_lote` as `PENDIENTE` with source system, families, path, fingerprint, mtime and version.

`--completo` ignores the size/mtime comparison and re-extracts every file.

### Precedence rule

When the same record arrives in several files, the highest priority wins. Priority comes from the path (first match, `config.yaml → precedencia`):

| Version | Path pattern | Priority |
|---|---|---|
| VALIDACION | `validacion`, `validador` | 100 |
| FACTURADOR | `facturador` | 90 |
| PAGO | `pago ...` folder | 85 |
| CORRECCION | `correccion` | 80 |
| LIQUIDADOR | `liquidador` | 70 |
| INFO | `informacion`, `info`, `informe` | 50 |
| BASE | anything else | 10 |

SQL adjustments: Wuala export +10 over the Explat report; shifts +5 when the row has `valor_final_total_horas` (settled version). JSON batches take the contract's `x-contrato.prioridad` (default 95; `pedidos_wuala` 75, `turnos_allocator` 75, `liquidacion_plataforma` 100). Ties: most recent file, then highest `lote_id`. **This rule is still pending business confirmation.**

## Step 3 · Extraction (`extractor.py`, `lector_excel.py`)

1. Open with calamine (read-only).
2. For each sheet, look in the first 15 rows for a header containing every required column of some family.
3. COPY rows to `raw.<table>`, skipping empty and template rows, stopping after 50 consecutive empty rows.
4. Record in `gobierno.linaje` how many rows each sheet contributed.
5. Batch → `EXTRAIDO`; no recognized sheet → `OMITIDO`; unreadable → `RECHAZADO` + incident, and the run continues with the next file.

## SQL 30–34 · Staging

`stg` is rebuilt from `raw`, ignoring `REEMPLAZADO` and `RECHAZADO` batches. Formats are unified, values typed, client/store/service/program resolved and IDs pseudonymized.

| File | Result |
|---|---|
| `30_stg_liquidacion.sql` | `stg.liquidacion`: 2025+, 2024 courier pivot, 2024 picker, Jan–Feb 2024 totals, and platform JSON → one shape. |
| `31_stg_turno.sql` | `stg.turno`: every Allocator export variant + `raw.json_turnos_allocator`. |
| `32_stg_pedido.sql` | `stg.pedido`: Wuala export + Explat report + `raw.json_pedidos_wuala`. |
| `33_stg_pdv.sql` | `stg.pdv`: consolidated store catalog. |
| `34_stg_facturacion.sql` | `stg.facturacion`: all `fac_*` formats with rules R1–R10 and a `motivo` per excluded row. |

Main cleaning functions (`util`, in `sql/00_setup/03_control_util.sql`):

| Function | Does | Example |
|---|---|---|
| `util.limpio(t)` | Upper, no accents, single spaces | ' Facturación  ' → 'FACTURACION' |
| `util.num(t)` | Colombian or US number format | '1.234.567,89', '$ 65.000' → 65000 |
| `util.fecha(t)` | ISO, dd/mm/yyyy, dd-mm-yyyy or Excel serial | '45000' → 2023-03-15 |
| `util.hora(t)`, `util.momento(f, h)` | Time (also a.m./p.m. and day fraction), date + time | |
| `util.horas(t)` | Duration in decimal hours | '7:30:00' → 7.5; '1 day, 2:00:00' → 26 |
| `util.cedula(t)`, `util.hash_cedula(t)` | Digits only; HMAC-SHA256 pseudonym | |
| `util.codigo_pdv`, `util.clave_pdv`, `util.formato_pdv`, `util.pdv_por_nombre` | Store code and format | 'STO 022 CENTRO' → '22', 'STO'; 'TIENDA NOT FOOD' → 'NOTFOOD' |
| `util.cliente`, `util.programa`, `util.servicio` | Client, business line and service from columns + folder | |
| `util.periodo_factura`, `util.tipo_factura`, `util.cliente_factura` | Billing period, invoice type and client from file/sheet names | |
| `util.acotar(n, max)` | Drop values that don't fit the target column | |

## SQL 40 · Quarantine

Rows that fail the minimum checks never reach the model. They go to `cuarentena.fila` with batch, sheet, row, rule and reason; the original stays in `raw`.

| Rule | Applies to | Reason |
|---|---|---|
| `SUBTOTAL` | 2024 payroll | Per-person subtotal row; used for reconciliation, not loaded. |
| `SIN_CEDULA` | payroll | No ID: totals or incomplete rows. |
| `SIN_LLAVE` / `LLAVE_INVALIDA` | shifts, orders | Missing `id_disponibilidad`/`codigo_pedido`, or longer than 40 chars. |
| `FECHA_INVALIDA` / `FECHA_FUERA_RANGO` | all | Unparseable date / outside 2023–2027. |
| `SIN_MEDIDAS` | payroll | No value, hours or orders. |
| `HORAS_INVALIDAS` | shifts | Executed hours outside 0–24. |
| `PRUEBA` | orders | Test store ("TIENDA PRUEBA"). |

A batch sending more than 5 % of its rows to quarantine (`calidad.max_pct_cuarentena_lote`) opens a CALIDAD incident.

## SQL 50 · Dimensions

- `dim_cliente`: append new clients.
- `dim_pdv` (SCD type 2): new stores valid from 2023-01-01; a change in name, zone, city, region or cost center closes the current version (yesterday) and opens a new one (today); filling a previously empty value updates in place.
- `dim_asociado`: upsert by `cedula_hash` with latest name, role, link type, home city, first/last active day.

## SQL 70 · Facts

| Fact | Dedup key | Load strategy |
|---|---|---|
| `fact_pedido` | `codigo_pedido` | Highest priority row wins. **Upsert**: `pedido_id` is stable across runs, `actualizado_en` changes only when data changes. Orders no longer in any valid source are deleted. |
| `fact_turno` | `id_disponibilidad` | Same as orders; hours are filled from another version only when it has hours > 0. |
| `fact_liquidacion` | (worker, day, store, service) | The highest-priority **batch** for that key wins and all its rows are kept. Rebuilt every run. |
| `fact_facturacion` | one version per invoice (rule R6) | Rebuilt every run from `stg.facturacion` rows with `motivo IS NULL`. |

Every discarded record goes to `control.duplicado` with key, winning batch, losing batch and rule. Unknown dimension values point to the `-1` member.

## SQL 80 · Batch close and reconciliation

1. Per batch: `periodo_desde` / `periodo_hasta`, `filas_cargadas`, `filas_rechazadas`, status `OK`.
2. Record in `gobierno.linaje` which batch fed which fact this run.
3. **Reconciliation per pay file** (`control.conciliacion`): Excel total (per-person subtotals when present, else the sum of rows) vs loaded total (what landed in `fact_liquidacion` from that file + what a higher-precedence file already covers for the same keys). It reconciles when the difference is ≤ $1,000 or ≤ 0.5 % (`calidad.tolerancia_conciliacion_*`, **threshold pending confirmation**). Billing files reconcile the same way against `fact_facturacion`.

```mermaid
flowchart LR
  EX["Excel total<br/>(subtotals or sum of rows)"] --> C{"abs(loaded − Excel)<br/>≤ max($1,000 or 0.5 %)"}
  CA["Loaded in fact_*<br/>+ covered by a higher-<br/>precedence file"] --> C
  C -- "yes" --> OK["dentro_umbral = true"]
  C -- "no" --> NO["CNC rule fails → incident"]
```

## SQL 90 · Mart views

Recreates the `mart` views and grants read access to `analista` and `datos_personales`. See [01-overview › Consumption](01-overview.md#consumption).

## Quality rules

`gobierno.ejecutar_reglas(corrida)` runs the 20 catalog rules, stores results in `gobierno.resultado_calidad` and opens incidents for failures. See [08-governance](08-governance.md) and [08b catalog](08b-governance-catalog.md).

## Incremental runs and cost

If nothing changed on `G:`, no workbook is opened, but `stg` and the model are still recomputed from `raw` so any new rule applies everywhere. That is what makes runs idempotent; the price is that transformation time grows with the full raw history (about an hour on the full data set). The next optimization, if needed, is transforming only affected batches.
