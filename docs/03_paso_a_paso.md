# 3. Paso a paso del ETL

Una corrida (`ihungo-etl correr`) hace estos pasos en orden. Todo lo que pasa queda registrado en `control.corrida`.

```mermaid
flowchart TD
  A(["ihungo-etl correr"]) --> P0["0. Abrir corrida<br/>control.corrida = EN_CURSO"]
  P0 --> P1["1. Inventario<br/>recorre G: sin abrir los Excel"]
  P1 --> Q1{"¿Archivo nuevo<br/>o cambiado?"}
  Q1 -- "no (mismo tamaño y fecha)" --> SKIP["se salta"]
  Q1 -- "sí" --> H{"¿Huella SHA-256<br/>ya cargada?"}
  H -- "sí, en otra ruta" --> DUP["duplicado exacto:<br/>se omite"]
  H -- "no" --> REP{"¿Esa ruta tenía<br/>otra versión?"}
  REP -- "sí" --> BOR["versión vieja = REEMPLAZADO<br/>control.borrar_lote()"]
  REP -- "no" --> NUE
  BOR --> NUE["meta_lote nuevo = PENDIENTE<br/>+ prioridad"]
  NUE --> P2["2. Extracción<br/>hojas reconocidas → raw"]
  P2 --> Q2{"¿Se pudo leer?"}
  Q2 -- "no" --> RECH["RECHAZADO<br/>+ incidente CONTRATO"]
  Q2 -- "sin hojas reconocidas" --> OMI["OMITIDO"]
  Q2 -- "sí" --> EXTR["EXTRAIDO"]
  EXTR --> P3
  SKIP --> P3
  P3["3. Staging (sql/30-33)<br/>tipar y unificar formatos"] --> P4["4. Cuarentena (sql/40)"]
  P4 --> P5["5. Dimensiones (sql/50)"]
  P5 --> P7["7. Hechos (sql/70)<br/>deduplicar por precedencia"]
  P7 --> P8["8. Cierre de lotes (sql/80)<br/>periodos, linaje, conciliación"]
  P8 --> P9["9. Vistas mart (sql/90)"]
  P9 --> QC["Calidad<br/>gobierno.ejecutar_reglas()"]
  QC --> FIN{"¿Falló alguna regla<br/>de BLOQUEO?"}
  FIN -- "no" --> OK(["corrida OK"])
  FIN -- "sí" --> DIF(["corrida CON_DIFERENCIAS<br/>+ incidentes"])
```

Si algo falla a mitad de camino, la transacción se revierte y la corrida queda `FALLIDA`. Los Excel nunca se tocan, así que basta corregir y volver a correr.

## Paso 0. Crear la base (una sola vez)

`ihungo-etl iniciar-base` ejecuta, en orden:

| Archivo | Qué crea |
|---|---|
| `sql/00_esquemas.sql` | Extensiones `unaccent` y `pgcrypto`; esquemas `raw`, `stg`, `cuarentena`, `mart`, `util`. |
| `sql/01_dw.sql` | El modelo estrella (generado por `modelo/generar.py`). |
| `sql/02_gobierno.sql` | Esquemas `control` y `gobierno`: tablas, función `ejecutar_reglas`, vistas `vw_*`. |
| `sql/03_control_util.sql` | `control.archivo_visto`, `control.lote_prioridad`, `cuarentena.fila`, funciones `util.*` y `control.borrar_lote`. |
| `sql/04_catalogo.sql` | Catálogo, glosario, contratos, reglas y políticas (generado por `gobierno/generar.py`). |
| `sql/05_permisos.sql` | Roles y permisos por columna (generado). |
| `sql/06_semillas.sql` | Miembros -1, programas, servicios y clientes conocidos. |
| `sql/07_permisos_capas.sql` | Permisos de las capas internas. |
| calendario | `dim_fecha` 2023-2027 desde `ihungo_etl/calendario.py`. |
| `sql/90_mart.sql` | Vistas de consumo. |

## Paso 1. Inventario (`ihungo_etl/inventario.py`)

1. Recorre cada raíz con `os.walk`. **No abre los Excel** en este paso.
2. Descarta las extensiones que no son `.xlsx` o `.xlsm` y aplica `excluir_global`.
3. Asigna familias según la ruta y una **prioridad** según la regla de precedencia (ver abajo).
4. Compara con `control.archivo_visto`. Si el tamaño y la fecha de modificación no cambiaron, el archivo se salta sin leerlo. Si cambiaron, calcula su SHA-256 (lectura binaria, solo lectura).
5. Si esa huella ya existe en `dw.meta_lote`, es un duplicado exacto y se omite.
6. Si la misma ruta tenía otra huella, el archivo fue corregido: el lote viejo queda `REEMPLAZADO` y `control.borrar_lote()` quita todo lo que aportó (hechos, cuarentena y `raw`). El registro del lote viejo se conserva como historia.
7. Registra el lote en `dw.meta_lote` como `PENDIENTE`, con su sistema de origen, familias, ruta, huella, fecha de modificación y versión.

