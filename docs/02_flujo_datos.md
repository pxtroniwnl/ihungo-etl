# 2. Flujo de datos: de dónde sale, cómo entra, a dónde va y cómo sale

## Vista general

```mermaid
flowchart LR
  subgraph ORIGEN["DE DÓNDE SALE"]
    L1["02 - Liquidaciones<br/>PAGO QUINCENAL<br/>(Info - QUINCENAL / Detallado 2024)"]
    L2["02 - Liquidaciones<br/>semanales, Guacarí, novedades"]
    F1["03 - Facturación<br/>Facturador 2.0, Pedidos x demanda,<br/>validadores, informes Explat/Allocator"]
    H1["HISTORICO FACTURACION<br/>por cliente"]
    JS["Lotes JSON<br/>(contratos)"]
  end
  subgraph ENTRA["CÓMO ENTRA"]
    INV["Inventario<br/>familia + prioridad + SHA-256"]
    EXT["Extracción<br/>hoja + encabezado + filas"]
    VAL["Validación de contrato<br/>JSON Schema"]
  end
  subgraph RAW["raw"]
    R1["liq_quincenal<br/>liq_quincenal_2024_domi<br/>liq_quincenal_2024_alis"]
    R2["allocator"]
    R3["pedidos_wuala<br/>pedidos_explat"]
    R4["parametros"]
    R5["json_pedidos_wuala"]
  end
  subgraph STG["stg"]
    S1["liquidacion"]
    S2["turno"]
    S3["pedido"]
    S4["pdv"]
  end
  subgraph DW["A DÓNDE VA: dw"]
    FL["fact_liquidacion"]
    FT["fact_turno"]
    FP["fact_pedido"]
    DP["dim_pdv"]
    DA["dim_asociado"]
    DC["dim_cliente"]
  end
  subgraph SALE["CÓMO SALE"]
    M["mart.vw_*<br/>pedidos, turnos, liquidación,<br/>base_regresion, kpi, margen"]
    G["gobierno.vw_*<br/>diccionario, calidad,<br/>linaje, incidentes"]
  end

  L1 --> INV
  L2 --> INV
  F1 --> INV
  H1 --> INV
  INV --> EXT
  EXT --> R1 & R2 & R3 & R4
  JS --> VAL --> R5
  R1 --> S1
  R2 --> S2
  R3 --> S3
  R5 --> S3
  R4 --> S4
  S1 & S2 & S3 --> S4
  S1 --> FL
  S2 --> FT
  S3 --> FP
  S4 --> DP
  S1 & S2 & S3 --> DA
  S1 & S2 & S3 --> DC
  FL & FT & FP & DP & DA & DC --> M
  DW --> G
```

## 1. De dónde sale

Las rutas están en `config/config.yaml` (sección `raices`). En la configuración se llaman así:

| Raíz | Carpeta en Google Drive | Qué hay |
|---|---|---|
| `liquidaciones` | `G:\Unidades compartidas\REPORTE FACTURACION WUALA\02 - Liquidaciones` | Pagos a asociados, por año (`LIQUIDACION 2024`, `LIQUIDACION 2025`, `LIQUIDACIÓN 2026`) y tipo (`PAGO QUINCENAL`, `PAGO OLIMPICA SEMANAL EJE Y OCC`, `PAGO SEMANAL REST Y OLIMP 360`). |
| `facturacion` | `G:\...\03 - Facturación` | Facturadores 2.0 (tarifario + pedidos + Allocator), pedidos por demanda, validadores, informes Explat y Allocator, vehículos de apoyo. |
| `historico` | `G:\...\HISTORICO FACTURACION` | Facturación por cliente (`1 - OLIMPICA`, `3 - ÉTICOS`, `4 - SALVATORS`, `9 - HOT PUNTO MULTIPLE`...). |
| `entrada_json` | `C:\ihungo-etl\entrada` | Lotes JSON de fuentes nuevas (no está en Drive). |

**Lo que nunca se lee** (`excluir_global`): USUARIOS ACTIVOS, archivos temporales `~$`, "prueba", "copia", "(formulas)", "antiguo" y, por ahora, la carpeta de restaurantes y el "facturador restaurantes 2.0".

## 2. Cómo entra

### 2.1 Clasificación por familia

Cada archivo se compara con las familias de `config/familias.yaml`. Una hoja entra a una familia si se cumplen tres condiciones:

1. La ruta del archivo cumple el patrón de la familia.
2. El nombre de la hoja cumple el patrón de la familia.
3. En las primeras 15 filas hay una fila de encabezado que contiene **todas** las columnas requeridas.

Los nombres de columna se normalizan antes de comparar: minúsculas, sin tildes, con `_`. Si una columna se repite, la segunda queda con `_2` (`Fecha Inicio`, `Fecha Inicio` → `fecha_inicio`, `fecha_inicio_2`).

