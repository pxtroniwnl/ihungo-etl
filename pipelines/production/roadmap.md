# Project status and roadmap to production

> Written on 2026-12-22, before the repository was split. The current design is in the [README](README.md); this page keeps the gap analysis and later phases. Where they differ, the README wins.

## Where the project is today

> **What exists today is Phase 1: the historical consolidation ETL.** Its job was to take years of Excel workbooks (2024–2026) from Google Drive, consolidate them, and **create and populate the database**: the star schema, governance, quality rules and mart views.
>
> **It is not yet a production ingestion system.** It runs on one Windows PC, is started by hand or by a scheduled task, and reads mostly from a synced Drive folder.

```mermaid
flowchart LR
  P1["<b>Phase 1 · DONE</b><br/>Historical consolidation ETL<br/>Excel 2024-2026 → PostgreSQL<br/>star schema v2.2 + governance"]:::done
  P2["<b>Phase 2 · NEXT</b><br/>Production platform<br/>server deployment, orchestration,<br/>monitoring, CI/CD"]:::next
  P3["<b>Phase 3 · NEXT</b><br/>Continuous multi-source ingestion<br/>APIs · JSON · manual uploads ·<br/>files · events"]:::next
  P4["<b>Phase 4 · LATER</b><br/>Consumption at scale<br/>company-wide BI, data products,<br/>self-service"]:::later
  P1 --> P2 --> P3 --> P4
  classDef done fill:#2e7d32,stroke:#1b5e20,color:#fff
  classDef next fill:#1168bd,stroke:#0b4884,color:#fff
  classDef later fill:#999,stroke:#6b6b6b,color:#fff
```

| | Phase 1 (historical pipeline) | Production target |
|---|---|---|
| Goal | One-off and periodic consolidation of history; create the DB | Continuous, reliable ingestion that feeds daily operations |
| Sources | Excel on a synced Google Drive (`G:`), JSON files dropped in a folder | APIs (pull and push), JSON batches, manual file uploads, SFTP/cloud storage, events |
| Runtime | One Windows PC, Docker Desktop, PowerShell + Task Scheduler | Server or cloud, containerized, with an orchestrator |
| Trigger | Manual command or a daily 06:30 task | Schedules, events (file arrived, API webhook), on-demand from a UI |
| Processing | Full re-transformation of all raw history every run | Incremental, per batch or per partition |
| Access | `127.0.0.1` only | Company network, authenticated users and services |
| Operations | Logs in `logs\`, `estado` command, `gobierno.vw_*` | Alerts, dashboards, on-call runbook, SLAs per source |
| Delivery | Manual install | CI/CD with tests and migrations |

## What Phase 1 already gives the production system

These parts were designed for continuous ingestion and carry over as-is:

- **The database itself:** layers `raw → stg → cuarentena → dw → mart`, the star model v2.2 and every historical record, with lineage down to file, sheet and row.
- **Batch model:** every delivery is a `dw.meta_lote` row with fingerprint, source system, contract, status and priority. Any new channel (API call, upload, file) becomes a batch the same way.
- **Draft contracts** ([`contracts/`](contracts/README.md)): to be rewritten from what WUALA and ALLOCATOR can deliver.
- **Precedence and deduplication:** which source wins when several carry the same record (`control.lote_prioridad`, `control.duplicado`).
- **Code mapping:** `dw.map_codigo_fuente` translates each system's store and person codes to warehouse keys.
- **Governance as code:** catalog, quality rules, incidents, reconciliation and column-level access are generated, not hand-maintained.
- **Pseudonymization:** HMAC on national IDs, so personal data never reaches facts or marts.

## What is missing for production

| Area | Gap today | Needed |
|---|---|---|
| Ingestion channels | Only the Drive walker | An ingestion layer: API connectors (pull), an HTTP endpoint for pushes/webhooks, a manual upload channel, a landing zone for files |
| Hosting | Windows PC with `G:` | Server/cloud deployment; Drive (if still needed) read through its API instead of a mounted drive |
| Orchestration | One linear CLI run | An orchestrator with per-source schedules, retries, backfills and dependencies |
| Incremental processing | Every run recomputes all raw history (~1 h on full data) | Transform only affected batches or partitions |
| Reliability | A failed extraction is not retried incrementally ([known risk #1](../historical/docs/decisions-and-backlog.md#known-risks)) | Retries, dead-letter handling, idempotent re-delivery |
| Security | Local access only, secrets in a `.env` file | Authentication for users and services, secret manager, network policies, audit |
| Observability | Logs and SQL views | Metrics, alerts on failed runs, freshness and quality SLAs per source |
| Delivery | Manual install, no CI | CI (tests, lint, SQL checks), versioned schema migrations, staging environment |
| Settlement platform | Draft contracts only; nothing produces them | Exporter or API push from the platform into the ingestion layer |

## Proposed target architecture

> **Proposal, not a decision.** The technologies (orchestrator, cloud vs on-premise, API framework, storage) are still to be chosen. The diagram shows the **roles** the system needs, and how they reuse what Phase 1 built.

```mermaid
flowchart LR
  subgraph SRC["Sources"]
    API["External APIs<br/>(Wuala, Allocator, …)<br/>pull"]:::ext
    PUSH["Source systems<br/>(settlement platform, …)<br/>push / webhooks"]:::ext
    UP["Users<br/>manual file upload<br/>(Excel, CSV, JSON)"]:::ext
    FILES["File drops<br/>Drive API · SFTP · cloud bucket"]:::ext
  end

  subgraph ING["Ingestion layer (Phase 3)"]
    CON["API connectors<br/>scheduled pulls"]:::new
    EP["Ingestion endpoint<br/>auth + contract validation"]:::new
    UI["Upload portal<br/>file + contract selection"]:::new
    LZ[("Landing zone<br/>immutable raw files,<br/>one per batch")]:::new
  end

  ORCH["Orchestrator (Phase 2)<br/>schedules · events · retries · backfills"]:::new

  subgraph CORE["Phase 1 core (reused)"]
    REG["Batch registration<br/>meta_lote · fingerprint · priority"]:::reuse
    VAL["Contract validation<br/>contracts/*.json"]:::new
    DB[("PostgreSQL warehouse<br/>raw → stg → cuarentena → dw → mart<br/>+ gobierno, control")]:::reuse
  end

  MON["Monitoring & alerts<br/>freshness · quality · failures"]:::new
  BI["BI · analysts · data products"]:::ext

  API --> CON --> LZ
  PUSH --> EP --> LZ
  UP --> UI --> LZ
  FILES --> LZ
  LZ --> ORCH
  ORCH --> REG --> VAL --> DB
  ORCH -->|"incremental SQL steps"| DB
  DB --> BI
  DB --> MON
  ORCH --> MON

  classDef reuse fill:#2e7d32,stroke:#1b5e20,color:#fff
  classDef new fill:#1168bd,stroke:#0b4884,color:#fff
  classDef ext fill:#999,stroke:#6b6b6b,color:#fff
