# Data governance

Governance is **generated and maintained by the pipeline**, not a separate document. Owners, dictionary, quality rules, grants and lineage live in tables of the `gobierno` schema and are refreshed every run. The generated tables (domains, glossary, rules, roles, access matrix) are listed in [Governance catalog](governance-catalog.md).

```mermaid
flowchart TB
  subgraph CODE["Code (single source, in Git)"]
    ESQ["model/esquema.py<br/>tables, columns, classification"]
    DES["model/descripciones.py<br/>long descriptions"]
    GEN["governance/generar.py<br/>domains, glossary, rules, roles"]
    CON["pipelines/production/contracts/*.json<br/>source contracts (drafts)"]
  end
  subgraph DB["PostgreSQL: gobierno schema"]
    CAT["catalogo_tabla / catalogo_columna<br/>→ vw_diccionario"]
    DOM["dominio (owners)"]
    GLO["glosario (official KPIs)"]
    REG["regla_calidad"]
    RES["resultado_calidad<br/>→ vw_calidad_actual, vw_puntaje_calidad"]
    LIN["linaje → vw_linaje_tabla"]
    INC["incidente → vw_incidentes_abiertos"]
    POL["politica_acceso + revision_acceso"]
    CTR["contrato"]
  end
  PERM["column-level GRANTs<br/>(sql/00_setup/05_permisos.sql)"]
  ETL["every ETL run"]
  ESQ & DES --> CAT
  GEN --> DOM & GLO & REG & POL
  CON --> CTR
  ESQ --> PERM
  ETL --> LIN
  ETL -->|"ejecutar_reglas()"| RES --> INC
  ETL -->|"broken contract,<br/>unreadable file,<br/>quarantine > 5 %"| INC
```

## 1. Ownership

Each table belongs to a **domain**. Each domain has an **owner** (decides business rules, approves access and definition changes), a **steward** (reviews quality, handles incidents) and a **technical custodian** (runs the ETL and the database).

| Domain | Tables |
|---|---|
| Facturación (billing) | `fact_facturacion`, `dim_cliente` |
| Liquidación (payroll) | `fact_liquidacion`, `dim_asociado` |
| Operación (operations) | `fact_pedido`, `fact_turno`, `dim_pdv`, `dim_servicio`, `dim_proveedor`, `pdv_proveedor` |
| Comercial | `dim_tarifa`, `dim_programa` |
| Metadatos | `meta_lote`, `map_codigo_fuente`, `dim_fecha` |

Owners are job titles today. **Pending:** real names in `governance/generar.py` (`DOMINIOS`).

## 2. Classification and access

Every `dw` column has a classification in `model/esquema.py`; grants are generated from it.

| Classification | Includes | `lector` | `analista` | `datos_personales` |
|---|---|---|---|---|
| **Internal** | dates, stores, counts, hours, codes, lineage | yes | yes | yes |
| **Confidential** | money: charges, pay, rates | no | yes | yes |
| **Personal** | worker ID and name (`dim_asociado.cedula`, `nombre`) | no | no | yes |

Plus two technical roles: `etl_carga` (writes every layer) and `gobierno_admin` (maintains catalog, rules, mappings and incidents).

Grants are native PostgreSQL column privileges: `SELECT cedula FROM dw.dim_asociado` as `analista` returns *permission denied*. Mart views never expose personal data.

```sql
-- grant access to a person
CREATE ROLE ana LOGIN PASSWORD 'strong-password' IN ROLE analista;
INSERT INTO gobierno.revision_acceso (usuario, rol, otorgado_en, aprobado_por, proxima_revision)
VALUES ('ana', 'analista', current_date, 'Billing lead', current_date + 180);
```

**Pseudonymization.** `cedula_hash` = HMAC-SHA256(ID, secret salt). It is stable (same ID → same hash, so sources join) and irreversible without the salt, which lives only in `.env`.

## 3. Dictionary and glossary

- **Technical dictionary:** `gobierno.vw_diccionario` (table, column, type, key, classification, description, rule, domain, owner). Markdown version: [data-dictionary](data-dictionary.md).
- **Business glossary:** `gobierno.glosario` holds the official definition and formula of each KPI (delivered order, orders per hour, operating margin…), so two teams never compute the same thing two ways.

## 4. Data quality

Two levels:

