# 10. Adding a source

Every source follows the same path: **batch → raw → stg → dw**, with lineage and governance.

> This page describes how to add sources **with the Phase 1 tooling** (Drive families and `recibir-json` on local files). In production, the channels change (API connectors, an ingestion endpoint, a manual upload portal), but each delivery still becomes a contract-validated batch. See [12-roadmap-to-production](12-roadmap-to-production.md).

## Case 1 · More Excel files in a known format

Nothing to do. Drop them in the Drive folders; the next run detects them (new or changed), assigns their family and integrates them. A corrected file replaces its previous version automatically.

## Case 2 · An Excel file with a new format

1. Add a family to `config/familias.yaml`:

   ```yaml
   - id: liq_semanal_eje
     descripcion: Pago semanal Eje y Occidente
     raiz: liquidaciones
     rutas: ['pago olimpica semanal eje y occ']
     hoja: '^detallado$'
     requeridas: [cedula, fecha, valor_a_pagar]   # the first one is the row key
     tabla_raw: raw.liq_semanal_eje
     sistema_origen: DRIVE_LIQUIDACION
     destino: [fact_liquidacion]
   ```

2. Dry-run without touching the data: `ihungo-etl correr --simular --familia liq_semanal_eje`.
3. Add its branch to the matching staging SQL (e.g. one more `UNION ALL` in `sql/10_staging/30_stg_liquidacion.sql`) producing the same columns as the other sources. If the raw table is new, add it to the staging file's raw-table guard as well.
4. If the format carries subtotals, reconcile them like the 2024 format (`sql/30_warehouse/80_lotes.sql`).
5. Add a synthetic-workbook test in `tests/` (see `tests/conftest.py`).
6. `ihungo-etl correr --familia liq_semanal_eje` and check `control.conciliacion` and `gobierno.vw_calidad_actual`.

For already-registered files that should now feed the new family without a full reload, see `scripts/maintenance/extraer_facturacion.py` and `extraer_liquidacion_2024.py` as templates.

## Case 3 · A JSON source or API (by contract)

```mermaid
flowchart LR
  A["1. Write the contract<br/>contracts/name.v1.json"] --> B["2. Data owner<br/>approves"]
  B --> C["3. raw.json_name<br/>(created automatically)"]
  C --> D["4. Branch in sql/10_staging/3x_stg_*.sql<br/>same stg columns"]
  D --> E["5. Code mappings in<br/>dw.map_codigo_fuente"]
  E --> F["6. Test with a batch<br/>recibir-json --transformar"]
  F --> G["7. Schedule delivery"]
```

**The contract** is a JSON Schema plus an `x-contrato` block:

```json
"x-contrato": {
  "nombre": "pedidos_wuala",
  "version": "1.1.0",
  "prioridad": 75,
  "sistema_origen": "APP_WUALA",
  "dueno_del_dato": "Operaciones",
  "frecuencia": "diaria, antes de las 6:00 a. m. (Bogotá)",
  "llave_natural": ["codigo_pedido"],
  "destino": "dw.fact_pedido",
  "manda_sobre": ["DRIVE_EXCEL"],
  "campos_pii": [],
  "rechazo": "Si el lote no cumple el esquema, se rechaza completo."
}
```

**Receiving a batch:**

```powershell
.\.venv\Scripts\ihungo-etl recibir-json C:\ihungo-etl\entrada\pedidos_20261216.json --contrato pedidos_wuala --transformar
```

- **Invalid** (missing field, bad date, value outside the catalog): batch `RECHAZADO`, CONTRATO incident with details, exit code 2.
- **Valid:** lands in `raw.json_<name>` with the contract's priority (default 95). With `--transformar` it is integrated immediately, otherwise on the next run.
- **Same file twice** (same fingerprint): nothing happens.

**Code translation.** Each system names the same store or person differently. `dw.map_codigo_fuente` says that external code `X` from system `Y` is store `pdv_id` or worker `asociado_id`:

```sql
INSERT INTO dw.map_codigo_fuente (entidad, sistema_origen, codigo_externo, id_interno, vigente_desde, estado, aprobado_por)
VALUES ('PDV', 'APP_WUALA', 'TND-0022',
        (SELECT pdv_id FROM dw.dim_pdv WHERE codigo_pdv = '22' AND vigente_hasta IS NULL),
        '2026-12-01', 'APROBADO', 'Data steward');
```

Contracts never carry clear national IDs. When a contract needs a person key it uses `cedula_hash` (HMAC-SHA256 with `IHUNGO_SAL_CEDULA`), which means the producer must hold the salt; otherwise use the source system's own ID plus `map_codigo_fuente`.

**Versioning.** A new optional field bumps the minor version (1.1.0). Removing or changing a field bumps the major (2.0.0): create `name.v2.json` and notify the owner before activating it.

## Case 4 · An API to poll

Same pattern: a small script downloads the response, saves it as a file in the JSON inbox and calls `recibir-json`. Every call becomes a batch with fingerprint, lineage and validation, scheduled like the daily run.
