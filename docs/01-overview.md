# 1. Overview: business context, sources and lineage

## The business in one paragraph

**ihungo** supplies last-mile delivery staff to retail clients in Colombia, mainly the supermarket chain **Olímpica**, plus Cruz Verde, Éticos, Salvator's, Hot Punto, IQVIA and CMX. Couriers (*domiciliarios*, by motorbike or car) and pickers (*alistadores*) work shifts inside client stores. ihungo **bills** each client (*facturación*) and **pays** each worker (*liquidación*). Orders come from the **Wuala** delivery app, and shifts come from the **Allocator** scheduling system. For years all of this lived in Excel workbooks on a shared Google Drive. This pipeline turns them into one governed analytical database, so margin, productivity and reconciliation can be measured instead of hand-assembled.

> **Phase 1 scope.** Everything described here is the historical consolidation ETL: it created the database and loaded the 2024–2026 history. Feeding the database continuously from APIs, JSON, manual uploads and other channels in a production system is the next phase ([12-roadmap-to-production](12-roadmap-to-production.md)).

## Glossary (Spanish → English)

Code identifiers, CLI commands and database objects keep their Spanish names. This table is the key.

| Spanish term | English meaning | Where you see it |
|---|---|---|
| asociado | worker (courier or picker), identified by a pseudonymized ID | `dim_asociado`, `asociado_id` |
| domiciliario / motorizado | courier (moto or car) | `dim_servicio` = MOTO / CARRO |
| alistador | picker (prepares orders in store) | `dim_servicio` = ALISTADOR |
| cédula | national ID number (personal data) | `dim_asociado.cedula`, `cedula_hash` |
| PDV (punto de venta), tienda | store / point of sale | `dim_pdv`, `pdv_id`, `codigo_pdv` |
| cliente, comercio | client retailer | `dim_cliente` |
| proveedor | staffing provider serving a store | `dim_proveedor`, `pdv_proveedor` |
| pedido | delivery order | `fact_pedido` |
| turno, disponibilidad | shift / availability slot | `fact_turno`, `id_disponibilidad` |
| liquidación | worker payroll (what ihungo pays per worker per day) | `fact_liquidacion` |
| facturación, factura | client billing / invoice (what ihungo charges) | `fact_facturacion` |
| tarifa | rate | `dim_tarifa` |
| quincena, Q1 / Q2 | billing fortnight (Olímpica: Q1 = 26th→10th, Q2 = 11th→25th) | `dim_fecha.quincena_corte` |
| programa | business line (ESTACIONES, FLASH, PEDIDOS_DEMANDA…) | `dim_programa` |
| lote | batch: one loaded file or JSON delivery | `dw.meta_lote`, `lote_id` |
| corrida | pipeline run | `control.corrida` |
| familia | one recognized sheet format (path + sheet + header rules) | `config/familias.yaml` |
| raíz | root folder that is scanned | `config.yaml → raices` |
| contrato | data contract (JSON Schema) | `contracts/` |
| cuarentena | quarantine (rejected rows with reason) | `cuarentena.fila` |
| gobierno | governance | `gobierno` schema |
| conciliación | reconciliation (file total vs loaded total) | `control.conciliacion` |
| precedencia, prioridad | which version wins when a record appears in several files | `control.lote_prioridad` |
| iniciar-base / correr / estado / recibir-json | init database / run / status / receive JSON | CLI |
| simular, completo, forzar, transformar | dry-run, full reload, force (drop & recreate), transform now | CLI flags |
| estado_carga: PENDIENTE, EXTRAIDO, OMITIDO, RECHAZADO, REEMPLAZADO, OK | batch status: pending, extracted, skipped (no known sheet), rejected, replaced by a newer version, loaded | `meta_lote.estado_carga` |
| severidad: BLOQUEO / CUARENTENA / ALERTA | blocking / quarantine / warning | quality rules |

## Data flow at a glance

