# `contracts/` — data contracts

Every JSON source that feeds the ETL has a contract: a JSON Schema (Draft 2020-12) plus an `x-contrato` block stating owner, frequency, natural key, destination table, priority and which source wins when two carry the same record.

| Contract | Source system | Destination | Priority |
|---|---|---|---|
| `pedidos_wuala.v1.json` (v1.1.0) | APP_WUALA | `dw.fact_pedido` | 75 (below the Facturador, which carries billing values) |
| `turnos_allocator.v1.json` | Allocator | `dw.fact_turno` | 75 |
| `liquidacion_plataforma.v1.json` | settlement platform | `dw.fact_liquidacion` | 100 |

## Rules

- One file per contract and major version: `<name>.v<major>.json`.
- Semantic versioning: a new optional field bumps the minor (1.1.0); removing or changing a field bumps the major (2.0.0) and the data owner is notified before activation.
- No contract carries clear national IDs, names, e-mails or phones. People are identified by the source system's ID (translated through `dw.map_codigo_fuente`) or by `cedula_hash` (HMAC with the shared salt).
- `ihungo-etl recibir-json` validates the whole batch before storing it in `raw.json_<name>`. A non-compliant batch is rejected whole (`meta_lote.estado_carga = RECHAZADO`, BLOQUEO incident).
- Contracts are also loaded into `gobierno.contrato` by `governance/generar.py`.

## Adding a source

1. Write the contract and get the data owner's approval.
2. The raw table `raw.json_<name>` is created automatically (`jsonb` per record).
3. Add its branch to `sql/10_staging/3x_stg_<target>.sql`, producing the same `stg` columns as the other sources.
4. Load code mappings (stores, clients, people) into `dw.map_codigo_fuente`.
5. Test with a sample batch: `ihungo-etl recibir-json sample.json --contrato <name> --transformar`.

Full guide: [docs/10-adding-a-source](../docs/10-adding-a-source.md).