1. **Row level (quarantine):** each row that fails the minimum is set aside with its reason without stopping the load. See [pipeline-dag › SQL 40](../pipelines/historical/docs/pipeline-dag.md#sql-40--quarantine).
2. **Table level (rules):** 20 rules across 8 quality dimensions, each with severity and threshold.

| Dimension | Question | Rule prefix |
|---|---|---|
| Uniqueness (Unicidad) | Does a record appear once? | UNI |
| Integrity (Integridad) | Does every fact point to a known store / person / provider? | INT |
| Completeness (Completitud) | Are mandatory fields there? Months without cancellations? | COM |
| Validity (Validez) | Are values in possible ranges? Do batches meet their contract? | VAL, CTR |
| Consistency (Consistencia) | Are data coherent with each other (e.g. delivery after dispatch, periods ≤ 35 days)? | CON |
| Currency (Vigencia) | Do rates not overlap? | VIG |
| Reconciliation (Conciliación) | Does the loaded total match the Excel total? | CNC |
| Timeliness (Oportunidad) | Does data arrive on time? | OPO |

```sql
SELECT * FROM gobierno.vw_calidad_actual;     -- latest result per rule
SELECT * FROM gobierno.vw_puntaje_calidad;    -- 0-100 score per table and dimension
SELECT * FROM gobierno.resultado_calidad WHERE regla_id = 'CNC-01' ORDER BY evaluado_en;   -- trend
```

**Adding a rule:** add a tuple to `REGLAS` in `governance/generar.py` (id, dimension, description, table, severity, threshold, total SQL, failing SQL), regenerate (`governance/generar.py`, `docs/generar_docs.py`) and apply `sql/00_setup/04_catalogo.sql` (rules use `ON CONFLICT … DO UPDATE`).

## 5. Lineage

| Level | Where | Answers |
|---|---|---|
| **Row** | `lote_id`, `hoja_origen`, `fila_origen`, `id_origen` on every fact + `raw` | Which file, sheet and row did this figure come from? |
| **Batch** | `dw.meta_lote` | Which file, folder, fingerprint, period, rows received/loaded/rejected, status? |
| **Table** | `gobierno.linaje` → `gobierno.vw_linaje_tabla` | Which sources feed each table, rows per batch per run, freshness? |

```mermaid
flowchart LR
  FILE["Excel on G:<br/>(path, sheet, row)"] -->|"meta_lote.ubicacion<br/>+ sha256"| LOTE["dw.meta_lote<br/>lote_id"]
  LOTE -->|"lote_id, hoja, fila"| RAW["raw.*"]
  RAW --> STG["stg.*<br/>(keeps lote, hoja, fila)"]
  STG -->|"lote_id, hoja_origen,<br/>fila_origen, id_origen"| FACT["dw.fact_*"]
  STG -->|"lote, hoja, fila, motivo"| CUA["cuarentena.fila"]
  FACT -. "gobierno.linaje<br/>(batch → table, rows)" .-> LOTE
  FACT -. "control.duplicado<br/>(winner / discarded)" .-> LOTE
```

Also recorded: `control.corrida` (every run, mode, ETL and model version, who and how it ended), `control.duplicado` (every record discarded by precedence) and `control.conciliacion` (Excel total vs loaded, per file).

## 6. Incidents

| Type | When | Severity |
|---|---|---|
| CALIDAD | a rule fails | the rule's |
| CALIDAD | a batch sends > 5 % of its rows to quarantine | ALERTA |
| CONTRATO | an Excel file cannot be read | ALERTA |
| CONTRATO | a JSON batch breaks its contract | BLOQUEO |

```mermaid
stateDiagram-v2
  [*] --> ABIERTO: detected by the ETL
  ABIERTO --> EN_REVISION: steward takes it
  EN_REVISION --> RESUELTO: source fixed, re-run
  EN_REVISION --> ACEPTADO: owner accepts the risk
  RESUELTO --> [*]
  ACEPTADO --> [*]
```

```sql
SELECT * FROM gobierno.vw_incidentes_abiertos;   -- with owner and days open
UPDATE gobierno.incidente SET estado = 'RESUELTO', cerrado_en = now(), resolucion = 'File fixed on Drive' WHERE incidente_id = 7;
```

## 7. Data contracts

Contracts belong to the production pipeline and today they are **drafts** (`BORRADOR` in `gobierno.contrato`): `pipelines/production/contracts/<name>.v<major>.json`, a JSON Schema plus an `x-contrato` block with owner, frequency, natural key, destination, precedence (`prioridad`, `manda_sobre`), personal fields and rejection rule. A non-compliant batch is rejected whole. See [contracts/README](../pipelines/production/contracts/README.md).

## 8. Source monitoring

| View | Purpose |
|---|---|
| `gobierno.vw_resumen_corrida` | Per run: batches read/loaded/rejected, failing rules, reconciliation gaps, new incidents. |
| `gobierno.vw_salud_fuentes` | Per source and month: batches, rejections, average delay in days. |
| `gobierno.vw_cobertura` | Days with and without data per source (`lotes_que_cubren = 0` is a gap). |

## 9. Change lifecycle

1. **Model change** (new column/table): edit `model/esquema.py` and `descripciones.py`, run the three generators, commit. Dictionary, grants and docs update themselves.
2. **Business-rule change** (precedence, tolerance, exclusions): edit `pipelines/historical/config/config.yaml` and record it in [decisions-and-backlog](../pipelines/historical/docs/decisions-and-backlog.md).
3. **Source change:** version the contract (minor = new optional field; major = removed/changed field, owner notified).