```

Legend: green = built in Phase 1 and reused · blue = to build · grey = external.

**Guiding principles for the next phases:**

1. **Every channel ends as a batch.** Whatever the entry point (API, upload, file, webhook), the payload is stored unchanged in a landing zone, registered in `meta_lote` with a fingerprint, and validated against its contract. One path into `raw`, so lineage, reprocessing and governance work the same for every source.
2. **Contracts first.** No new source goes live without a versioned contract approved by its data owner ([contracts](contracts/README.md)).
3. **The warehouse model stays the integration point.** New sources add staging branches; facts, dimensions, marts and governance keep their shape.
4. **History stays reproducible.** The Phase 1 historical load remains re-runnable from `raw`, and Excel remains one more source type, not a special case.

## Open decisions for Phase 2–3

| Decision | Options to evaluate |
|---|---|
| Hosting | On-premise server in ihungo's network vs managed cloud (DB + containers) |
| Orchestrator | Lightweight scheduler vs a workflow orchestrator with retries and backfills |
| Ingestion endpoint | Small HTTP service in front of the existing contract validation vs a managed ingestion service |
| Landing zone | Object storage bucket vs database table of raw payloads |
| Manual uploads | Simple web upload portal vs a watched shared folder with access control |
| Drive access | Keep the Windows `G:` mount for history only vs Google Drive API |
| Identity of people across systems | Shared HMAC salt in producers vs source IDs + `map_codigo_fuente` |
| Processing model | Keep SQL-in-PostgreSQL transforms (made incremental) vs adopt a transformation framework |

Record each decision in [decisions-and-backlog](../historical/docs/decisions-and-backlog.md) when it is taken.
