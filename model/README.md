# `model/` — star model, single source of truth

The star schema is defined once in Python and everything else is generated from it.

| File | Role |
|---|---|
| `esquema.py` | Tables (`T`), columns `(name, type, key, short description, rule/example, classification INT/CONF/PII)`, grain, purpose, source, owner, diagram order. |
| `descripciones.py` | Long descriptions per column (`D`), per foreign key (`FK`) and lineage columns (`LINAJE`). |
| `plantilla.html` | Template of the interactive model page. |
| `generar.py` | Writes `sql/00_setup/01_dw.sql` (DDL) and `docs/html/modelo_estrella.html`. |

```bash
uv run python model/generar.py
uv run python governance/generar.py   # catalog + grants also read esquema.py
uv run python docs/generar_docs.py    # ER diagram + dictionary docs
```

Descriptions are Spanish because they are loaded verbatim into the database catalog (`gobierno.catalogo_columna`). Rendered docs: [05-data-model](../docs/05-data-model.md), [07-data-dictionary](../docs/07-data-dictionary.md).