| Familia | Raíces | Hoja | Columnas requeridas (la 1.ª es la llave de fila) | Va a |
|---|---|---|---|---|
| `liq_quincenal` | liquidaciones, carpetas "pago quincenal" (sin "pendiente" ni "novedad") | `Info - QUINCENAL` | cedula_asocoiado, fecha_inicio_2, servicios, valor_a_pagar | `raw.liq_quincenal` |
| `liq_quincenal_2024_domi` | igual | `Detallado domiciliario` | identificacion, fecha, valor_a_pagar | `raw.liq_quincenal_2024_domi` |
| `liq_quincenal_2024_alis` | igual | `Detallado alistador` | identificacion, fecha_inicio_2, suma_de_valor_garantizado_alistador | `raw.liq_quincenal_2024_alis` |
| `allocator` | las tres | cualquiera | id_disponibilidad, p_venta, cedula_asocoiado, fecha_de_inicio, hora_de_inicio | `raw.allocator` |
| `pedidos_wuala` | facturación, histórico | cualquiera | codigo_pedido, fecha_creacion_wuala, hora_creacion_wuala | `raw.pedidos_wuala` |
| `pedidos_explat` | las tres | `Explat` o `App.Wuala` | codigo, fecha_de_inicio, punto_de_despacho, identificacion | `raw.pedidos_explat` |
| `parametros` | facturación | `Parametros` | tiendas, codigo | `raw.parametros` |
| (JSON) `pedidos_wuala` | entrada JSON | arreglo `pedidos` | según `contratos/pedidos_wuala.v1.json` | `raw.json_pedidos_wuala` |

Un archivo puede alimentar varias familias. Por ejemplo, un Facturador 2.0 aporta su `Sheet1` a `pedidos_wuala`, su hoja `Allocator` a `allocator` y su hoja `Parametros` a `parametros`. Si un archivo no tiene ninguna hoja reconocida, queda **OMITIDO** en `dw.meta_lote` y se ve en el reporte.

### 2.2 Copia a raw

Cada fila se guarda como JSON en `raw.<familia>(lote_id, hoja, fila, datos)`. Los valores se convierten a texto canónico:

- fechas como `AAAA-MM-DD`;
- fecha y hora como `AAAA-MM-DD HH:MM:SS`;
- horas como `HH:MM:SS`;
- duraciones como `H:MM:SS` (pueden pasar de 24 h);
- enteros sin `.0`;
- booleanos como `true` / `false`.

Se saltan las filas vacías y las filas "de plantilla", que no traen la llave de la familia. Son fórmulas arrastradas hacia abajo que solo muestran ceros.

## 3. A dónde va: linaje por columna

Las transformaciones están en `sql/30`–`33` (staging) y `sql/70` (hechos). Las funciones `util.*` están en `sql/03_control_util.sql`.

### 3.1 Liquidación → `dw.fact_liquidacion`

| Columna en el Excel (normalizada) | Transformación | Columna destino |
|---|---|---|
| `cedula_asocoiado` (2025+) / `identificacion` (2024) | `util.cedula` (solo dígitos) → `util.hash_cedula` (HMAC) | `dim_asociado.cedula_hash` → `asociado_id` |
| `nombre_asociados` / `nombre_completo` | `util.limpio` (mayúsculas, sin tildes) | `dim_asociado.nombre` (PII) |
| `fecha_inicio_2` / `fecha` | `util.fecha` (ISO, dd/mm/aaaa, serial de Excel) | `fecha_id` |
| `p_venta` / `punto_de_despacho` | `util.clave_pdv(cliente, texto)`: 'STO 022 CENTRO' → '22'; otros clientes con prefijo (CV-, ET-, SV-, HP-) | `pdv_id` (versión vigente en la fecha) |
| `comercio` (o la carpeta si no viene) | `util.cliente` | `cliente_id` |
| `servicios` | `util.servicio` → MOTO / CARRO / ALISTADOR | `servicio_id` |
| carpeta del archivo + tienda | `util.programa` → ESTACIONES, FLASH, PEDIDOS_DEMANDA, EJE_OCCIDENTE... | `programa_id` |
| `cant_horas` | `util.horas` (7:30:00 → 7,5) | `horas` |
| `cant_pedidos` | `util.num` | `cant_pedidos` |
| `valor_horas`, `valor_pedidos`, `especiales` | `util.num` | `valor_horas`, `valor_pedidos`, `valor_especiales` |
| `definicion` / `garantizado_produccion` | texto | `definicion` |
| `valor_a_pagar` | `util.num` | `valor_pagado` |
| `q1_q2` | Se usa solo si la fecha no está en el calendario. Si no, sale de `dim_fecha.quincena_corte`. | `periodo_pago` |
| archivo, hoja, fila | linaje | `lote_id`, `hoja_origen`, `fila_origen`, `id_origen` = lote:hoja:fila |

