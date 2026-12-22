# 2. C4 model: context and containers

The [C4 model](https://c4model.com) describes a system at zoom levels. Level 1 (**Context**) shows the system as one box, with its users and the systems around it. Level 2 (**Containers**) opens that box and shows the deployable or runnable pieces. Diagrams use the C4 color convention: dark blue = person, blue = this system, light blue = container, grey = external. Level 3 (components) is in [03-architecture](03-architecture.md#python-components-c4-level-3).

> These diagrams show the system **as built in Phase 1** (historical consolidation, single Windows PC). The proposed production target, with API, JSON and manual-upload ingestion, is in [12-roadmap-to-production](12-roadmap-to-production.md#proposed-target-architecture).

## Level 1 — System context

```mermaid
flowchart TB
  analyst["<b>Billing / payroll analyst</b><br/>[Person]<br/>Prepares invoices and payroll<br/>in Excel, reads dashboards"]:::person
  manager["<b>Management</b><br/>[Person]<br/>Reads margin, productivity<br/>and reconciliation KPIs"]:::person
  steward["<b>Data steward</b><br/>[Person]<br/>Owns quality rules,<br/>incidents, access reviews"]:::person

  drive["<b>Google Drive</b><br/>[External system]<br/>Excel workbooks 2024-2026:<br/>payroll, billing, Facturador 2.0"]:::external
  wuala["<b>Wuala app</b><br/>[External system]<br/>Delivery orders"]:::external
  allocator["<b>Allocator</b><br/>[External system]<br/>Worker shifts"]:::external
  platform["<b>Settlement platform</b><br/>[External system, separate repo]<br/>New payroll system"]:::external

  etl["<b>ihungo-etl</b><br/>[Software system]<br/>ELT pipeline + governed<br/>star-schema warehouse (PostgreSQL 16)"]:::system

  bi["<b>Power BI / Excel / SQL clients</b><br/>[External system]<br/>Dashboards, ad-hoc analysis"]:::external

  analyst -->|maintains workbooks in| drive
  drive -->|"read-only (G: drive)"| etl
  wuala -->|"exports / JSON batches<br/>contract pedidos_wuala"| etl
  allocator -->|"exports / JSON batches<br/>contract turnos_allocator"| etl
  platform -->|"JSON batches<br/>contract liquidacion_plataforma"| etl
  etl -->|"mart views, role-based"| bi
  bi --> analyst
  bi --> manager
  steward -->|"reviews gobierno views,<br/>closes incidents"| etl
  classDef person fill:#08427b,stroke:#052e56,color:#fff
  classDef system fill:#1168bd,stroke:#0b4884,color:#fff
  classDef external fill:#999,stroke:#6b6b6b,color:#fff
  classDef container fill:#438dd5,stroke:#2e6295,color:#fff
  classDef db fill:#438dd5,stroke:#2e6295,color:#fff
```

**What matters at this level**

- Drive is the system of record for history. The ETL never writes to it.
- New systems hand data over through **versioned contracts**, not shared tables.
- Consumers only see the warehouse through PostgreSQL roles (`lector`, `analista`, `datos_personales`).

## Level 2 — Containers

```mermaid
flowchart LR
  analyst["<b>Analyst / BI user</b><br/>[Person]"]:::person
  drive["<b>Google Drive for desktop</b><br/>[External system]<br/>G: drive, synced shared drives"]:::external
  sources["<b>JSON producers</b><br/>[External systems]<br/>Wuala, Allocator,<br/>settlement platform"]:::external

  subgraph pc["ihungo Windows PC"]
    sched["<b>Task Scheduler</b><br/>[Container: Windows task]<br/>daily 06:30 run + backup"]:::container
    cli["<b>ihungo-etl CLI</b><br/>[Container: Python 3.11+]<br/>psycopg 3, python-calamine, jsonschema<br/>inventory, extract, run SQL, contracts"]:::container
    cfg["<b>Configuration</b><br/>[Container: YAML + JSON Schema]<br/>config/*.yaml, contracts/*.json"]:::container
    inbox["<b>JSON inbox</b><br/>[Container: folder]<br/>C:/ihungo-etl/entrada"]:::container
    pg[("<b>PostgreSQL 16</b><br/>[Container: Docker, 127.0.0.1:5432]<br/>raw, stg, cuarentena, dw,<br/>mart, control, gobierno, util")]:::db
    backup["<b>Backups</b><br/>[Container: pg_dump]<br/>last 14 dumps in respaldos/"]:::container
  end

  sched -->|starts| cli
  sched -->|starts| backup
  cli -->|reads| cfg
  drive -->|"walk + read Excel (read-only)"| cli
  sources -->|drop JSON batch| inbox
  inbox -->|recibir-json| cli
  cli -->|"COPY to raw, run sql/**,<br/>quality rules"| pg
  backup -->|pg_dump| pg
  pg -->|"SELECT mart, dw, gobierno<br/>(role-based grants)"| analyst
  classDef person fill:#08427b,stroke:#052e56,color:#fff
  classDef system fill:#1168bd,stroke:#0b4884,color:#fff
  classDef external fill:#999,stroke:#6b6b6b,color:#fff
  classDef container fill:#438dd5,stroke:#2e6295,color:#fff
  classDef db fill:#438dd5,stroke:#2e6295,color:#fff
```

| Container | Tech | Code |
|---|---|---|
| CLI | Python package `ihungo_etl` | [`src/ihungo_etl/`](../src/ihungo_etl/README.md) |
| SQL steps | PostgreSQL SQL / PL/pgSQL | [`sql/`](../sql/README.md) |
| Configuration | YAML, JSON Schema | [`config/`](../config/README.md), [`contracts/`](../contracts/README.md) |
| Warehouse | `postgres:16` container, volume `ihungo_pgdata` | `docker-compose.yml` |
| Ops scripts | PowerShell | [`scripts/ops/`](../scripts/README.md) |

**Deployment note.** Python runs natively on Windows because the `G:` Google Drive mount exists only there and Docker cannot see it. To move the database to a server, reuse `docker-compose.yml` there, bind it to the internal IP and point `IHUNGO_DB_URL` at it. The CLI stays on the PC that has `G:`.