```mermaid
flowchart LR
  subgraph SRC["SOURCES"]
    L1["02 - Liquidaciones<br/>fortnightly payroll workbooks"]
    F1["03 - Facturación<br/>Facturador 2.0, on-demand orders,<br/>validators, Explat/Allocator reports"]
    H1["HISTORICO FACTURACION<br/>billing per client 2024-2026"]
    JS["JSON batches<br/>(by contract)"]
    PM["TIENDAS POR PROVEEDOR.xlsx<br/>store-provider matrix"]
  end
  subgraph IN["INGEST (Python)"]
    INV["Inventory<br/>family + priority + SHA-256"]
    EXT["Extraction<br/>sheet + header + rows"]
    VAL["Contract validation<br/>JSON Schema"]
  end
  subgraph RAW["raw"]
    R1["liq_quincenal*"]
    R2["allocator"]
    R3["pedidos_wuala · pedidos_explat"]
    R4["parametros"]
    R5["fac_*"]
    R6["json_*"]
  end
  subgraph STG["stg"]
    S1["liquidacion"]
    S2["turno"]
    S3["pedido"]
    S4["pdv"]
    S5["facturacion"]
  end
  subgraph DW["dw (star)"]
    FL["fact_liquidacion"]
    FT["fact_turno"]
    FP["fact_pedido"]
    FF["fact_facturacion"]
    DIM["dim_* + pdv_proveedor"]
  end
  subgraph OUT["CONSUMPTION"]
    M["mart.vw_*"]
    G["gobierno.vw_*"]
  end
  L1 & F1 & H1 --> INV --> EXT --> R1 & R2 & R3 & R4 & R5
  JS --> VAL --> R6
  R1 --> S1
  R2 --> S2
  R3 --> S3
  R4 --> S4
  R5 --> S5
  R6 --> S1 & S2 & S3
  S1 --> FL
  S2 --> FT
  S3 --> FP
  S5 --> FF
  S1 & S2 & S3 & S4 --> DIM
  PM -->|scripts/maintenance/cargar_proveedores.py| DIM
  FL & FT & FP & FF & DIM --> M
  DW --> G
```

## Sources

Roots are configured in `config/config.yaml` (`raices`).

| Root | Google Drive folder | Contents |
|---|---|---|
| `liquidaciones` | `G:\Unidades compartidas\REPORTE FACTURACION WUALA\02 - Liquidaciones` | Worker payroll by year and type (fortnightly, weekly Eje/Occidente, weekly Rest+360). |
| `facturacion` | `G:\...\03 - Facturación` | Facturador 2.0 workbooks (rates + orders + Allocator), on-demand orders, validators, Explat/Allocator reports, support vehicles. |
| `historico` | `G:\...\HISTORICO FACTURACION` | Billing per client (`1 - OLIMPICA`, `3 - ÉTICOS`, `4 - SALVATORS`, `9 - HOT PUNTO MULTIPLE`…), 2024–2026. |
| `entrada_json` | `C:\ihungo-etl\entrada` | JSON batches from newer systems (not on Drive). |

Extensions read: `.xlsx`, `.xlsm`, `.xls`. Never read (`excluir_global`): active-user lists, `~$` temp files, "prueba", "copia", "(formulas)", "antiguo".

## How a sheet is recognized: families

A **family** (`config/familias.yaml`, 44 entries) is one sheet format. A sheet joins the first family where all three hold:

1. the file path matches the family's path patterns (and none of its exclusions);
2. the sheet name matches the family's sheet regex;
3. within the first 15 rows there is a header row containing **all** required columns.

Column names are normalized first: lowercase, no accents, `_` separators, duplicates suffixed `_2`. **The first required column is the row key:** rows without it are template rows (formulas dragged down) and are skipped. Families with `requeridas: []` store the whole sheet by position (`c1`, `c2`, …).

Several families can feed the same raw table (format variants across years):

| Raw table | Families | Feeds |
|---|---|---|
| `raw.liq_quincenal` | `liq_quincenal` (2025+) | `fact_liquidacion` |
| `raw.liq_quincenal_2024_domi` / `_alis` | `liq_quincenal_2024_*`, `liq_2024_domi_*`, `liq_2024_alis_*` | `fact_liquidacion` |
| `raw.liq_quincenal_2024_total` | `liq_2024_total_*` (Jan–Feb 2024: only totals per person and fortnight) | `fact_liquidacion` |
| `raw.allocator` | `allocator` | `fact_turno` |
| `raw.pedidos_wuala` / `raw.pedidos_explat` | `pedidos_wuala`, `pedidos_explat` | `fact_pedido` |
| `raw.parametros` | `parametros` | `dim_pdv` |
| `raw.fac_*` (10 tables) | 27 `fac_*` families (Olímpica totals and per-business detail, store summaries, on-demand, fixed staff, motos, Easy Track, concepts, vehicles, free-form invoices) | `fact_facturacion` |
| `raw.json_<contract>` | `pedidos_wuala`, `turnos_allocator`, `liquidacion_plataforma` contracts | `fact_pedido`, `fact_turno`, `fact_liquidacion` |

