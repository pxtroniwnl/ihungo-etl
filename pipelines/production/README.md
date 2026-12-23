# Production pipeline (planned)

> **Design, not code.** Nothing here runs yet, and the tools can still change. This folder reserves the place so the work starts without mixing with the [historical pipeline](../historical/README.md).

Every X minutes it will read orders from **WUALA** and shifts from **ALLOCATOR**, clean them, and apply ihungo's own payroll (*liquidación*) and billing (*facturación*) rules.

```mermaid
flowchart TB
  W["<b>WUALA</b><br/>orders, API or JSON"]:::ext --> S1
  A["<b>ALLOCATOR</b><br/>shifts, API or JSON"]:::ext --> S1
  S1["<b>1. Extract and validate</b><br/>Python: httpx + Pydantic"]:::py --> S2
  S2[("<b>2. Store the original</b><br/>PostgreSQL: raw schema, JSONB")]:::pg --> S3
  S3["<b>3. Clean and translate codes</b><br/>Python: Polars, load with psycopg"]:::py --> S4
  S4[("<b>4. Orders and shifts, no duplicates</b><br/>fact_pedido and fact_turno")]:::pg --> S5
  S5["<b>5. Calculate pay and charge</b><br/>Python: own rules, Decimal, pytest"]:::py --> S6
  S6[("<b>6. Payroll and billing</b><br/>provisional, then closed")]:::pg --> S7
  S7["<b>7. Dashboards and queries</b><br/>Django, read-only over summaries"]:::web
  R["<b>Scheduler, every X minutes</b><br/>cron first, Celery + Redis later<br/>one run at a time"]:::sch --> S1 & S3 & S5
  T[("<b>Rates</b><br/>with validity dates")]:::pg --> S5
  classDef ext fill:#444,stroke:#999,color:#fff
  classDef py fill:#085041,stroke:#5dcaa5,color:#fff
  classDef pg fill:#0c447c,stroke:#85b7eb,color:#fff
  classDef sch fill:#633806,stroke:#ef9f27,color:#fff
  classDef web fill:#27500a,stroke:#97c459,color:#fff
```

Everything runs in Docker on an always-on server.

## Boundaries with the historical pipeline

- **Shared:** the database only. Table, function, grant and mart-view changes go in the root (`model/`, `governance/`, `sql/`), never here.
- **Not shared:** code, configuration and dependencies. This pipeline gets its own `pyproject.toml` when it starts.
- **Register every batch** in `dw.meta_lote` with `tipo_fuente` = `API` or `JSON`. The historical guard depends on it: facts loaded without such a batch would be unprotected.
- **Do not use the historical `stg.*` tables** (`stg.pedido`, `stg.turno`, `stg.liquidacion`, `stg.facturacion`, `stg.pdv`). A historical run drops and rebuilds them.
- **`raw.json_*` tables** may exist in the database, left over from the removed `recibir-json` prototype. Check them before reusing those names.

## To define before writing code

| Topic | Question |
|---|---|
| Sources | What can WUALA and ALLOCATOR deliver: API or JSON, which fields, which limits, how are corrections and cancellations reported? |
| Contracts | Written from that answer. The ones in [`contracts/`](contracts/README.md) are drafts from before it. |
| Frequency | How many minutes is X, and how far back does each run look for late changes? |
| Codes | How do their store and worker IDs map to ours (`dw.map_codigo_fuente`)? How do we identify people without sharing the salt? |
| Payroll and billing rules | To be declared by the business, with worked examples that become tests. |
| Rates | Source and validity. `dw.dim_tarifa` exists but is not loaded: every fact has `tarifa_id = -1`. |
| Provisional → closed | Who closes a period, and what happens to data that arrives after? The current facts have no such status. |
| Cutover | From which date does production own the data, so it does not overlap with history? |

Gaps and later phases: [roadmap](roadmap.md).
