# 1. Arquitectura del ETL

## En una frase

Python lee los Excel de Google Drive **sin modificarlos** y copia cada fila, tal cual, a PostgreSQL. A partir de ahí, todo el trabajo lo hace SQL dentro de la base: limpiar, unificar formatos, deduplicar, cargar el modelo estrella, revisar la calidad y dejar vistas listas para consultar. A ese patrón se le llama **ELT**: extraer, cargar y después transformar.

## Por qué así

| Decisión | Por qué |
|---|---|
| **ELT y no ETL clásico** | La copia cruda (`raw`) se guarda completa. Si una regla de limpieza cambia, se vuelve a transformar desde `raw` sin releer los Excel. Cada cifra se puede rastrear hasta su archivo, hoja y fila. |
| **Python solo para leer** | Python lee Excel muy bien (`python-calamine`, solo lectura y rápido). La lógica de negocio queda en SQL, donde cualquiera puede leerla y probarla. |
| **PostgreSQL 16 en Docker, en el PC de ihungo** | Los datos son sensibles y no salen de la empresa. Docker hace que la instalación sea igual en cualquier PC y fácil de mover a un servidor después. |
| **Python nativo en Windows** | La unidad `G:` de Google Drive para escritorio solo existe en Windows. Docker no la ve. |
| **Incremental por huella** | Hay cientos de archivos y algunos pesan 100 MB. Solo se vuelve a leer un archivo si cambió. |
| **Gobernanza como código** | El diccionario, las reglas de calidad, los dueños y los permisos se generan desde el mismo código del modelo, así que no se desactualizan. |

## Componentes

```mermaid
flowchart LR
  subgraph PC["PC de ihungo (Windows)"]
    direction LR
    subgraph DRIVE["Google Drive para escritorio (G:) - SOLO LECTURA"]
      L["02 - Liquidaciones"]
      H["HISTORICO FACTURACION"]
      F["03 - Facturación"]
    end
    J["Carpeta de entrada JSON<br/>C:\ihungo-etl\entrada"]
    subgraph PY["ETL en Python (.venv)"]
      CLI["ihungo-etl<br/>iniciar-base · correr · estado · recibir-json"]
      INV["inventario.py<br/>recorre y huella SHA-256"]
      LEC["lector_excel.py<br/>detecta hoja y encabezado"]
      EXT["extractor.py<br/>COPY a raw"]
    end
    subgraph DOCKER["Docker Desktop"]
      PG[("PostgreSQL 16<br/>ihungo-postgres<br/>127.0.0.1:5432")]
    end
    TAREA["Tarea programada<br/>6:30 a. m."]
  end
  CONS["Consumo<br/>DBeaver · Power BI · Excel · Python"]

  L & H & F -->|"lectura"| INV
  J -->|"validación JSON Schema"| CLI
  TAREA --> CLI
  CLI --> INV --> LEC --> EXT -->|"COPY"| PG
  CLI -->|"ejecuta sql/*.sql"| PG
  PG -->|"vistas mart y dw, por rol"| CONS
```

## Capas dentro de PostgreSQL

Cada capa es un esquema. Los datos fluyen de izquierda a derecha.

```mermaid
flowchart LR
  RAW["raw<br/>copia fiel de cada fila<br/>(JSON por fila)"] --> STG["stg<br/>tipado y unificado<br/>(se recrea en cada corrida)"]
  STG --> CUA["cuarentena<br/>filas que no cumplen<br/>y por qué"]
  STG --> DW["dw<br/>modelo estrella<br/>hechos y dimensiones"]
  DW --> MART["mart<br/>vistas para consumo<br/>sin datos personales"]
  CTRL["control<br/>corridas, archivos vistos,<br/>prioridad, duplicados, conciliación"] -.-> RAW & DW
  GOB["gobierno<br/>catálogo, glosario, reglas,<br/>linaje, incidentes, accesos"] -.-> DW
  UTIL["util<br/>funciones de limpieza"] -.-> STG
```

