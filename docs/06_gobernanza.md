# 6. Gobernanza de datos

La gobernanza **la genera y la mantiene el ETL**: no es un documento aparte. Los dueños, el diccionario, las reglas de calidad, los permisos y el linaje viven en tablas del esquema `gobierno` y se actualizan en cada corrida. Las tablas generadas (dominios, glosario, reglas, roles y matriz de acceso) están en [6b. Catálogo de gobierno](06b_catalogo_gobierno.md).

```mermaid
flowchart TB
  subgraph CODIGO["Código (fuente única, en Git)"]
    ESQ["modelo/esquema.py<br/>tablas, columnas, clasificación"]
    DES["modelo/descripciones.py<br/>descripciones largas"]
    GEN["gobierno/generar.py<br/>dominios, glosario, reglas, roles"]
    CON["contratos/*.json<br/>contratos de fuentes"]
  end
  subgraph BASE["PostgreSQL: esquema gobierno"]
    CAT["catalogo_tabla / catalogo_columna<br/>→ vw_diccionario"]
    DOM["dominio (dueños)"]
    GLO["glosario (KPI oficiales)"]
    REG["regla_calidad"]
    RES["resultado_calidad<br/>→ vw_calidad_actual, vw_puntaje_calidad"]
    LIN["linaje<br/>→ vw_linaje_tabla"]
    INC["incidente<br/>→ vw_incidentes_abiertos"]
    POL["politica_acceso + revision_acceso"]
    CTR["contrato"]
  end
  PERM["GRANT por columna<br/>(sql/05_permisos.sql)"]
  ETL["Cada corrida del ETL"]
  ESQ & DES --> CAT
  GEN --> DOM & GLO & REG & POL
  CON --> CTR
  ESQ --> PERM
  ETL --> LIN
  ETL -->|"ejecutar_reglas()"| RES --> INC
  ETL -->|"contrato incumplido,<br/>archivo dañado,<br/>cuarentena > 5 %"| INC
```

## 1. Responsables (quién es dueño de qué)

Cada tabla pertenece a un **dominio**. Cada dominio tiene tres roles:

- **Dueño:** decide las reglas de negocio, aprueba accesos y cambios de definición.
- **Administrador:** revisa la calidad y atiende los incidentes del día a día.
- **Custodio técnico:** opera el ETL y la base.

| Dominio | Tablas |
|---|---|
| Facturación | `fact_facturacion`, `dim_cliente` |
| Liquidación | `fact_liquidacion`, `dim_asociado` |
| Operación | `fact_pedido`, `fact_turno`, `dim_pdv`, `dim_servicio` |
| Comercial | `dim_tarifa`, `dim_programa` |
| Metadatos | `meta_lote`, `map_codigo_fuente`, `dim_fecha` |

Los responsables están definidos como cargos. **Pendiente:** poner nombres reales en `gobierno/generar.py` (`DOMINIOS`).

## 2. Clasificación y acceso

Cada una de las 208 columnas tiene una clasificación en `modelo/esquema.py`. De ahí se generan los permisos:

| Clasificación | Qué incluye | `lector` | `analista` | `datos_personales` |
|---|---|---|---|---|
| **Interna** | Fechas, tiendas, conteos, horas, códigos, linaje | sí | sí | sí |
| **Confidencial** | Valores en dinero: cobros, pagos, tarifas | no | sí | sí |
| **Personal** | Cédula y nombre del asociado (`dim_asociado.cedula`, `nombre`) | no | no | sí |

Más dos roles técnicos: `etl_carga` (escribe en todas las capas) y `gobierno_admin` (mantiene catálogo, reglas, mapeos e incidentes).

Los permisos son de PostgreSQL, a nivel de columna. Si un `analista` pide `SELECT cedula FROM dw.dim_asociado`, la base responde *permission denied*. Si un `lector` consulta `fact_liquidacion` completa, también. Las vistas `mart` nunca exponen datos personales.

