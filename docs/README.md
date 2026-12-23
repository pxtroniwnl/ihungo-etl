# Database documentation

What the database holds, what every column means, who may see it and how to move it. How the data got there is documented in each pipeline.

| Document | Answers |
|---|---|
| [Data model](data-model.md) | The star schema: facts, dimensions, keys. *(generated)* |
| [Data dictionary](data-dictionary.md) | Every column: type, key, classification, description. *(generated)* |
| [Governance](governance.md) | Owners, access, quality rules, lineage, incidents, contracts. |
| [Governance catalog](governance-catalog.md) | Domains, glossary, rules, roles, access matrix. *(generated)* |
| [Migration](migration.md) | How to move the local database to a server. |
| [`html/modelo_estrella.html`](html/modelo_estrella.html) | Interactive model page; download and open in a browser. *(generated, Spanish)* |

Pipelines: [historical](../pipelines/historical/docs/README.md) (layers, lineage from Excel, glossary) · [production](../pipelines/production/README.md) (design).

## Keeping docs current

```bash
uv run python model/generar.py        # sql/00_setup/01_dw.sql + docs/html/modelo_estrella.html
uv run python governance/generar.py   # sql/00_setup/04_catalogo.sql + 05_permisos.sql
uv run python docs/generar_docs.py    # data-model, data-dictionary, governance-catalog
```

The rest are written by hand. Rule: **no behavior change ships without its doc change.**