| Esquema | Qué guarda | Quién lo lee |
|---|---|---|
| `raw` | Una tabla por familia de archivo (`raw.liq_quincenal`, `raw.allocator`, `raw.pedidos_wuala`...). Cada fila del Excel queda como un JSON con su lote, hoja y número de fila. | Solo el ETL |
| `stg` | Tablas tipadas y unificadas (`stg.liquidacion`, `stg.turno`, `stg.pedido`, `stg.pdv`). Se recrean en cada corrida. | Solo el ETL |
| `cuarentena` | `cuarentena.fila`: filas rechazadas, con regla y motivo. El dato original sigue en `raw`. | ETL y `gobierno_admin` |
| `dw` | El modelo estrella: 4 hechos, 7 dimensiones y 2 tablas de metadatos. | Todos los roles, según la clasificación de cada columna |
| `mart` | Vistas listas: pedidos, turnos, liquidación, base de regresión, KPI por tienda y quincena, margen. | `analista` y `datos_personales` |
| `control` | Bitácora operativa: corridas, archivos vistos, prioridad de lotes, duplicados descartados, conciliación. | ETL y `gobierno_admin` |
| `gobierno` | Catálogo, glosario, contratos, reglas y resultados de calidad, linaje, incidentes, políticas de acceso. | Todos los roles |
| `util` | Funciones de limpieza: números, fechas, horas, cédulas, códigos de tienda, cliente y programa. | Solo el ETL |

## Stack

| Pieza | Versión | Para qué |
|---|---|---|
| PostgreSQL | 16 (imagen `postgres:16`) | Base de datos. Extensiones `unaccent` (quitar tildes) y `pgcrypto` (HMAC para seudonimizar cédulas). |
| Docker Desktop | con WSL 2 | Correr PostgreSQL en Windows. Volumen `ihungo_pgdata` para que los datos sobrevivan a reinicios. |
| Python | 3.11 o superior | El ETL. |
| python-calamine | ≥ 0.3 | Lectura de `.xlsx` / `.xlsm` en modo solo lectura, rápida y sin Excel instalado. |
| psycopg 3 | ≥ 3.2 | Conexión a PostgreSQL y `COPY` masivo. |
| jsonschema | ≥ 4.21 | Validar lotes JSON contra su contrato. |
| PyYAML | ≥ 6 | Configuración. |
| pytest + openpyxl | desarrollo | Pruebas con Excel sintéticos. |

## Estructura del repositorio

```
ihungo-etl/
├── config/
│   ├── config.yaml          rutas de origen, exclusiones, precedencia, umbrales de calidad
│   └── familias.yaml        qué hojas se leen, de qué carpetas y a qué tabla raw van
├── contratos/               contratos JSON Schema de las fuentes nuevas
├── docs/                    esta documentación (+ las páginas HTML del modelo y la arquitectura)
├── gobierno/                estructura del esquema gobierno y generador del catálogo y los permisos
├── ihungo_etl/              el paquete Python (cli, inventario, lector, extractor, calendario, db)
├── modelo/                  definición del modelo (fuente única) y generador del DDL y la página
├── scripts/                 PowerShell para Windows: instalar, correr, respaldar, programar
├── sql/                     todo el SQL, en el orden en que se ejecuta (00 → 90)
├── tests/                   pruebas con datos sintéticos
├── docker-compose.yml       PostgreSQL 16
└── .env.example             plantilla de claves (el .env real nunca se sube)
```

## Seguridad y privacidad

- **Origen intocable.** El ETL abre los Excel en modo lectura (`open(..., "rb")` y calamine). No hay ninguna instrucción que escriba, mueva o borre en `G:`.
- **Nada sale de la red.** PostgreSQL publica el puerto solo en `127.0.0.1`. Nadie fuera del PC puede conectarse hasta que se decida abrirlo.
- **Cédulas seudonimizadas.** `util.hash_cedula()` calcula HMAC-SHA256 con la sal de `.env`. La sal vive solo en la sesión del ETL (`set_config('ihungo.sal', ...)`) y nunca se guarda en una tabla.
- **Permisos por columna.** Los `GRANT` salen de la clasificación de cada columna (Interna, Confidencial, Personal). Ver [Gobernanza](06_gobernanza.md).
- **Exclusiones.** Archivos de USUARIOS ACTIVOS, temporales `~$`, copias, pruebas y versiones "(formulas)" o "antiguo" nunca se leen.
- **Git sin datos.** `.env`, `*.xlsx`, `*.xlsm`, `*.csv` y las carpetas `datos/`, `entrada/`, `logs/` y `respaldos/` están en `.gitignore`. Las pruebas usan datos inventados.
