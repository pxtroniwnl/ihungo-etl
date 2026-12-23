# `sql/` — historical transformation steps

Run by `ihungo-etl correr`, in numeric order, followed by the root [`sql/40_marts/90_mart.sql`](../../../sql/README.md). Keep prefixes unique across both folders.

| Folder | Files | Run by | Purpose |
|---|---|---|---|
| `10_staging/` | `30_stg_liquidacion` · `31_stg_turno` · `32_stg_pedido` · `33_stg_pdv` · `34_stg_facturacion` | `correr` | Rebuild typed, unified `stg.*` from `raw.*` (all format variants). |
| `20_quarantine/` | `40_cuarentena` | `correr` | Tag invalid staging rows with a reason and rebuild `cuarentena.fila`. |
| `30_warehouse/` | `50_dimensiones` · `70_hechos` · `80_lotes` | `correr` | Dimensions (SCD2 stores, pseudonymized workers), facts (dedup by precedence, upsert/rebuild), batch close, lineage and reconciliation. |

> `stg.*` is dropped and rebuilt on every run, and `dw.fact_*` is recomputed from Excel only. That is why the pipeline refuses to run when the database holds batches from another pipeline.

Step-by-step behavior: [docs/pipeline-dag](../docs/pipeline-dag.md).