**Dar acceso a una persona:**

```sql
CREATE ROLE ana LOGIN PASSWORD 'clave-segura' IN ROLE analista;
INSERT INTO gobierno.revision_acceso (usuario, rol, otorgado_en, aprobado_por, proxima_revision)
VALUES ('ana', 'analista', current_date, 'Líder de facturación', current_date + 180);
```

**Seudonimización.** La cédula se convierte en `cedula_hash` = HMAC-SHA256(cédula, sal secreta). Es estable (la misma cédula siempre da el mismo hash, así se cruzan fuentes) y no se puede revertir sin la sal. La sal está solo en `.env`.

## 3. Diccionario y glosario

- **Diccionario técnico:** `gobierno.vw_diccionario`, con tabla, columna, tipo, llave, clasificación, descripción, regla o ejemplo, dominio y dueño. Versión en Markdown: [5. Diccionario de datos](05_diccionario_datos.md).
- **Glosario de negocio:** `gobierno.glosario` tiene la definición oficial y la fórmula de cada indicador (pedido entregado, productividad por hora, margen operativo...). Así dos áreas no calculan lo mismo de dos formas distintas.

## 4. Calidad de datos

Hay dos niveles de control:

1. **Por fila (cuarentena):** cada fila que no cumple lo mínimo se aparta con su motivo, sin detener la carga. Ver [Paso 4](03_paso_a_paso.md#paso-4-cuarentena-sql40_cuarentenasql).
2. **Por tabla (reglas):** 13 reglas en 8 dimensiones de calidad. Cada una con severidad y umbral:

| Dimensión | Pregunta que responde | Reglas |
|---|---|---|
| Unicidad | ¿Un registro aparece una sola vez? | UNI-01, UNI-02 |
| Integridad | ¿Todo hecho apunta a una tienda y una persona conocidas? | INT-01, INT-02 |
| Completitud | ¿Están los campos obligatorios? | COM-01 |
| Validez | ¿Los valores están en rangos posibles? ¿Los lotes cumplen su contrato? | VAL-01, VAL-02, CTR-01 |
| Consistencia | ¿Los datos son coherentes entre sí? | CON-01, CON-02 |
| Vigencia | ¿Las tarifas no se solapan? | VIG-01 |
| Conciliación | ¿Lo cargado cuadra con el total del Excel? | CNC-01 |
| Oportunidad | ¿Los datos llegan a tiempo? | OPO-01 |

Consultas útiles:

```sql
SELECT * FROM gobierno.vw_calidad_actual;          -- último resultado de cada regla
SELECT * FROM gobierno.vw_puntaje_calidad;         -- puntaje 0-100 por tabla y dimensión
SELECT * FROM gobierno.resultado_calidad WHERE regla_id = 'CNC-01' ORDER BY evaluado_en;   -- evolución
```

**Agregar una regla:** se añade una tupla a `REGLAS` en `gobierno/generar.py` con id, dimensión, descripción, tabla, severidad, umbral, SQL del total y SQL de fallidas. Después se regenera (`python gobierno/generar.py` y `python docs/generar_docs.py`) y se aplica `sql/04_catalogo.sql` (las reglas usan `ON CONFLICT ... DO UPDATE`).

## 5. Linaje

Hay linaje a tres niveles:

| Nivel | Dónde | Responde |
|---|---|---|
| **Fila** | `lote_id`, `hoja_origen`, `fila_origen`, `id_origen` en cada hecho + `raw` | ¿De qué archivo, hoja y fila salió esta cifra? |
| **Lote** | `dw.meta_lote` | ¿Qué archivo es, de qué carpeta, con qué huella, qué periodo cubre, cuántas filas trajo, cargó y rechazó, en qué estado quedó? |
| **Tabla** | `gobierno.linaje` → `gobierno.vw_linaje_tabla` | ¿Qué fuentes alimentan cada tabla, cuántas filas aportó cada lote en cada corrida y qué tan reciente es el dato? |

```mermaid
flowchart LR
  ARCH["Excel en G:<br/>(ruta, hoja, fila)"] -->|"meta_lote.ubicacion<br/>+ sha256"| LOTE["dw.meta_lote<br/>lote_id"]
  LOTE -->|"lote_id, hoja, fila"| RAW["raw.*"]
  RAW --> STG["stg.*<br/>(conserva lote, hoja, fila)"]
  STG -->|"lote_id, hoja_origen,<br/>fila_origen, id_origen"| FACT["dw.fact_*"]
  STG -->|"lote, hoja, fila, motivo"| CUA["cuarentena.fila"]
  FACT -. "gobierno.linaje<br/>(lote → tabla, filas)" .-> LOTE
  FACT -. "control.duplicado<br/>(ganador / descartado)" .-> LOTE
```

Además se registra:

- `control.corrida`: cada ejecución, con modo, versión del ETL y del modelo, quién la corrió y cómo terminó.
- `control.duplicado`: cada registro descartado por precedencia, con el lote que ganó.
- `control.conciliacion`: total del Excel contra total cargado, por archivo.

## 6. Incidentes

Un incidente se abre automáticamente cuando:

| Tipo | Cuándo | Severidad |
|---|---|---|
| CALIDAD | una regla falla | la de la regla |
| CALIDAD | un lote manda más del 5 % de sus filas a cuarentena | ALERTA |
| CONTRATO | un Excel no se puede leer | ALERTA |
| CONTRATO | un lote JSON no cumple su contrato | BLOQUEO |

```mermaid
stateDiagram-v2
  [*] --> ABIERTO: el ETL lo detecta
  ABIERTO --> EN_REVISION: el administrador del dominio lo toma
  EN_REVISION --> RESUELTO: se corrige la fuente y se vuelve a correr
  EN_REVISION --> ACEPTADO: el dueño acepta el riesgo
  RESUELTO --> [*]
  ACEPTADO --> [*]
```

```sql
SELECT * FROM gobierno.vw_incidentes_abiertos;   -- con responsable y días abierto
UPDATE gobierno.incidente SET estado = 'RESUELTO', cerrado_en = now(), resolucion = 'Archivo corregido en Drive' WHERE incidente_id = 7;
```

## 7. Contratos de datos

Cada fuente nueva entra con un contrato (`contratos/<nombre>.v<N>.json`). El contrato es un JSON Schema con un bloque `x-contrato` que define:

- dueño;
- frecuencia;
- llave natural;
- destino;
- qué fuente manda;
- campos personales;
- regla de rechazo.

Un lote que no cumple se rechaza completo. Ver [7. Fuentes nuevas](07_fuentes_nuevas.md).

## 8. Monitoreo de fuentes

| Vista | Para qué |
|---|---|
| `gobierno.vw_resumen_corrida` | Informe de cada corrida: lotes leídos, cargados y rechazados, reglas en falla, diferencias de conciliación, incidentes nuevos. |
| `gobierno.vw_salud_fuentes` | Por fuente y mes: lotes, rechazos y días promedio de retraso. |
| `gobierno.vw_cobertura` | Días con y sin datos por fuente (`lotes_que_cubren = 0` es un hueco). |

## 9. Ciclo de un cambio

1. **Cambio en el modelo** (nueva columna, nueva tabla): se edita `modelo/esquema.py` y `descripciones.py`, se corre `python modelo/generar.py`, `python gobierno/generar.py` y `python docs/generar_docs.py`, y se hace commit. El diccionario, los permisos y esta documentación quedan al día solos.
2. **Cambio en una regla de negocio** (precedencia, tolerancia, exclusiones): se edita `config/config.yaml` y se documenta en [Decisiones](09_decisiones_y_pendientes.md).
3. **Cambio en una fuente:** se versiona el contrato (cambio menor = campo opcional nuevo; cambio mayor = quitar o cambiar un campo, con aviso al dueño).
