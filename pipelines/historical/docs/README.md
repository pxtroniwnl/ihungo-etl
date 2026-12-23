# Historical pipeline documentation

| Document | Answers |
|---|---|
| [Overview](overview.md) | The business, the sources, the Spanish → English glossary, column-level lineage |
| [C4 context & containers](c4-context.md) | Who uses it, what feeds it, what runs where |
| [Architecture](architecture.md) | Why ELT, the database layers, the Python components, security |
| [Pipeline DAG](pipeline-dag.md) | What each step does, in which order |
| [Sequence diagrams](sequence-diagrams.md) | How the parts talk during `correr` and `iniciar-base` |
| [Operations](operations.md) | Install, run, check, troubleshoot |
| [Adding a source](adding-a-source.md) | New Excel files or formats |
| [Decisions & backlog](decisions-and-backlog.md) | What was decided, what is pending, known risks |
| [`html/arquitectura_etl.html`](html/arquitectura_etl.html) | Original architecture walkthrough (legacy, Spanish; predates the current layout) |

Data model, dictionary and governance belong to the database: [docs/](../../../docs/README.md).