Con `--completo`, se ignora la comparación de tamaño y fecha, y se vuelven a extraer todos los archivos.

### Regla de precedencia

Cuando el mismo registro llega en varios archivos, gana el de mayor prioridad. La prioridad se decide por la ruta (primera coincidencia):

| Versión | Patrón en la ruta | Prioridad |
|---|---|---|
| VALIDACION | `validacion`, `validador` | 100 |
| FACTURADOR | `facturador` | 90 |
| PAGO | carpeta `pago ...` | 85 |
| CORRECCION | `correccion` | 80 |
| LIQUIDADOR | `liquidador` | 70 |
| INFO | `informacion`, `info`, `informe` | 50 |
| BASE | todo lo demás | 10 |

Ajustes en SQL:

- Exportación de Wuala +10 sobre el informe Explat.
- En turnos, +5 si la fila trae `valor_final_total_horas` (versión liquidada).
- Lotes JSON por contrato: prioridad 95.

Si hay empate, gana el archivo más reciente y después el de mayor `lote_id`. **Esta regla está pendiente de confirmar con el negocio.**

## Paso 2. Extracción (`ihungo_etl/extractor.py`, `lector_excel.py`)

1. Abre el archivo con calamine (solo lectura).
2. Para cada hoja, busca en las primeras 15 filas un encabezado con todas las columnas requeridas de alguna familia.
3. Copia las filas a `raw.<familia>` con `COPY`. Salta las vacías y las de plantilla, y se detiene tras 50 filas vacías seguidas.
4. Registra en `gobierno.linaje` cuántas filas aportó cada hoja.
5. El lote queda `EXTRAIDO`. Si no tenía hojas reconocidas queda `OMITIDO`. Si el archivo está dañado queda `RECHAZADO`, se abre un incidente y la corrida sigue con los demás.

## Paso 3. Staging (`sql/30`–`33`)

Se recrea `stg` completo desde `raw`, ignorando los lotes `REEMPLAZADO` y `RECHAZADO`. Aquí se unifican los formatos de cada año, se tipan fechas, horas y valores, se resuelven cliente, tienda, servicio y programa, y se seudonimizan las cédulas.

| Archivo | Resultado |
|---|---|
| `30_stg_liquidacion.sql` | `stg.liquidacion`: tres formatos (2025+, 2024 domiciliarios, 2024 alistadores) → uno. Incluye el tratamiento de la tabla dinámica 2024. |
| `31_stg_turno.sql` | `stg.turno`: todas las variantes de la exportación del Allocator. |
| `32_stg_pedido.sql` | `stg.pedido`: exportación de Wuala + informe Explat + JSON por contrato. |
| `33_stg_pdv.sql` | `stg.pdv`: catálogo de tiendas consolidado. |

Funciones de limpieza (`util`):

| Función | Qué hace | Ejemplo |
|---|---|---|
| `util.limpio(t)` | Mayúsculas, sin tildes, espacios simples | ' Facturación  ' → 'FACTURACION' |
| `util.num(t)` | Número en formato colombiano o de EE. UU. | '1.234.567,89', '$ 65.000' → 65000 |
| `util.fecha(t)` | ISO, dd/mm/aaaa, dd-mm-aaaa o serial de Excel | '45000' → 2023-03-15 |
| `util.hora(t)`, `util.momento(f, h)` | Hora (también a. m./p. m. y fracción de día) y fecha + hora | |
| `util.horas(t)` | Duración en horas decimales | '7:30:00' → 7,5; '1 day, 2:00:00' → 26 |
| `util.cedula(t)`, `util.hash_cedula(t)` | Solo dígitos; seudónimo HMAC-SHA256 | |
| `util.codigo_pdv`, `util.clave_pdv`, `util.formato_pdv` | Código y formato de tienda | 'STO 022 CENTRO' → '22', 'STO' |
| `util.cliente`, `util.programa`, `util.servicio` | Cliente, línea de negocio y servicio desde columnas y carpeta | |
| `util.acotar(n, max)` | Descarta valores que no caben en la columna destino | |

## Paso 4. Cuarentena (`sql/40_cuarentena.sql`)

Las filas que no cumplen lo mínimo no entran al modelo. Quedan en `cuarentena.fila` con lote, hoja, fila, regla y motivo. El dato original sigue en `raw`.

| Regla | Aplica a | Motivo |
|---|---|---|
| `SUBTOTAL` | liquidación 2024 | Fila de subtotal por persona; se usa para conciliar, no se carga. |
| `SIN_CEDULA` | liquidación | Sin cédula: totales o filas incompletas. |
| `SIN_LLAVE` / `LLAVE_INVALIDA` | turnos, pedidos | Sin `id_disponibilidad` o `codigo_pedido`, o con más de 40 caracteres. |
| `FECHA_INVALIDA` | todas | La fecha no se pudo interpretar. |
| `FECHA_FUERA_RANGO` | todas | Fuera de 2023-2027. |
| `SIN_MEDIDAS` | liquidación | Sin valor, horas ni pedidos. |
| `HORAS_INVALIDAS` | turnos | Horas ejecutadas fuera de 0-24. |

