# 6. Sequence diagrams

How the components talk to each other over time. The participants are the CLI (`src/ihungo_etl/cli.py`), its modules, the file system and PostgreSQL.

## `ihungo-etl correr` (incremental run)

```mermaid
sequenceDiagram
  autonumber
  actor Op as Operator / Task Scheduler
  participant CLI as cli.cmd_correr
  participant CFG as config.cargar
  participant INV as inventario
  participant FS as Google Drive (G:)
  participant EXT as extractor + lector_excel
  participant DB as PostgreSQL

  Op->>CLI: ihungo-etl correr
  CLI->>CFG: load .env, config.yaml, familias.yaml
  CLI->>DB: asegurar_tablas_raw (CREATE TABLE IF NOT EXISTS raw.*)
  CLI->>INV: recorrer(cfg)
  INV->>FS: os.walk roots (no file opened)
  FS-->>INV: paths, size, mtime
  INV-->>CLI: candidates (families, priority) + excluded
  CLI->>DB: INSERT control.corrida (EN_CURSO) · COMMIT
  CLI->>INV: registrar(candidates)
  loop each candidate
    INV->>DB: SELECT control.archivo_visto (size, mtime)
    alt unchanged
      INV-->>INV: skip
    else new or changed
      INV->>FS: read bytes → SHA-256
      INV->>DB: hash already in meta_lote?
      alt same hash elsewhere
        INV-->>INV: duplicate, skip
      else new version of a known path
        INV->>DB: old batch REEMPLAZADO · control.borrar_lote()
        INV->>DB: INSERT meta_lote PENDIENTE + lote_prioridad
      else brand new
        INV->>DB: INSERT meta_lote PENDIENTE + lote_prioridad
      end
      INV->>DB: UPSERT control.archivo_visto · COMMIT
    end
  end
  INV-->>CLI: batches to extract
  loop each batch
    CLI->>EXT: extraer_lote(lote_id, file)
    EXT->>FS: open workbook (calamine, read-only)
    EXT->>EXT: detectar() sheet + header per family
    alt unreadable
      EXT->>DB: meta_lote RECHAZADO + gobierno.incidente
    else no recognized sheet
      EXT->>DB: meta_lote OMITIDO
    else ok
      EXT->>DB: COPY rows → raw.<table> · gobierno.linaje
      EXT->>DB: meta_lote EXTRAIDO
    end
    EXT->>DB: COMMIT
  end
  CLI->>DB: execute sql 30,31,32,33,34,40,50,70,80,90 ({{params}})
  CLI->>DB: SELECT gobierno.ejecutar_reglas(corrida) · COMMIT
  CLI->>DB: cerrar_corrida → OK / CON_DIFERENCIAS
  CLI-->>Op: summary (rows per table, batches, rules, incidents)
  Note over CLI,DB: On any exception: ROLLBACK, corrida = FALLIDA, re-raise
```

> Batches are registered and committed **before** extraction (steps 9–20). If extraction of a file fails or the process dies, that file's `archivo_visto` entry already matches, so the next *incremental* run skips it. Use `--completo`, or touch the file, to recover. This is tracked in [11-decisions-and-backlog](11-decisions-and-backlog.md#known-risks).

## `ihungo-etl recibir-json FILE --contrato NAME [--transformar]`

```mermaid
sequenceDiagram
  autonumber
  participant SRC as Source system
  participant IN as JSON inbox
  participant CLI as cli.cmd_recibir_json
  participant CT as contracts/NAME.vN.json
  participant DB as PostgreSQL

  SRC->>IN: batch.json
  CLI->>IN: read file
  CLI->>CT: load schema + x-contrato (name from --contrato or lote.contrato)
  CLI->>CLI: Draft 2020-12 validation of the whole batch
  CLI->>DB: SHA-256 already in meta_lote?
  alt already received
    CLI-->>SRC: nothing to do (exit 0)
  else new
    alt invalid
      CLI->>DB: meta_lote RECHAZADO + lote_prioridad
      CLI->>DB: gobierno.incidente CONTRATO (BLOQUEO) · COMMIT
      CLI-->>SRC: exit code 2 + first errors
    else valid
      CLI->>DB: meta_lote EXTRAIDO + lote_prioridad (x-contrato.prioridad, default 95)
      CLI->>DB: COPY records → raw.json_NAME · COMMIT
      opt --transformar
        CLI->>DB: new corrida, SQL steps 30→90, quality rules
      end
    end
  end
```

## `ihungo-etl iniciar-base [--forzar]`

```mermaid
sequenceDiagram
  autonumber
  actor Op as Operator (instalar.ps1)
  participant CLI as cli.cmd_iniciar_base
  participant SQL as sql/00_setup/*.sql
  participant CAL as calendario.filas
  participant DB as PostgreSQL

  Op->>CLI: ihungo-etl iniciar-base
  CLI->>DB: dw.fact_pedido exists?
  alt exists and no --forzar
    CLI-->>Op: "already created" (exit 0)
  else
    opt --forzar
      CLI->>DB: DROP SCHEMA mart, stg, cuarentena, raw, gobierno, control, dw, util CASCADE
    end
    loop 00 → 07
      CLI->>SQL: read file
      CLI->>DB: execute
    end
    CLI->>CAL: 2023-01-01 … 2027-12-31
    CAL-->>CLI: rows with holidays + fortnight
    CLI->>DB: COPY dw.dim_fecha · COMMIT
    CLI->>DB: create raw tables for every family and contract
    CLI->>DB: execute sql/40_marts/90_mart.sql · COMMIT
    CLI-->>Op: "Base lista."
  end
```

## Developer flow: changing the model

```mermaid
sequenceDiagram
  actor Dev
  participant M as model/esquema.py + descripciones.py
  participant GM as model/generar.py
  participant GG as governance/generar.py
  participant GD as docs/generar_docs.py
  participant Git

  Dev->>M: add / change a column
  Dev->>GM: run
  GM-->>Dev: sql/00_setup/01_dw.sql + docs/html/modelo_estrella.html
  Dev->>GG: run
  GG-->>Dev: sql/00_setup/04_catalogo.sql + 05_permisos.sql
  Dev->>GD: run
  GD-->>Dev: docs/05, 07, 08b
  Dev->>Git: commit code + generated files together
```