**Formato 2024 de domiciliarios.** Es una tabla dinámica con dos tipos de fila:

- **Filas por día:** traen lo garantizado (`garantizado_motorizado_olimpica` + `garantizado_carro_olimpica`) y lo producido (`suma_de_total_pedidos_olimpica`).
- **Una fila de subtotal por persona (sin fecha):** dice si se le pagó GARANTIZADO, PRODUCCION, CARRO o ESPECIAL.

El valor del día se toma según esa definición. En CARRO y ESPECIAL el subtotal es un valor acordado: la diferencia se reparte entre los días de la persona y queda marcada en `valor_especiales`. Los subtotales no se cargan (van a cuarentena como `SUBTOTAL`), pero sirven para conciliar.

### 3.2 Allocator → `dw.fact_turno`

| Columna en el Excel | Transformación | Columna destino |
|---|---|---|
| `id_disponibilidad` | número | `id_disponibilidad` (llave natural) |
| `cedula_asocoiado`, `nombre_asociados` | seudonimización | `asociado_id` |
| `comercio`, `p_venta` / `codigo_tienda`, `servicios` | igual que liquidación | `cliente_id`, `pdv_id`, `servicio_id`, `programa_id` |
| `ciudad`, `regional`, `cod_centro_costos` | texto | atributos de `dim_pdv` |
| `tipo_disponibilidad`, `estado` | texto | `tipo_disponibilidad`, `estado` |
| `fecha_de_inicio` + `hora_de_inicio` | `util.momento` | `ts_inicio_programado` y `fecha_id` |
| `fecha_de_finalizacion` + `hora_de_finalizacion` | `util.momento` | `ts_fin_programado` |
| `*_real` | `util.momento` | `ts_inicio_real`, `ts_fin_real` |
| `total_horas_programadas` (o fin − inicio, cruzando medianoche) | `util.horas` | `horas_programadas` |
| `total_horas_ejecutadas` / `ejecutadas` / `cantidad_horas_reales` | `util.horas` | `horas_ejecutadas` |
| `horas_diurnas`, `horas_nocturnas`, `tiempo_de_mas` | `util.horas` | `horas_diurnas`, `horas_nocturnas`, `horas_de_mas` |
| `valor_final_total_horas` | `util.num` | `valor_total_horas`; `valor_hora_aplicado` = valor ÷ horas ejecutadas |
| `proveedor_exter`, `dependiente` | sí / no | `dim_asociado.vinculo` |

### 3.3 Pedidos → `dw.fact_pedido`

**Exportación de Wuala** (`raw.pedidos_wuala`). Se toma de los Facturadores 2.0, los pedidos por demanda y los validadores.

| Columna en el Excel | Columna destino |
|---|---|
| `codigo_pedido` (sin `.0`, en mayúsculas) | `codigo_pedido` (llave natural) |
| `codigo_pdv` / `nombre_tienda`, `nombre_ciudad`, `comercio` | `pdv_id`, `cliente_id` |
| `identificacion_motorizado` / `identificacion_alistador` | `asociado_id` / `asociado_alistador_id` |
| `fecha/hora_creacion_olimpica` | `ts_creacion_cliente` |
| `fecha/hora_creacion_wuala` | `ts_creacion_wuala` |
| `fecha/hora_inicio_picking`, `fin_picking` | `ts_inicio_picking`, `ts_fin_picking` |
| `fecha/hora_inicio_tracking` | `ts_inicio_tracking` |
| `fin_tracking` + `fin_tracking_2` (una es la fecha y otra la hora), o `fecha/hora_fin_pedido` | `ts_fin_tracking` |
| `fecha_programada_de_entrega` + `franaja_programada_de_entrega` + `tiempo_promesa_de_entrega` | `ts_promesa` (**supuesto por confirmar**) |
| `tiempo_total_real_de_pedido` / `tiempo_total_pedido` × 60 | `minutos_totales` |
| `canal`, `tipo_de_orden`, `metodo_de_pago` | `canal`, `tipo_orden`, `metodo_pago` |
| `total_km` / `kilometros_recorridos`, `cantidad_de_items`, `peso_del_pedido` | `km_recorridos`, `cant_items`, `peso_kg` |
| `pedido_cancelado`, `pedido_tranferido`, `alta_demanda` | `es_cancelado`, `es_transferido`, `es_alta_demanda` |
| `valor_factura`, `garantia`, `valor_pedido`, `valor_alta_demanda`, `valor_a_cobrar` | columnas homónimas (Confidencial) |
| `fecha_pedido` / `fecha_fin_pedido` / `fecha_creacion_wuala` | `fecha_id` |
| (trae `pedido_demanda` o `valor_a_cobrar`) | `fuente` = DEMANDA; si no, APP_WUALA |

