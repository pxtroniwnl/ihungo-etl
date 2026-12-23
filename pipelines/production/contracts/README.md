# Draft contracts

> **Drafts, not agreements.** They were written before knowing what WUALA and ALLOCATOR can deliver. The final contracts will be based on that answer, and may replace these completely. No code validates against them today.

Each file is a JSON Schema (Draft 2020-12) plus an `x-contrato` block: owner, frequency, natural key, destination, priority and which source wins when two carry the same record.

| Draft | Source | Destination |
|---|---|---|
| `pedidos_wuala.v1.json` (1.1.0) | WUALA | `dw.fact_pedido` |
| `turnos_allocator.v1.json` (1.0.0) | ALLOCATOR, through the settlement platform | `dw.fact_turno` |
| `liquidacion_plataforma.v1.json` (1.0.0) | settlement platform | `dw.fact_liquidacion` |

`governance/generar.py` loads them into `gobierno.contrato` with status `BORRADOR`. After changing one, run the generator from the repository root.

## Conventions worth keeping

- One file per contract and major version: `<name>.v<major>.json`. A new optional field bumps the minor; removing or changing a field bumps the major.
- No clear national IDs, names, e-mails or phones. Identify people by the source system's ID, translated through `dw.map_codigo_fuente`, or by `cedula_hash`, which requires the producer to hold the salt.
