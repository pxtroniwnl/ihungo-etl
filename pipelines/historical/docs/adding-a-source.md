# Adding a source

Every source follows the same path: **batch → raw → stg → dw**, with lineage and governance.

> Excel only. WUALA, ALLOCATOR and any other API/JSON source belong to the [production pipeline](../../production/README.md).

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
