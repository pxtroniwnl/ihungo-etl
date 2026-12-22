# ihungo-etl documentation

Everything about the billing and payroll pipeline: where each figure comes from, how it gets in, where it lands, how to query it and how it is governed. Diagrams are Mermaid, so GitHub and VS Code (`Ctrl+Shift+V` with the *Markdown Preview Mermaid* extension) draw them.

> **Scope of these docs: Phase 1, the historical consolidation ETL** that built and populated the database from the 2024–2026 Excel history. The production system (continuous ingestion from APIs, JSON, manual uploads and more) is the next phase and is described in [12 · Roadmap to production](12-roadmap-to-production.md). Read it first if you are joining to work on what comes next.

## Reading order

| # | Document | Answers | Diagrams |
|---|---|---|---|
| 1 | [Overview](01-overview.md) | What is the business, which sources exist, what does each Spanish term mean? Column-level lineage. | data flow |
| 2 | [C4 context & containers](02-c4-context.md) | Who uses the system, which external systems feed it, what runs where? | C4 L1, C4 L2 |
| 3 | [Architecture](03-architecture.md) | Why ELT, which layers the database has, which Python components exist, how data is protected. | layers, components |
| 4 | [Pipeline DAG](04-pipeline-dag.md) | What every step of a run does, in which order, and what it decides. | DAG, decision flow |
| 5 | [Data model](05-data-model.md) | The star schema: facts, dimensions, keys. *(generated)* | entity-relationship |
| 6 | [Sequence diagrams](06-sequence-diagrams.md) | How components talk during `correr`, `recibir-json` and `iniciar-base`. | sequence |
| 7 | [Data dictionary](07-data-dictionary.md) | Every column: type, key, classification, description. *(generated)* | — |
| 8 | [Governance](08-governance.md) · [8b catalog](08b-governance-catalog.md) | Owners, access, quality rules, lineage, incidents, contracts. *(8b generated)* | governance flow, incident states |
| 9 | [Operations](09-operations.md) | Install, run, schedule, back up, VS Code tasks, troubleshooting. | — |
| 10 | [Adding a source](10-adding-a-source.md) | New Excel format, JSON contract or API. | onboarding flow |
| 11 | [Decisions & backlog](11-decisions-and-backlog.md) | What was decided, what is pending, known risks. | — |
| 12 | [Roadmap to production](12-roadmap-to-production.md) | What Phase 1 delivered, what production needs, proposed target architecture, open decisions. | phases, target architecture |

Visual pages (download and open in a browser):

- [`html/modelo_estrella.html`](html/modelo_estrella.html): star model diagram, governance and browsable dictionary (generated, Spanish).
- [`html/arquitectura_etl.html`](html/arquitectura_etl.html): original architecture walkthrough (legacy, Spanish).

## Keeping docs current

Docs 5, 7 and 8b and the HTML model page are generated from code:

```bash
uv run python model/generar.py        # sql/00_setup/01_dw.sql + docs/html/modelo_estrella.html
uv run python governance/generar.py   # sql/00_setup/04_catalogo.sql + 05_permisos.sql
uv run python docs/generar_docs.py    # docs/05, 07, 08b
```

The rest are written by hand. Rule: **no behavior change ships without its doc change.**
