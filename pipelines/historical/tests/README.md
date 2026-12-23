# `tests/`

pytest suite. All workbooks are **synthetic**, built with openpyxl in `conftest.py`; no real data is ever used.

| File | Covers |
|---|---|
| `test_normalizar_calendario.py` | Column-name normalization, Colombian holidays, billing fortnights. |
| `test_lector.py` | Sheet and header detection, template-row skipping, family path matching. |
| `test_facturacion.py` | Billing formats (`fac_*` families) detection and reading. |
| `test_proveedores.py` | Store-provider matrix parsing (`scripts/maintenance/cargar_proveedores.py`). |
| `test_sql_util.py` | `util.*` SQL functions against a real database (skipped unless `IHUNGO_TEST_DB_URL` points to a DB initialized with `iniciar-base`). |
| `test_freno.py` | The guard that stops the pipeline when the database holds batches from another pipeline. |

```bash
uv run pytest -q
IHUNGO_TEST_DB_URL=postgresql://user:pass@127.0.0.1:5432/test_db uv run pytest -q
```
