# `governance/` — governance as code

| File | Role |
|---|---|
| `generar.py` | Defines `DOMINIOS` (domains and owners), `DOMINIO_TABLA`, `GLOSARIO` (official KPI definitions), `REGLAS` (20 quality rules: id, dimension, description, table, severity, threshold, total SQL, failing SQL) and `POLITICAS` (roles). Writes `sql/00_setup/04_catalogo.sql` (catalog, glossary, contracts from `pipelines/production/contracts/`, rules, policies) and `sql/00_setup/05_permisos.sql` (column-level grants from each column's classification in `model/esquema.py`). |
| `estructura.sql` | Copy of `sql/00_setup/02_gobierno.sql` (governance tables, `ejecutar_reglas`, `vw_*` views). The copy in `sql/` is the one that runs. |

```bash
uv run python governance/generar.py && uv run python docs/generar_docs.py
```

Concepts and how to operate them: [docs/governance](../docs/governance.md). Generated catalog: [docs/governance-catalog](../docs/governance-catalog.md).
