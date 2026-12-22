# `config/` — pipeline configuration

| File | Contents |
|---|---|
| `config.yaml` | `version_etl`, `version_modelo`; `raices` (root folders to scan: `liquidaciones`, `historico`, `facturacion`, `entrada_json`); `extensiones`; `excluir_global` (path fragments never read, compared lowercase and without accents); `precedencia` (path pattern → version → priority); `calidad` (quarantine and reconciliation thresholds); `lectura` (reader settings). |
| `familias.yaml` | The 44 **families**: one entry per recognized sheet format. |

## Family fields

```yaml
- id: liq_quincenal                 # unique id, used by --familia
  descripcion: ...                  # human description
  raiz: liquidaciones               # or raices: [...]
  rutas: ['pago quincenal']         # path fragments that must match (normalized)
  excluir: ['pendiente', 'novedad'] # path fragments that disqualify
  hoja: '^info\W*quincenal$'        # sheet-name regex
  requeridas: [cedula_asocoiado, ...]  # normalized header columns; the FIRST one is the row key ([] = store by position c1, c2…)
  tabla_raw: raw.liq_quincenal      # target raw table (several families may share one)
  sistema_origen: DRIVE_LIQUIDACION
  destino: [fact_liquidacion]
```

A sheet joins the **first** family that accepts it. Test changes with `ihungo-etl correr --simular --familia <id>`. Details: [docs/01-overview](../docs/01-overview.md#how-a-sheet-is-recognized-families).

Root paths are Windows paths (`G:\…`). Override them per run with `--raiz-liquidaciones`, `--raiz-historico`, `--raiz-facturacion`. Secrets never go here; they live in `.env`.