One file can feed several families. A Facturador 2.0 gives its `Sheet1` to `pedidos_wuala`, its `Allocator` sheet to `allocator` and its `Parametros` sheet to `parametros`. A file with no recognized sheet ends `OMITIDO`.

## Raw copy format

Each row is stored as `raw.<table>(lote_id, hoja, fila, datos jsonb)` with canonical text values: dates `YYYY-MM-DD`, timestamps `YYYY-MM-DD HH:MM:SS`, times `HH:MM:SS`, durations `H:MM:SS` (may exceed 24 h), integers without `.0`, booleans `true`/`false`.

## Column-level lineage

Transformations live in `sql/10_staging/` and `sql/30_warehouse/70_hechos.sql`. Cleaning functions `util.*` are in `sql/00_setup/03_control_util.sql`.

### Payroll → `dw.fact_liquidacion`

| Excel column (normalized) | Transformation | Target |
|---|---|---|
| `cedula_asocoiado` (2025+) / `identificacion` (2024) | `util.cedula` (digits only) → `util.hash_cedula` (HMAC) | `dim_asociado.cedula_hash` → `asociado_id` |
| `nombre_asociados` / `nombre_completo` | `util.limpio` (upper, no accents) | `dim_asociado.nombre` (PII) |
| `fecha_inicio_2` / `fecha` | `util.fecha` (ISO, dd/mm/yyyy, Excel serial) | `fecha_id` |
| `p_venta` / `punto_de_despacho` | `util.clave_pdv(client, text)`: 'STO 022 CENTRO' → '22'; other clients prefixed (CV-, ET-, SV-, HP-) | `pdv_id` (version valid on that date) |
| `comercio` (or the folder) | `util.cliente` | `cliente_id` |
| `servicios` | `util.servicio` → MOTO / CARRO / ALISTADOR | `servicio_id` |
| folder + store | `util.programa` → ESTACIONES, FLASH, PEDIDOS_DEMANDA, EJE_OCCIDENTE… | `programa_id` |
| `cant_horas`, `cant_pedidos` | `util.horas` (7:30:00 → 7.5), `util.num` | `horas`, `cant_pedidos` |
| `valor_horas`, `valor_pedidos`, `especiales`, `valor_a_pagar` | `util.num` | `valor_horas`, `valor_pedidos`, `valor_especiales`, `valor_pagado` |
| `q1_q2` | used only when the date is outside the calendar; otherwise `dim_fecha.quincena_corte` | `periodo_pago` |
| file, sheet, row | lineage | `lote_id`, `hoja_origen`, `fila_origen`, `id_origen` = lote:hoja:fila |

**2024 courier format.** A pivot table with daily rows (guaranteed vs produced amounts) plus one subtotal row per person saying whether they were paid GARANTIZADO, PRODUCCION, CARRO or ESPECIAL. The day's value follows that definition. For CARRO and ESPECIAL the agreed subtotal is spread over the person's days and flagged in `valor_especiales`. Subtotals are not loaded (quarantine reason `SUBTOTAL`) but are used for reconciliation.

### Allocator → `dw.fact_turno`

| Excel column | Target |
|---|---|
| `id_disponibilidad` | `id_disponibilidad` (natural key) |
| `cedula_asocoiado`, `nombre_asociados` | `asociado_id` (pseudonymized) |
| `comercio`, `p_venta` / `codigo_tienda`, `servicios` | `cliente_id`, `pdv_id`, `servicio_id`, `programa_id` |
| `ciudad`, `regional`, `cod_centro_costos` | `dim_pdv` attributes |
| `fecha_de_inicio` + `hora_de_inicio` (and end, and `*_real`) | `ts_inicio_programado`, `ts_fin_programado`, `ts_inicio_real`, `ts_fin_real`, `fecha_id` |
| `total_horas_programadas` / `total_horas_ejecutadas` / `horas_diurnas` / `horas_nocturnas` / `tiempo_de_mas` | `horas_*` (`util.horas`) |
| `valor_final_total_horas` | `valor_total_horas`; `valor_hora_aplicado` = value ÷ executed hours (negative values are loaded empty, VAL-03) |
| `proveedor_exter`, `dependiente` | `dim_asociado.vinculo` |

### Orders → `dw.fact_pedido`