Si un lote manda más del 5 % de sus filas a cuarentena (`calidad.max_pct_cuarentena_lote`), se abre un incidente de CALIDAD.

## Paso 5. Dimensiones (`sql/50_dimensiones.sql`)

- `dim_cliente`: agrega los clientes nuevos.
- `dim_pdv`, historia tipo 2:
  - Las tiendas nuevas entran con vigencia desde 2023-01-01.
  - Si cambia el nombre, zona, ciudad, regional o centro de costos, se cierra la versión vigente (ayer) y se abre otra desde hoy.
  - Los huecos (un valor vacío que ahora llega) se completan en la versión vigente, sin crear historia.
- `dim_asociado`: upsert por `cedula_hash`, actualizando nombre, cargo, vínculo, ciudad base y primer y último día con actividad.

## Paso 7. Hechos (`sql/70_hechos.sql`)

| Hecho | Llave para deduplicar | Cómo se carga |
|---|---|---|
| `fact_pedido` | `codigo_pedido` | Gana la fila de mayor prioridad. Se hace **upsert**: el `pedido_id` no cambia entre corridas y `actualizado_en` solo cambia si cambió el dato. Los pedidos que ya no están en ninguna fuente vigente se borran. |
| `fact_turno` | `id_disponibilidad` | Igual que pedidos. |
| `fact_liquidacion` | (asociado, día, tienda, servicio) | Gana el **lote** de mayor prioridad para esa llave; se conservan todas sus filas. Se reconstruye completo en cada corrida. |

Cada descarte queda en `control.duplicado` con la llave, el lote ganador, el lote descartado y la regla aplicada. Las dimensiones se resuelven por llave natural; lo que no se reconoce apunta al miembro -1.

## Paso 8. Cierre de lotes y conciliación (`sql/80_lotes.sql`)

1. Para cada lote: `periodo_desde` y `periodo_hasta` (fechas mínima y máxima de sus datos), `filas_cargadas`, `filas_rechazadas` y estado `OK`.
2. Registra en `gobierno.linaje` qué lote alimentó qué hecho en esta corrida.
3. **Conciliación de pagos por archivo** (`control.conciliacion`):
   - Total del Excel: sus subtotales por persona cuando los trae (formato 2024); si no, la suma de sus filas.
   - Total cargado: lo que quedó en `fact_liquidacion` de ese archivo más lo que otro archivo de mayor precedencia ya trae para las mismas llaves.
   - Cuadra si la diferencia es ≤ $1.000 o ≤ 0,5 % (`calidad.tolerancia_conciliacion_*`; **umbral por confirmar**).
   - Si no cuadra, falla la regla CNC-01, que es de BLOQUEO.

```mermaid
flowchart LR
  EX["Total del Excel<br/>(subtotales o suma de filas)"] --> C{"|cargado − Excel|<br/>≤ máx($1.000; 0,5 %)"}
  CA["Cargado en fact_liquidacion<br/>+ cubierto por otro archivo<br/>de mayor precedencia"] --> C
  C -- "sí" --> OK["dentro_umbral = true"]
  C -- "no" --> NO["CNC-01 FALLA → incidente"]
```

## Paso 9. Vistas de consumo (`sql/90_mart.sql`)

Recrea las vistas `mart` y da permiso de lectura a `analista` y `datos_personales`. Ver [Flujo de datos, sección 4](02_flujo_datos.md#4-cómo-sale).

## Calidad

`gobierno.ejecutar_reglas(corrida)` corre las 13 reglas del catálogo. Guarda el resultado en `gobierno.resultado_calidad` y abre incidentes por las que fallan. Ver [Gobernanza](06_gobernanza.md).

## Lote JSON por contrato

```mermaid
sequenceDiagram
  participant S as Sistema origen
  participant E as Carpeta entrada
  participant C as ihungo-etl recibir-json
  participant DB as PostgreSQL
  S->>E: lote.json
  C->>E: lee el lote
  C->>C: valida contra contratos/<nombre>.vN.json
  alt no cumple
    C->>DB: meta_lote RECHAZADO + incidente CONTRATO (BLOQUEO)
  else cumple
    C->>DB: meta_lote EXTRAIDO (prioridad 95)
    C->>DB: COPY a raw.json_<contrato>
    opt --transformar
      C->>DB: pasos 3 a 9 + reglas de calidad
    end
  end
```

## Qué hace una corrida incremental

Si nada cambió en `G:`, la corrida no abre ningún Excel. Aun así recalcula `stg` y el modelo desde `raw`, para aplicar cualquier regla nueva. Con las muestras eso tarda unos 20 segundos. Con la data completa conviene medirlo. Si crece mucho, el siguiente paso es transformar solo los lotes afectados.