**Informe Explat / App.Wuala** (`raw.pedidos_explat`):

- `codigo` → `codigo_pedido`.
- `punto_de_despacho` → `pdv_id`.
- `identificacion`, `nombre` y `apellidos` → `asociado_id`.
- `vehiculo` / `cargo` → `servicio_id`.
- `fecha_de_inicio` → `ts_creacion_wuala` y `ts_inicio_tracking`.
- `fecha_de_fin` → `ts_fin_tracking`.
- `pago` → `metodo_pago`.
- `cancelado` → `es_cancelado`.
- Las filas con tipo de orden `DISPONIBILIDAD` son turnos, no pedidos, y se descartan.

**JSON por contrato** (`raw.json_pedidos_wuala`): son los campos del contrato con fechas ISO 8601. `codigo_pdv` e `id_domiciliario` se traducen con `dw.map_codigo_fuente`. `fuente` = API.

### 3.4 Dimensiones

| Destino | Sale de | Regla |
|---|---|---|
| `dim_pdv` | `stg.pdv`, que junta la hoja `Parametros` (nombre y zona) con todas las tiendas vistas en pagos, turnos y pedidos | Para cada atributo se toma el valor no vacío más reciente; el nombre de `Parametros` tiene más peso. Si un atributo cambia, se crea una versión nueva (SCD tipo 2). |
| `dim_asociado` | cédulas vistas en liquidación, turnos y pedidos | Llave `cedula_hash`. Nombre más reciente, cargo (DOMICILIARIO o ALISTADOR), vínculo, ciudad más frecuente, primer y último día con actividad. |
| `dim_cliente` | `util.cliente` en todas las fuentes | Se agregan los clientes que aparezcan. |
| `dim_fecha` | generada por código (`ihungo_etl/calendario.py`) | 2023-2027, con festivos y quincena de corte. |
| `dim_programa`, `dim_servicio` | semillas (`sql/06_semillas.sql`) | Catálogos fijos. |
| `dim_tarifa` | pendiente (segunda ola: hoja TARIFARIO) | Hoy solo existe el miembro -1. |

## 4. Cómo sale

| Para qué | Dónde | Quién puede |
|---|---|---|
| Tableros y análisis | `mart.vw_pedidos`, `mart.vw_turnos`, `mart.vw_liquidacion` | `analista`, `datos_personales` |
| Regresiones (tienda × día) | `mart.vw_base_regresion` | `analista`, `datos_personales` |
| KPI por tienda y quincena | `mart.vw_kpi_pdv_quincena` | `analista`, `datos_personales` |
| Margen cobrado − pagado | `mart.vw_margen` (mientras no haya `fact_facturacion`, usa `valor_a_cobrar` de los pedidos) | `analista`, `datos_personales` |
| Consultas propias | tablas `dw.*` | según la clasificación de cada columna |
| Qué significa cada columna | `gobierno.vw_diccionario` | todos |
| Estado de calidad, linaje e incidentes | `gobierno.vw_calidad_actual`, `vw_puntaje_calidad`, `vw_salud_fuentes`, `vw_cobertura`, `vw_linaje_tabla`, `vw_incidentes_abiertos`, `vw_resumen_corrida` | todos |
| ¿Cuadra cada archivo de pago? | `control.conciliacion` | ETL y `gobierno_admin` |

Las vistas `mart` nunca incluyen cédula ni nombre: identifican a la persona solo por `asociado_id`.

```mermaid
flowchart LR
  DW[("dw")] --> V1["mart.vw_base_regresion"]
  DW --> V2["mart.vw_kpi_pdv_quincena"]
  DW --> V3["mart.vw_margen"]
  DW --> V4["mart.vw_pedidos / vw_turnos / vw_liquidacion"]
  V1 --> PBI["Power BI / Excel"]
  V2 --> PBI
  V3 --> PBI
  V1 --> PYR["Python / R<br/>regresiones"]
  V4 --> SQL["DBeaver / SQL"]
```

### Rastrear una cifra hasta el Excel

Todo hecho sabe de qué archivo, hoja y fila salió:

```sql
SELECT f.codigo_pedido, l.ubicacion AS archivo, f.hoja_origen AS hoja, f.fila_origen AS fila, l.version_regla
FROM dw.fact_pedido f JOIN dw.meta_lote l USING (lote_id)
WHERE f.codigo_pedido = 'WUALA123456';
```

Y el dato crudo, tal como estaba en el Excel:

```sql
SELECT datos FROM raw.pedidos_wuala WHERE lote_id = 40 AND hoja = 'Sheet1' AND fila = 1234;
```