- **Wuala export** (`raw.pedidos_wuala`): `codigo_pedido` (natural key), store and client, courier and picker IDs, client/Wuala creation, picking, tracking and finish timestamps, promise time (*assumption pending confirmation*), channel, order type, payment method, km, items, weight, cancelled/transferred/high-demand flags, monetary values (Confidential). `fuente` = DEMANDA if the row has on-demand columns, else APP_WUALA.
- **Explat / App.Wuala report** (`raw.pedidos_explat`): `codigo` → `codigo_pedido`, `punto_de_despacho` → store, `vehiculo`/`cargo` → service. Rows with order type `DISPONIBILIDAD` are shifts, not orders, and are dropped.
- **JSON by contract** (`raw.json_pedidos_wuala`): contract fields with ISO 8601 dates. External codes are translated through `dw.map_codigo_fuente`. `fuente` = API.

### Billing → `dw.fact_facturacion`

`sql/10_staging/34_stg_facturacion.sql` unions all `raw.fac_*` formats into `stg.facturacion` and applies business rules R1–R10:

- **R1** client by folder; program and invoice type by file and sheet;
- **R2** period from the file name (or the sheet name), then the folder;
- **R3** total and subtotal rows are not loaded;
- **R4** when one format appears on several sheets for the same period, the "A FACTURAR" sheet wins;
- **R5** Olímpica per-business detail wins only if it matches "Total Factura";
- **R6** one version per invoice (correction > v# > original, then the most recent);
- **R7** a restaurant's fortnightly consolidated invoice replaces the weeks it covers;
- **R8** for support vehicles, the consolidated invoice replaces the per-store table;
- **R9** "FACTURAS <mes> Q" is a control sheet;
- **R10** only periods from 2024 on, and none in the future.

Every row that is not loaded carries a `motivo` (reason); nothing is deleted. Details: [11-decisions-and-backlog](11-decisions-and-backlog.md#billing-20242026).

### Dimensions

| Target | From | Rule |
|---|---|---|
| `dim_pdv` | `stg.pdv`: `Parametros` sheet + every store seen in pay, shifts and orders | Most recent non-empty value per attribute; SCD type 2 when an attribute changes. |
| `dim_asociado` | IDs seen in payroll, shifts and orders | Key `cedula_hash`; latest name, role, link type, most frequent city, first/last active day. |
| `dim_cliente` | `util.cliente` on every source | New clients are appended. |
| `dim_fecha` | generated by `src/ihungo_etl/calendario.py` | 2023–2027 with holidays and billing fortnight. |
| `dim_programa`, `dim_servicio` | seeds (`sql/00_setup/06_semillas.sql`) | Fixed catalogs. |
| `dim_proveedor`, `pdv_proveedor` | `TIENDAS POR PROVEEDOR.xlsx` via `scripts/maintenance/cargar_proveedores.py` | Valid from load date; a store can have several providers. |
| `dim_tarifa` | pending (TARIFARIO sheet) | Only the `-1` member today. |

## Consumption

| Purpose | Where | Who |
|---|---|---|
| Dashboards | `mart.vw_pedidos`, `vw_turnos`, `vw_liquidacion`, `vw_facturacion` | `analista`, `datos_personales` |
| Regression base (store × day) | `mart.vw_base_regresion` | `analista`, `datos_personales` |
| KPI per store and fortnight | `mart.vw_kpi_pdv_quincena` | `analista`, `datos_personales` |
| Margin (billed − paid), yearly check | `mart.vw_margen`, `mart.vw_cuadre_anual` | `analista`, `datos_personales` |
| Store ↔ provider | `mart.vw_pdv_proveedor`, `vw_pdv_proveedores_tramo` | `analista`, `datos_personales` |
| Own queries | `dw.*` | per column classification |
| Column meanings, quality, lineage, incidents | `gobierno.vw_*` | everyone |
| Does each pay file reconcile? | `control.conciliacion` | ETL, `gobierno_admin` |

Mart views never contain an ID number or a name; people appear only as `asociado_id`.

### Trace a figure back to Excel

```sql
SELECT f.codigo_pedido, l.ubicacion AS file, f.hoja_origen AS sheet, f.fila_origen AS row, l.version_regla
FROM dw.fact_pedido f JOIN dw.meta_lote l USING (lote_id)
WHERE f.codigo_pedido = 'WUALA123456';

SELECT datos FROM raw.pedidos_wuala WHERE lote_id = 40 AND hoja = 'Sheet1' AND fila = 1234;  -- the raw row as it was
```
