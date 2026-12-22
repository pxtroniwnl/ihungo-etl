<!-- Archivo GENERADO por docs/generar_docs.py. No editar a mano: cambia modelo/ o gobierno/ y vuelve a generar. -->

# 5. Diccionario de datos

15 tablas y 217 columnas del esquema `dw`. La misma información está dentro de la base: `SELECT * FROM gobierno.vw_diccionario;`

**Llave:** PK = llave primaria · FK → tabla = llave foránea · NK = llave natural (única) · **Clasificación:** Interna (todos los roles), Confidencial (dinero: analista en adelante), Personal (cédula y nombre: solo `datos_personales`).

## Índice

- [`dw.dim_cliente`](#dwdim_cliente) — La lista de empresas a las que se les presta el servicio, cada una escrita una sola vez.
- [`dw.dim_programa`](#dwdim_programa) — El tipo de negocio. Cada programa cobra y paga con reglas distintas.
- [`dw.dim_fecha`](#dwdim_fecha) — Un calendario: una fila por día que dice en qué semana, quincena y tipo de día cae.
- [`dw.dim_pdv`](#dwdim_pdv) — La lista oficial de tiendas. Cada tienda queda escrita una sola vez, aunque en los Excel aparezca de 4 formas.
- [`dw.fact_pedido`](#dwfact_pedido) — Cada pedido entregado (o intentado): cuándo, dónde, quién lo llevó, cuánto tardó y cuánto se cobró.
- [`dw.fact_turno`](#dwfact_turno) — Cada turno de trabajo: a qué hora debía empezar y terminar la persona, a qué hora lo hizo de verdad, y cuánto vale ese tiempo.
- [`dw.fact_liquidacion`](#dwfact_liquidacion) — Lo que se le pagó a cada persona, por día y por tienda.
- [`dw.fact_facturacion`](#dwfact_facturacion) — Lo que se le cobró a cada cliente, por tienda, periodo y concepto (pedidos, horas, mensualidad…).
- [`dw.dim_servicio`](#dwdim_servicio) — Qué hace la persona: entrega en moto, entrega en carro o alista pedidos en tienda.
- [`dw.dim_asociado`](#dwdim_asociado) — Las personas que trabajan. Es la única tabla con datos personales, y por eso tiene candado.
- [`dw.dim_tarifa`](#dwdim_tarifa) — La lista de precios, con fechas. Dice cuánto valía un pedido o una hora en un día dado.
- [`dw.meta_lote`](#dwmeta_lote) — El registro de cada entrega de datos (un Excel, un JSON o una llamada a una API): de dónde vino, con qué contrato y si se cargó bien.
- [`dw.map_codigo_fuente`](#dwmap_codigo_fuente) — El traductor de códigos: cada sistema llama distinto a la misma tienda, cliente o persona, y esta tabla dice que todos son el mismo.
- [`dw.dim_proveedor`](#dwdim_proveedor) — Las empresas que prestan el servicio de entrega en las tiendas (Wuala y otros operadores).
- [`dw.pdv_proveedor`](#dwpdv_proveedor) — Qué proveedores atienden cada tienda y desde cuándo. Una tienda puede tener varios a la vez.

## dw.dim_cliente

> La lista de empresas a las que se les presta el servicio, cada una escrita una sola vez.

- **Tipo:** Dimensión · **Grano:** 1 fila = 1 comercio
- **De dónde sale:** TARIFARIO (COD MARCA, COD COMERCIO) y columna Comercio
- **Dominio:** Facturación · **Dueño:** Comercial

| # | Columna | Tipo | Llave | Clasif. | Descripción | Regla / ejemplo |
|---|---|---|---|---|---|---|
| 1 | `cliente_id` | INTEGER | PK | Interna | Número interno que identifica al cliente dentro de la base. Lo genera la base y no cambia aunque el cliente cambie de nombre. | Autonumérica |
| 2 | `cod_marca` | VARCHAR(10) |  | Interna | Código de la marca tal como aparece en el TARIFARIO (por ejemplo 501 para Olímpica). Permite agrupar varios comercios de una misma marca. | 501 |
| 3 | `marca` | VARCHAR(60) |  | Interna | Nombre comercial de la marca (OLIMPICA, SALVATOR'S, HOT, ÉTICOS, CRUZ VERDE). Es el nombre que se usa en reportes. | OLIMPICA |
| 4 | `cod_comercio` | VARCHAR(10) | NK | Interna | Código del comercio en el TARIFARIO. Es único y se usa para reconocer al cliente aunque en los Excel aparezca escrito de formas distintas. | Único |
| 5 | `comercio` | VARCHAR(80) |  | Interna | Razón o nombre del comercio normalizado (por ejemplo CUCINARE S.A.S para Salvator's). Une los distintos nombres con que aparece en los Excel. | CUCINARE S.A.S |
| 6 | `activo` | BOOLEAN |  | Interna | Verdadero si el cliente tiene operación vigente. Permite filtrar clientes históricos que ya no operan. | true/false |

## dw.dim_programa

> El tipo de negocio. Cada programa cobra y paga con reglas distintas.

- **Tipo:** Dimensión · **Grano:** 1 fila = 1 línea de negocio
- **De dónde sale:** Catálogo definido en el ETL a partir de carpetas y TARIFARIO
- **Dominio:** Comercial · **Dueño:** Comercial

| # | Columna | Tipo | Llave | Clasif. | Descripción | Regla / ejemplo |
|---|---|---|---|---|---|---|
| 1 | `programa_id` | SMALLINT | PK | Interna | Número interno de la línea de negocio. |  |
| 2 | `programa` | VARCHAR(30) | NK | Interna | Nombre de la línea de negocio: FLASH (entregas rápidas en un PDV virtual), PEDIDOS_X_DEMANDA (cobro por pedido), ESTACIONES (personal fijo con mensualidad), RESTAURANTES, VEHICULOS_APOYO y ESPECIALES. | FLASH \| PEDIDOS_X_DEMANDA \| ESTACIONES \| RESTAURANTES \| VEHICULOS_APOYO \| ESPECIALES |
| 3 | `modelo_cobro` | VARCHAR(20) |  | Interna | Cómo se le cobra al cliente en este programa: por pedido, por hora, mensualidad fija o mixto. Determina qué conceptos aparecen en fact_facturacion. | POR_PEDIDO \| POR_HORA \| MENSUALIDAD \| MIXTO |
| 4 | `esquema_pago` | VARCHAR(20) |  | Interna | Cada cuánto se le paga a la persona: SEMANAL o QUINCENAL. Corresponde a las carpetas PAGO semanal y PAGO quincenal. | SEMANAL \| QUINCENAL |

## dw.dim_fecha

> Un calendario: una fila por día que dice en qué semana, quincena y tipo de día cae.

- **Tipo:** Dimensión · **Grano:** 1 fila = 1 día
- **De dónde sale:** Generada por código + hoja 'Parametros' de los facturadores (festivos y cortes)
- **Dominio:** Metadatos · **Dueño:** Facturación

| # | Columna | Tipo | Llave | Clasif. | Descripción | Regla / ejemplo |
|---|---|---|---|---|---|---|
| 1 | `fecha_id` | INTEGER | PK | Interna | Llave del día como número AAAAMMDD (20261210 = 10 de diciembre de 2026). Se usa un número y no una fecha porque es más rápido de unir y fácil de leer. Todos los hechos la usan. | 20261210 |
| 2 | `fecha` | DATE | NK | Interna | Fecha calendario real del día. Es la columna que se usa para filtrar rangos de fechas en consultas y reportes. | 2026-12-10 |
| 3 | `anio` | SMALLINT |  | Interna | Año calendario de la fecha. Permite comparar 2024, 2025 y 2026. | 2024 a 2026 |
| 4 | `mes` | SMALLINT |  | Interna | Mes calendario (1 a 12). Ojo: no coincide con el mes de facturación de Olímpica, que corta el día 25. Para facturación se usa quincena_corte. | 1 a 12 |
| 5 | `dia_semana` | VARCHAR(10) |  | Interna | Nombre del día (LUNES a DOMINGO). Sirve para encontrar patrones de demanda por día y explicar diferencias de productividad. | LUNES … DOMINGO |
| 6 | `semana_operativa` | SMALLINT |  | Interna | Número de semana con que la operación nombra sus pagos semanales ('24 SEMANA'). Sale de la hoja 'Parametros' de los facturadores. Une la fecha con los archivos de pago semanal. | 1 a 53 |
| 7 | `quincena_corte` | VARCHAR(20) |  | Interna | Quincena de corte comercial. En Olímpica la Q1 va del 26 del mes anterior al 10, y la Q2 del 11 al 25 ('ENERO Q1' empieza el 26 de diciembre). Es la llave correcta para cruzar facturación y liquidación quincenal. | 'ENERO Q1' empieza el 26-dic |
| 8 | `quincena_inicio` | DATE |  | Interna | Primer día de la quincena de corte a la que pertenece la fecha. Facilita armar rangos de periodo sin recalcular. | 2026-11-26 |
| 9 | `quincena_fin` | DATE |  | Interna | Último día de la quincena de corte. Junto con quincena_inicio define el periodo completo. | 2026-12-10 |
| 10 | `tipo_dia` | VARCHAR(10) |  | Interna | Clasificación del día para tarifas: ORDINARIO, DOMINICAL o FESTIVO. Domingos y festivos tienen tarifa más alta, así que esta variable explica buena parte del costo en las regresiones. | ORDINARIO \| DOMINICAL \| FESTIVO |
| 11 | `es_festivo` | BOOLEAN |  | Interna | Verdadero si el día es festivo nacional en Colombia, según el calendario de la hoja 'Parametros'. Permite medir el peso de los recargos de festivo. | Según calendario oficial de Colombia |

## dw.dim_pdv

> La lista oficial de tiendas. Cada tienda queda escrita una sola vez, aunque en los Excel aparezca de 4 formas.

- **Tipo:** Dimensión · **Grano:** 1 fila = 1 punto de venta (versión vigente)
- **De dónde sale:** Hoja 'Parametros', TARIFARIO y columnas p_venta / Punto de despacho
- **Dominio:** Operación · **Dueño:** Operaciones

| # | Columna | Tipo | Llave | Clasif. | Descripción | Regla / ejemplo |
|---|---|---|---|---|---|---|
| 1 | `pdv_id` | INTEGER | PK | Interna | Número interno de la tienda en la base. El valor -1 representa 'PDV desconocido', para no perder filas cuyo PDV no se reconoce mientras se corrige el catálogo. | Autonumérica; -1 = desconocido |
| 2 | `codigo_pdv` | VARCHAR(10) | NK | Interna | Código numérico de la tienda (130 para 'STO 130 GUADALUPE'). Es la llave para unificar las distintas formas en que se escribe el mismo PDV en los Excel. | '130' para STO 130 |
| 3 | `tienda` | VARCHAR(80) |  | Interna | Nombre oficial normalizado de la tienda, en mayúsculas y sin espacios dobles. Es el nombre que se muestra en reportes. | STO 130 GUADALUPE |
| 4 | `formato` | VARCHAR(10) |  | Interna | Tipo de tienda según el prefijo del nombre: SAO, STO, SDO, ECONOMIA, o VIRTUAL para puntos lógicos como Flash. Sirve para comparar formatos. | SAO \| STO \| SDO \| ECONOMIA \| VIRTUAL |
| 5 | `zona` | VARCHAR(30) |  | Interna | Zona operativa asignada a la tienda (por ejemplo ETCCTGZN01 en Éticos o MANGA en Cruz Verde). Algunos clientes cobran por zona. | ETCCTGZN01, MANGA |
| 6 | `ciudad` | VARCHAR(40) |  | Interna | Ciudad donde está la tienda. Permite análisis geográficos y comparar costos entre ciudades. | CALI |
| 7 | `regional` | VARCHAR(30) |  | Interna | Regional a la que pertenece la tienda (COSTA, OCCIDENTE, EJE CAFETERO…). Así se organizan los esquemas de pago semanal Eje y Occidente. | COSTA \| OCCIDENTE \| EJE CAFETERO |
| 8 | `cod_centro_costos` | VARCHAR(10) |  | Interna | Centro de costos contable asociado a la tienda (por ejemplo 50108 = OL CALI). Permite llevar costos e ingresos a contabilidad. | 50108 |
| 9 | `es_virtual` | BOOLEAN |  | Interna | Verdadero si el PDV no es una tienda física, sino un punto lógico como '013 - Flash' o 'Test Flash'. Evita sumarlos como tiendas reales. | true para '013 - Flash' |
| 10 | `vigente_desde` | DATE | NK | Interna | Fecha desde la que esta versión de la ficha de la tienda es válida. Si cambia la regional o el centro de costos, se crea una versión nueva y la historia no se pierde. |  |
| 11 | `vigente_hasta` | DATE |  | Interna | Fecha hasta la que esta versión es válida. 9999-12-31 indica que es la versión actual. |  |

## dw.fact_pedido

> Cada pedido entregado (o intentado): cuándo, dónde, quién lo llevó, cuánto tardó y cuánto se cobró.

- **Tipo:** Hecho · **Grano:** 1 fila = 1 pedido (codigo_pedido)
- **De dónde sale:** Sheet1 / Info / Detallado de Facturadores y Pedidos x Demanda; App.Wuala; Easy Track
- **Dominio:** Operación · **Dueño:** Operaciones

| # | Columna | Tipo | Llave | Clasif. | Descripción | Regla / ejemplo |
|---|---|---|---|---|---|---|
| 1 | `pedido_id` | BIGINT | PK | Interna | Número interno del pedido en la base. |  |
| 2 | `codigo_pedido` | VARCHAR(40) | NK | Interna | Código del pedido en Wuala (WUALA134550, o numérico como 6201536 en integraciones). Es único: si el mismo pedido aparece en varios Excel, se guarda una sola vez. | WUALA134550 \| 6201536 |
| 3 | `fecha_id` | INTEGER | FK → dim_fecha | Interna | Apunta al día en dim_fecha (formato AAAAMMDD). Con él se obtienen año, mes, semana operativa, quincena de corte y tipo de día sin calcular nada. Es la columna para agrupar por cualquier periodo. |  |
| 4 | `cliente_id` | INTEGER | FK → dim_cliente | Interna | Apunta al comercio en dim_cliente. Se asigna buscando el nombre o código de comercio del Excel en el catálogo de clientes. Permite filtrar y comparar resultados por cliente (Olímpica, Salvator's, Éticos…). |  |
| 5 | `pdv_id` | INTEGER | FK → dim_pdv | Interna | Apunta a la tienda en dim_pdv. Se asigna extrayendo el código numérico del nombre del PDV en el Excel ('STO 130 GUADALUPE' → 130) y buscándolo en el catálogo. Si no se reconoce queda en -1 (desconocido) y se reporta. Es la base de todos los KPIs por tienda. |  |
| 6 | `programa_id` | SMALLINT | FK → dim_programa | Interna | Apunta a la línea de negocio en dim_programa (Flash, Pedidos x demanda, Estaciones, Restaurantes…). Se deduce de la carpeta y el tipo de archivo de origen. Sirve para no mezclar negocios que cobran y pagan con reglas distintas. |  |
| 7 | `servicio_id` | SMALLINT | FK → dim_servicio | Interna | Apunta a dim_servicio (MOTO, CARRO o ALISTADOR). Sale de las columnas 'servicios', 'Cargo' o 'Vehiculo'. Permite separar costos y productividad de domiciliarios y alistadores. | MOTO \| CARRO |
| 8 | `asociado_id` | INTEGER | FK → dim_asociado | Interna | Apunta a la persona en dim_asociado. Se asigna a partir de la cédula del Excel, que se seudonimiza y no se guarda en el hecho. Permite analizar por persona (productividad, rotación) sin exponer datos personales. | Rol: motorizado |
| 9 | `asociado_alistador_id` | INTEGER | FK → dim_asociado | Interna | Apunta en dim_asociado al alistador que preparó el pedido en tienda. Puede estar vacío si el pedido no tuvo alistador. Permite medir la productividad de alistamiento. | Rol: alistador; puede ser nulo |
| 10 | `tarifa_id` | INTEGER | FK → dim_tarifa | Interna | Apunta a la versión de tarifa que estaba vigente ese día para esa combinación de comercio, programa, servicio, tipo de día y jornada. Permite recalcular el valor esperado y compararlo con lo que dice el Excel (auditoría de cobros y pagos). |  |
| 11 | `fuente` | VARCHAR(20) |  | Interna | Sistema de donde salió el pedido: APP_WUALA (informes Explat), EASY_TRACK (pedidos generales y flash) o DEMANDA (archivos Pedidos x Demanda y facturadores). | APP_WUALA \| EASY_TRACK \| DEMANDA |
| 12 | `ts_creacion_cliente` | TIMESTAMP |  | Interna | Momento en que el cliente (por ejemplo Olímpica) creó el pedido en su sistema ('Hora/Fecha Creacion Olimpica'). Es el inicio real de la espera del cliente final. |  |
| 13 | `ts_creacion_wuala` | TIMESTAMP |  | Interna | Momento en que el pedido entró a Wuala. La diferencia con la creación del cliente mide la demora de integración. |  |
| 14 | `ts_inicio_picking` | TIMESTAMP |  | Interna | Momento en que el alistador empezó a preparar el pedido en tienda. |  |
| 15 | `ts_fin_picking` | TIMESTAMP |  | Interna | Momento en que terminó la preparación. fin − inicio = tiempo de alistamiento. | >= inicio |
| 16 | `ts_inicio_tracking` | TIMESTAMP |  | Interna | Momento en que el domiciliario salió a ruta con el pedido. |  |
| 17 | `ts_fin_tracking` | TIMESTAMP |  | Interna | Momento de la entrega al cliente final. fin − inicio = tiempo en ruta. | >= inicio |
| 18 | `ts_promesa` | TIMESTAMP |  | Interna | Hora de entrega prometida al cliente final ('Fecha programada de entrega'). Comparándola con la entrega real se mide el cumplimiento de promesa. |  |
| 19 | `minutos_totales` | NUMERIC(8,2) |  | Interna | Minutos desde la creación hasta la entrega ('tiempo total real de pedido'), convertidos a decimal. Es el principal indicador de servicio. | 0 a 1440 |
| 20 | `franja_programada` | VARCHAR(15) |  | Interna | Franja horaria en que debía entregarse (por ejemplo 11:00 - 11:59). Sirve para encontrar horas pico. | 11:00 - 11:59 |
| 21 | `canal` | VARCHAR(30) |  | Interna | Canal por el que el cliente final hizo la compra (app, web, call center…), según el sistema del cliente. |  |
| 22 | `tipo_orden` | VARCHAR(40) |  | Interna | Tipo de orden en Wuala (Integracion Babel, Wuala Web Domicilio, Wuala Web Mensajeria, Pedido WualaTracking). Indica cómo se originó el pedido. | Integracion Babel \| Wuala Web Mensajeria |
| 23 | `metodo_pago` | VARCHAR(20) |  | Interna | Cómo pagó el cliente final (EFECTIVO, DATAFONO…). El efectivo implica recaudo y puede alargar la entrega. | EFECTIVO \| DATAFONO … |
| 24 | `km_recorridos` | NUMERIC(8,2) |  | Interna | Kilómetros del recorrido de entrega ('Kilómetros recorridos' o 'TOTAL KM'). Explica costo y tiempo. | >= 0 |
| 25 | `km_adicionales` | NUMERIC(8,2) |  | Interna | Kilómetros por encima del km base de la tarifa. Se cobran y pagan aparte. | >= 0 |
| 26 | `cant_items` | INTEGER |  | Interna | Número de ítems o productos del pedido. Pedidos más grandes toman más tiempo de alistamiento. | >= 0 |
| 27 | `peso_kg` | NUMERIC(8,2) |  | Interna | Peso del pedido. Pedidos pesados pueden requerir carro y tener recargo. | >= 0 |
| 28 | `es_cancelado` | BOOLEAN |  | Interna | Verdadero si el pedido se canceló ('pedido CANCELADO' = SI). Los cancelados normalmente no se cobran, pero sí consumen tiempo. |  |
| 29 | `es_transferido` | BOOLEAN |  | Interna | Verdadero si el pedido pasó de un domiciliario a otro ('pedido Tranferido'). Puede indicar problemas de asignación. |  |
| 30 | `es_alta_demanda` | BOOLEAN |  | Interna | Verdadero si el pedido cayó en franja de alta demanda y lleva recargo. Algunos clientes pagan extra por estos pedidos. |  |
| 31 | `valor_factura_cliente` | NUMERIC(14,2) |  | Confidencial | Valor de la compra del cliente final ('Valor Factura'), según el sistema del cliente. Está por confirmar. Si se confirma, sirve para medir el ticket promedio por PDV. | >= 0 |
| 32 | `valor_garantia` | NUMERIC(12,2) |  | Confidencial | Valor de garantía asociado al pedido ('Garantia') en el modelo de pedidos por demanda. | >= 0 |
| 33 | `valor_pedido` | NUMERIC(12,2) |  | Confidencial | Valor base que se cobra por el pedido según la tarifa ('Valor Pedido' o 'Valor base'). | >= 0 |
| 34 | `valor_alta_demanda` | NUMERIC(12,2) |  | Confidencial | Recargo cobrado por alta demanda ('Valor Alta Demanda'). Vale 0 si no aplica. | >= 0 |
| 35 | `valor_a_cobrar` | NUMERIC(12,2) |  | Confidencial | Total que se le cobra al cliente por el pedido ('Valor a Cobrar'). Debe ser igual a valor base + recargo de alta demanda; si no cuadra, la fila va a revisión. | = base + alta demanda |
| 36 | `lote_id` | INTEGER | FK → meta_lote | Interna | Apunta al lote de origen en meta_lote: el Excel, el JSON o la llamada a API de donde salió la fila. Junto con la hoja o ruta y la fila de origen, permite rastrear cualquier cifra hasta el dato exacto que la produjo. Es obligatorio en todos los hechos y permite reemplazar la carga de un lote completo si llega corregido. | Linaje obligatorio |
| 37 | `sistema_origen` | VARCHAR(30) |  | Interna | Sistema que generó el dato: DRIVE_EXCEL para los Excel históricos, APP_WUALA, ALLOCATOR o la API de un cliente para las fuentes nuevas. Permite comparar fuentes, saber cuál manda cuando dos traen el mismo registro y filtrar si una fuente tuvo un problema. | DRIVE_EXCEL \| APP_WUALA \| ALLOCATOR |
| 38 | `id_origen` | VARCHAR(80) |  | Interna | Identificador del registro en su sistema de origen (por ejemplo el id del objeto JSON o el número de fila del Excel convertido a texto). Con sistema_origen forma una llave única por fuente, para que dos sistemas no se pisen y para poder actualizar un registro cuando el sistema lo reenvía. | Ej. id del JSON |
| 39 | `hoja_origen` | VARCHAR(120) |  | Interna | En un Excel, el nombre exacto de la hoja de donde se leyó la fila (por ejemplo 'Info - QUINCENAL' o 'Sheet1'). En un JSON, la ruta dentro del documento (por ejemplo '$.pedidos'). Sirve para auditoría y para depurar errores de carga. | Ej. 'Info - QUINCENAL' o '$.pedidos' |
| 40 | `fila_origen` | INTEGER |  | Interna | Número de fila dentro de la hoja del Excel o posición del registro dentro del lote JSON. Con lote, hoja y fila se puede ubicar el dato exacto en el original. | > 0 |
| 41 | `cargado_en` | TIMESTAMP |  | Interna | Fecha y hora (Bogotá) en que el ETL insertó la fila por primera vez. Sirve para saber desde cuándo existe el dato en la base. | Hora de Bogotá |
| 42 | `actualizado_en` | TIMESTAMP |  | Interna | Fecha y hora (Bogotá) de la última vez que el ETL modificó la fila, por ejemplo cuando un pedido pasa de 'en curso' a 'entregado' en una carga posterior. Permite cargas incrementales («dame lo que cambió desde ayer») y saber qué tan fresco está cada registro. | >= cargado_en |

## dw.fact_turno

> Cada turno de trabajo: a qué hora debía empezar y terminar la persona, a qué hora lo hizo de verdad, y cuánto vale ese tiempo.

- **Tipo:** Hecho · **Grano:** 1 fila = 1 turno del Allocator (id_disponibilidad)
- **De dónde sale:** Hojas Allocator de Facturadores, Informes Explat y Allocator, Revisión de horas
- **Dominio:** Operación · **Dueño:** Operaciones

| # | Columna | Tipo | Llave | Clasif. | Descripción | Regla / ejemplo |
|---|---|---|---|---|---|---|
| 1 | `turno_id` | BIGINT | PK | Interna | Número interno del turno en la base. |  |
| 2 | `id_disponibilidad` | BIGINT | NK | Interna | Id del turno en el sistema Allocator (por ejemplo 648727). Es único: se usa para no cargar dos veces el mismo turno cuando aparece en varios Excel. | 648727 |
| 3 | `fecha_id` | INTEGER | FK → dim_fecha | Interna | Apunta al día en dim_fecha (formato AAAAMMDD). Con él se obtienen año, mes, semana operativa, quincena de corte y tipo de día sin calcular nada. Es la columna para agrupar por cualquier periodo. |  |
| 4 | `cliente_id` | INTEGER | FK → dim_cliente | Interna | Apunta al comercio en dim_cliente. Se asigna buscando el nombre o código de comercio del Excel en el catálogo de clientes. Permite filtrar y comparar resultados por cliente (Olímpica, Salvator's, Éticos…). |  |
| 5 | `pdv_id` | INTEGER | FK → dim_pdv | Interna | Apunta a la tienda en dim_pdv. Se asigna extrayendo el código numérico del nombre del PDV en el Excel ('STO 130 GUADALUPE' → 130) y buscándolo en el catálogo. Si no se reconoce queda en -1 (desconocido) y se reporta. Es la base de todos los KPIs por tienda. |  |
| 6 | `programa_id` | SMALLINT | FK → dim_programa | Interna | Apunta a la línea de negocio en dim_programa (Flash, Pedidos x demanda, Estaciones, Restaurantes…). Se deduce de la carpeta y el tipo de archivo de origen. Sirve para no mezclar negocios que cobran y pagan con reglas distintas. |  |
| 7 | `servicio_id` | SMALLINT | FK → dim_servicio | Interna | Apunta a dim_servicio (MOTO, CARRO o ALISTADOR). Sale de las columnas 'servicios', 'Cargo' o 'Vehiculo'. Permite separar costos y productividad de domiciliarios y alistadores. |  |
| 8 | `asociado_id` | INTEGER | FK → dim_asociado | Interna | Apunta a la persona en dim_asociado. Se asigna a partir de la cédula del Excel, que se seudonimiza y no se guarda en el hecho. Permite analizar por persona (productividad, rotación) sin exponer datos personales. |  |
| 9 | `tarifa_id` | INTEGER | FK → dim_tarifa | Interna | Apunta a la versión de tarifa que estaba vigente ese día para esa combinación de comercio, programa, servicio, tipo de día y jornada. Permite recalcular el valor esperado y compararlo con lo que dice el Excel (auditoría de cobros y pagos). |  |
| 10 | `tipo_disponibilidad` | VARCHAR(15) |  | Interna | PROGRAMADA (turno planificado) o APOYO (turno extra para cubrir demanda o ausencias). Permite medir cuánto se depende de turnos de apoyo. | PROGRAMADA \| APOYO |
| 11 | `estado` | VARCHAR(30) |  | Interna | Estado final del turno en Allocator: TERMINADO_SIN_NOVEDAD, EN_EJECUCION, EN_ESPERA_ACEPTACION, ACEPTADA, etc. Solo los terminados cuentan como horas ejecutadas. | TERMINADO_SIN_NOVEDAD \| EN_ESPERA_ACEPTACION … |
| 12 | `ts_inicio_programado` | TIMESTAMP |  | Interna | Hora a la que debía empezar el turno según la programación. |  |
| 13 | `ts_fin_programado` | TIMESTAMP |  | Interna | Hora a la que debía terminar el turno. | > inicio |
| 14 | `ts_inicio_real` | TIMESTAMP |  | Interna | Hora a la que la persona realmente empezó (marcó inicio). Si es posterior a la programada, hubo retraso. |  |
| 15 | `ts_fin_real` | TIMESTAMP |  | Interna | Hora a la que realmente terminó. |  |
| 16 | `horas_programadas` | NUMERIC(6,2) |  | Interna | Duración planeada del turno en horas decimales (fin programado − inicio programado). Es lo que se esperaba cubrir. | 0 a 24 |
| 17 | `horas_ejecutadas` | NUMERIC(6,2) |  | Interna | Horas realmente trabajadas que se reconocen ('Total Horas Ejecutadas'), en decimales. Es la base para cobrar y pagar por hora. | 0 a 24 |
| 18 | `horas_diurnas` | NUMERIC(6,2) |  | Interna | Parte de las horas ejecutadas en jornada diurna. | diurnas + nocturnas = ejecutadas |
| 19 | `horas_nocturnas` | NUMERIC(6,2) |  | Interna | Parte de las horas ejecutadas en jornada nocturna, que tiene recargo. Diurnas + nocturnas = ejecutadas. |  |
| 20 | `horas_de_mas` | NUMERIC(6,2) |  | Interna | Tiempo trabajado por encima de lo programado ('Tiempo de Más'). Puede generar sobrecosto si no se cobra. | >= 0 |
| 21 | `valor_hora_aplicado` | NUMERIC(12,2) |  | Confidencial | Valor por hora usado para este turno, tomado de la tarifa vigente según tipo de día y jornada. | Desde dim_tarifa |
| 22 | `valor_total_horas` | NUMERIC(14,2) |  | Confidencial | Valor en pesos de las horas del turno ('Valor Final Total Horas'). Es la base del cobro por hora al cliente. | >= 0 |
| 23 | `lote_id` | INTEGER | FK → meta_lote | Interna | Apunta al lote de origen en meta_lote: el Excel, el JSON o la llamada a API de donde salió la fila. Junto con la hoja o ruta y la fila de origen, permite rastrear cualquier cifra hasta el dato exacto que la produjo. Es obligatorio en todos los hechos y permite reemplazar la carga de un lote completo si llega corregido. | Linaje obligatorio |
| 24 | `sistema_origen` | VARCHAR(30) |  | Interna | Sistema que generó el dato: DRIVE_EXCEL para los Excel históricos, APP_WUALA, ALLOCATOR o la API de un cliente para las fuentes nuevas. Permite comparar fuentes, saber cuál manda cuando dos traen el mismo registro y filtrar si una fuente tuvo un problema. | DRIVE_EXCEL \| APP_WUALA \| ALLOCATOR |
| 25 | `id_origen` | VARCHAR(80) |  | Interna | Identificador del registro en su sistema de origen (por ejemplo el id del objeto JSON o el número de fila del Excel convertido a texto). Con sistema_origen forma una llave única por fuente, para que dos sistemas no se pisen y para poder actualizar un registro cuando el sistema lo reenvía. | Ej. id del JSON |
| 26 | `hoja_origen` | VARCHAR(120) |  | Interna | En un Excel, el nombre exacto de la hoja de donde se leyó la fila (por ejemplo 'Info - QUINCENAL' o 'Sheet1'). En un JSON, la ruta dentro del documento (por ejemplo '$.pedidos'). Sirve para auditoría y para depurar errores de carga. | Ej. 'Info - QUINCENAL' o '$.pedidos' |
| 27 | `fila_origen` | INTEGER |  | Interna | Número de fila dentro de la hoja del Excel o posición del registro dentro del lote JSON. Con lote, hoja y fila se puede ubicar el dato exacto en el original. | > 0 |
| 28 | `cargado_en` | TIMESTAMP |  | Interna | Fecha y hora (Bogotá) en que el ETL insertó la fila por primera vez. Sirve para saber desde cuándo existe el dato en la base. | Hora de Bogotá |
| 29 | `actualizado_en` | TIMESTAMP |  | Interna | Fecha y hora (Bogotá) de la última vez que el ETL modificó la fila, por ejemplo cuando un pedido pasa de 'en curso' a 'entregado' en una carga posterior. Permite cargas incrementales («dame lo que cambió desde ayer») y saber qué tan fresco está cada registro. | >= cargado_en |

## dw.fact_liquidacion

> Lo que se le pagó a cada persona, por día y por tienda.

- **Tipo:** Hecho · **Grano:** 1 fila = 1 asociado × 1 día × 1 PDV × 1 programa
- **De dónde sale:** Carpetas PAGO* de Liquidaciones y hojas ALISTADORES/MOTOS/CARROS de los facturadores
- **Dominio:** Liquidación · **Dueño:** Nómina / Liquidaciones

| # | Columna | Tipo | Llave | Clasif. | Descripción | Regla / ejemplo |
|---|---|---|---|---|---|---|
| 1 | `liquidacion_id` | BIGINT | PK | Interna | Número interno de la línea de liquidación. |  |
| 2 | `fecha_id` | INTEGER | FK → dim_fecha | Interna | Apunta al día en dim_fecha (formato AAAAMMDD). Con él se obtienen año, mes, semana operativa, quincena de corte y tipo de día sin calcular nada. Es la columna para agrupar por cualquier periodo. |  |
| 3 | `cliente_id` | INTEGER | FK → dim_cliente | Interna | Apunta al comercio en dim_cliente. Se asigna buscando el nombre o código de comercio del Excel en el catálogo de clientes. Permite filtrar y comparar resultados por cliente (Olímpica, Salvator's, Éticos…). |  |
| 4 | `pdv_id` | INTEGER | FK → dim_pdv | Interna | Apunta a la tienda en dim_pdv. Se asigna extrayendo el código numérico del nombre del PDV en el Excel ('STO 130 GUADALUPE' → 130) y buscándolo en el catálogo. Si no se reconoce queda en -1 (desconocido) y se reporta. Es la base de todos los KPIs por tienda. |  |
| 5 | `programa_id` | SMALLINT | FK → dim_programa | Interna | Apunta a la línea de negocio en dim_programa (Flash, Pedidos x demanda, Estaciones, Restaurantes…). Se deduce de la carpeta y el tipo de archivo de origen. Sirve para no mezclar negocios que cobran y pagan con reglas distintas. |  |
| 6 | `servicio_id` | SMALLINT | FK → dim_servicio | Interna | Apunta a dim_servicio (MOTO, CARRO o ALISTADOR). Sale de las columnas 'servicios', 'Cargo' o 'Vehiculo'. Permite separar costos y productividad de domiciliarios y alistadores. |  |
| 7 | `asociado_id` | INTEGER | FK → dim_asociado | Interna | Apunta a la persona en dim_asociado. Se asigna a partir de la cédula del Excel, que se seudonimiza y no se guarda en el hecho. Permite analizar por persona (productividad, rotación) sin exponer datos personales. |  |
| 8 | `tarifa_id` | INTEGER | FK → dim_tarifa | Interna | Apunta a la versión de tarifa que estaba vigente ese día para esa combinación de comercio, programa, servicio, tipo de día y jornada. Permite recalcular el valor esperado y compararlo con lo que dice el Excel (auditoría de cobros y pagos). |  |
| 9 | `periodo_pago` | VARCHAR(20) |  | Interna | Semana o quincena en que se pagó (por ejemplo '2026-S24' o '2026-06-Q1'). Corresponde al archivo PAGO de donde salió. | '2026-S24' \| '2026-06-Q1' |
| 10 | `horas` | NUMERIC(6,2) |  | Interna | Horas liquidadas a la persona ese día en ese PDV ('Cant Horas'), en decimales. | 0 a 24 |
| 11 | `cant_pedidos` | INTEGER |  | Interna | Pedidos que la persona hizo ese día en ese PDV ('Cant Pedidos'). | >= 0 |
| 12 | `km_adicionales` | NUMERIC(8,2) |  | Interna | Kilómetros adicionales reconocidos ese día. | >= 0 |
| 13 | `valor_horas` | NUMERIC(14,2) |  | Confidencial | Lo que se pagaría solo por horas ('$ Valor Horas'): horas × valor hora. Es el piso del garantizado. | >= 0 |
| 14 | `valor_pedidos` | NUMERIC(14,2) |  | Confidencial | Lo que se pagaría solo por pedidos ('$ Valor Pedidos'): pedidos × valor pedido. Es la producción. | >= 0 |
| 15 | `valor_km_adicional` | NUMERIC(14,2) |  | Confidencial | Pago por los kilómetros adicionales. | >= 0 |
| 16 | `valor_especiales` | NUMERIC(14,2) |  | Confidencial | Pagos por pedidos especiales, carro, taxi u otros adicionales del día. | >= 0 |
| 17 | `valor_descuentos` | NUMERIC(14,2) |  | Confidencial | Descuentos aplicados, por ejemplo compras en droguería (carpetas DESCUENTO DROGUERIA). Se guarda en negativo. | <= 0 |
| 18 | `definicion` | VARCHAR(15) |  | Interna | Regla que se aplicó ese día: GARANTIZADO (se pagó el valor por horas porque la producción no lo superó) o PRODUCCION (se pagó por pedidos porque superó el garantizado). | GARANTIZADO \| PRODUCCION |
| 19 | `valor_pagado` | NUMERIC(14,2) |  | Confidencial | Valor final pagado a la persona por ese día y PDV ('valor a pagar'). Es el máximo entre garantizado y producción, más especiales, menos descuentos. Su suma debe cuadrar con el 'Total a pagar' del archivo. | Cuadra con 'Total a pagar' ±1 COP |
| 20 | `lote_id` | INTEGER | FK → meta_lote | Interna | Apunta al lote de origen en meta_lote: el Excel, el JSON o la llamada a API de donde salió la fila. Junto con la hoja o ruta y la fila de origen, permite rastrear cualquier cifra hasta el dato exacto que la produjo. Es obligatorio en todos los hechos y permite reemplazar la carga de un lote completo si llega corregido. | Linaje obligatorio |
| 21 | `sistema_origen` | VARCHAR(30) |  | Interna | Sistema que generó el dato: DRIVE_EXCEL para los Excel históricos, APP_WUALA, ALLOCATOR o la API de un cliente para las fuentes nuevas. Permite comparar fuentes, saber cuál manda cuando dos traen el mismo registro y filtrar si una fuente tuvo un problema. | DRIVE_EXCEL \| APP_WUALA \| ALLOCATOR |
| 22 | `id_origen` | VARCHAR(80) |  | Interna | Identificador del registro en su sistema de origen (por ejemplo el id del objeto JSON o el número de fila del Excel convertido a texto). Con sistema_origen forma una llave única por fuente, para que dos sistemas no se pisen y para poder actualizar un registro cuando el sistema lo reenvía. | Ej. id del JSON |
| 23 | `hoja_origen` | VARCHAR(120) |  | Interna | En un Excel, el nombre exacto de la hoja de donde se leyó la fila (por ejemplo 'Info - QUINCENAL' o 'Sheet1'). En un JSON, la ruta dentro del documento (por ejemplo '$.pedidos'). Sirve para auditoría y para depurar errores de carga. | Ej. 'Info - QUINCENAL' o '$.pedidos' |
| 24 | `fila_origen` | INTEGER |  | Interna | Número de fila dentro de la hoja del Excel o posición del registro dentro del lote JSON. Con lote, hoja y fila se puede ubicar el dato exacto en el original. | > 0 |
| 25 | `cargado_en` | TIMESTAMP |  | Interna | Fecha y hora (Bogotá) en que el ETL insertó la fila por primera vez. Sirve para saber desde cuándo existe el dato en la base. | Hora de Bogotá |
| 26 | `actualizado_en` | TIMESTAMP |  | Interna | Fecha y hora (Bogotá) de la última vez que el ETL modificó la fila, por ejemplo cuando un pedido pasa de 'en curso' a 'entregado' en una carga posterior. Permite cargas incrementales («dame lo que cambió desde ayer») y saber qué tan fresco está cada registro. | >= cargado_en |

## dw.fact_facturacion

> Lo que se le cobró a cada cliente, por tienda, periodo y concepto (pedidos, horas, mensualidad…).

- **Tipo:** Hecho · **Grano:** 1 fila = 1 cliente × 1 PDV × 1 periodo × 1 concepto
- **De dónde sale:** Hojas A FACTURAR, Consolidado, 'Facturación <mes>' y Tabla de Pedidos x Demanda
- **Dominio:** Facturación · **Dueño:** Facturación

| # | Columna | Tipo | Llave | Clasif. | Descripción | Regla / ejemplo |
|---|---|---|---|---|---|---|
| 1 | `facturacion_id` | BIGINT | PK | Interna | Número interno de la línea de cobro. |  |
| 2 | `fecha_id` | INTEGER | FK → dim_fecha | Interna | Apunta al día en dim_fecha (formato AAAAMMDD). Con él se obtienen año, mes, semana operativa, quincena de corte y tipo de día sin calcular nada. Es la columna para agrupar por cualquier periodo. |  |
| 3 | `cliente_id` | INTEGER | FK → dim_cliente | Interna | Apunta al comercio en dim_cliente. Se asigna buscando el nombre o código de comercio del Excel en el catálogo de clientes. Permite filtrar y comparar resultados por cliente (Olímpica, Salvator's, Éticos…). |  |
| 4 | `pdv_id` | INTEGER | FK → dim_pdv | Interna | Apunta a la tienda en dim_pdv. Se asigna extrayendo el código numérico del nombre del PDV en el Excel ('STO 130 GUADALUPE' → 130) y buscándolo en el catálogo. Si no se reconoce queda en -1 (desconocido) y se reporta. Es la base de todos los KPIs por tienda. |  |
| 5 | `programa_id` | SMALLINT | FK → dim_programa | Interna | Apunta a la línea de negocio en dim_programa (Flash, Pedidos x demanda, Estaciones, Restaurantes…). Se deduce de la carpeta y el tipo de archivo de origen. Sirve para no mezclar negocios que cobran y pagan con reglas distintas. |  |
| 6 | `servicio_id` | SMALLINT | FK → dim_servicio | Interna | Apunta a dim_servicio (MOTO, CARRO o ALISTADOR). Sale de las columnas 'servicios', 'Cargo' o 'Vehiculo'. Permite separar costos y productividad de domiciliarios y alistadores. | Puede ser 'NO APLICA' |
| 7 | `tarifa_id` | INTEGER | FK → dim_tarifa | Interna | Apunta a la versión de tarifa que estaba vigente ese día para esa combinación de comercio, programa, servicio, tipo de día y jornada. Permite recalcular el valor esperado y compararlo con lo que dice el Excel (auditoría de cobros y pagos). |  |
| 8 | `periodo_inicio` | DATE |  | Interna | Primer día del periodo cobrado (semana, quincena de corte o mes, según el cliente). |  |
| 9 | `periodo_fin` | DATE |  | Interna | Último día del periodo cobrado. | >= inicio |
| 10 | `concepto` | VARCHAR(30) |  | Interna | Qué se está cobrando: PEDIDOS, HORAS, MENSUALIDAD (estaciones), ALTA_DEMANDA, BONIFICACION, AIU, ADMIN (administración) o VEHICULO_APOYO. Permite ver de dónde viene el ingreso. | PEDIDOS \| HORAS \| MENSUALIDAD \| ALTA_DEMANDA \| BONIFICACION \| AIU \| ADMIN \| VEHICULO_APOYO |
| 11 | `unidad` | VARCHAR(10) |  | Interna | Unidad en que se mide la cantidad: PEDIDO, HORA, DIA o MES. | PEDIDO \| HORA \| DIA \| MES |
| 12 | `cantidad` | NUMERIC(12,2) |  | Interna | Cantidad cobrada en la unidad indicada (por ejemplo 1.693 horas facturadas o 285 pedidos facturados). | >= 0 |
| 13 | `valor_unitario` | NUMERIC(12,2) |  | Confidencial | Precio por unidad cobrado. Normalmente coincide con la tarifa vigente; si no, es una alerta. | >= 0 |
| 14 | `valor` | NUMERIC(14,2) |  | Confidencial | Valor total cobrado por el concepto en el periodo y PDV ('TOTAL A COBRAR'). Su suma debe cuadrar con el total del archivo de facturación. | Cuadra con 'Total a cobrar' ±1 COP |
| 15 | `dias_ejecutados` | SMALLINT |  | Interna | Días del periodo en que hubo operación ('DÍAS EJECUTADOS'). Se usa en la facturación mensual de estaciones de Olímpica. | 0 a 31 |
| 16 | `dias_festivos` | SMALLINT |  | Interna | Festivos del periodo con operación ('FESTIVOS'). Se cobran con valor de día festivo. | 0 a 31 |
| 17 | `lote_id` | INTEGER | FK → meta_lote | Interna | Apunta al lote de origen en meta_lote: el Excel, el JSON o la llamada a API de donde salió la fila. Junto con la hoja o ruta y la fila de origen, permite rastrear cualquier cifra hasta el dato exacto que la produjo. Es obligatorio en todos los hechos y permite reemplazar la carga de un lote completo si llega corregido. | Linaje obligatorio |
| 18 | `sistema_origen` | VARCHAR(30) |  | Interna | Sistema que generó el dato: DRIVE_EXCEL para los Excel históricos, APP_WUALA, ALLOCATOR o la API de un cliente para las fuentes nuevas. Permite comparar fuentes, saber cuál manda cuando dos traen el mismo registro y filtrar si una fuente tuvo un problema. | DRIVE_EXCEL \| APP_WUALA \| ALLOCATOR |
| 19 | `id_origen` | VARCHAR(80) |  | Interna | Identificador del registro en su sistema de origen (por ejemplo el id del objeto JSON o el número de fila del Excel convertido a texto). Con sistema_origen forma una llave única por fuente, para que dos sistemas no se pisen y para poder actualizar un registro cuando el sistema lo reenvía. | Ej. id del JSON |
| 20 | `hoja_origen` | VARCHAR(120) |  | Interna | En un Excel, el nombre exacto de la hoja de donde se leyó la fila (por ejemplo 'Info - QUINCENAL' o 'Sheet1'). En un JSON, la ruta dentro del documento (por ejemplo '$.pedidos'). Sirve para auditoría y para depurar errores de carga. | Ej. 'Info - QUINCENAL' o '$.pedidos' |
| 21 | `fila_origen` | INTEGER |  | Interna | Número de fila dentro de la hoja del Excel o posición del registro dentro del lote JSON. Con lote, hoja y fila se puede ubicar el dato exacto en el original. | > 0 |
| 22 | `cargado_en` | TIMESTAMP |  | Interna | Fecha y hora (Bogotá) en que el ETL insertó la fila por primera vez. Sirve para saber desde cuándo existe el dato en la base. | Hora de Bogotá |
| 23 | `actualizado_en` | TIMESTAMP |  | Interna | Fecha y hora (Bogotá) de la última vez que el ETL modificó la fila, por ejemplo cuando un pedido pasa de 'en curso' a 'entregado' en una carga posterior. Permite cargas incrementales («dame lo que cambió desde ayer») y saber qué tan fresco está cada registro. | >= cargado_en |

## dw.dim_servicio

> Qué hace la persona: entrega en moto, entrega en carro o alista pedidos en tienda.

- **Tipo:** Dimensión · **Grano:** 1 fila = 1 servicio
- **De dónde sale:** Columnas servicios / Cargo / Vehiculo
- **Dominio:** Operación · **Dueño:** Operaciones

| # | Columna | Tipo | Llave | Clasif. | Descripción | Regla / ejemplo |
|---|---|---|---|---|---|---|
| 1 | `servicio_id` | SMALLINT | PK | Interna | Número interno del servicio. |  |
| 2 | `servicio` | VARCHAR(15) | NK | Interna | Tipo de servicio prestado: MOTO (domiciliario en moto), CARRO (domiciliario en carro, usado en pedidos grandes) o ALISTADOR (prepara los pedidos dentro de la tienda). | MOTO \| CARRO \| ALISTADOR |
| 3 | `rol` | VARCHAR(15) |  | Interna | Rol de la persona: DOMICILIARIO (entrega) o ALISTADOR (prepara). Agrupa MOTO y CARRO como domiciliarios. | DOMICILIARIO \| ALISTADOR |

## dw.dim_asociado

> Las personas que trabajan. Es la única tabla con datos personales, y por eso tiene candado.

- **Tipo:** Dimensión · **Grano:** 1 fila = 1 persona
- **De dónde sale:** Columnas Identificacion / cedula asocoiado / nombre
- **Dominio:** Liquidación · **Dueño:** Talento humano / Nómina

| # | Columna | Tipo | Llave | Clasif. | Descripción | Regla / ejemplo |
|---|---|---|---|---|---|---|
| 1 | `asociado_id` | INTEGER | PK | Interna | Número interno de la persona. Los hechos solo guardan este número, nunca la cédula ni el nombre. Así el análisis no expone datos personales. | Autonumérica |
| 2 | `cedula_hash` | CHAR(64) | NK | Confidencial | Huella cifrada (SHA-256 con una clave secreta) de la cédula. Permite reconocer a la misma persona en archivos distintos sin guardar su cédula a la vista. | Permite cruzar sin ver la cédula |
| 3 | `cedula` | VARCHAR(15) |  | Personal (restringida) | Número de documento de identidad. Es un dato personal protegido por la Ley 1581 de 2012 y solo lo ve el rol de nómina. | Solo rol nómina |
| 4 | `nombre` | VARCHAR(120) |  | Personal (restringida) | Nombre completo normalizado de la persona. Es un dato personal y solo lo ve el rol de nómina. | Solo rol nómina |
| 5 | `cargo` | VARCHAR(20) |  | Interna | Cargo con el que opera: DOMICILIARIO o ALISTADOR. | DOMICILIARIO \| ALISTADOR |
| 6 | `vinculo` | VARCHAR(20) |  | Confidencial | Tipo de relación con la empresa: DEPENDIENTE o PROVEEDOR_EXTERNO (columnas 'Dependiente' y 'Proveedor Exter' del Allocator). Cambia cómo se liquida. | DEPENDIENTE \| PROVEEDOR_EXTERNO |
| 7 | `ciudad_base` | VARCHAR(40) |  | Interna | Ciudad donde la persona opera principalmente. Sirve para análisis de rotación y cobertura por ciudad. |  |
| 8 | `primer_turno` | DATE |  | Interna | Fecha del primer turno registrado de la persona. Se calcula desde fact_turno y sirve para medir antigüedad y rotación. | Para rotación |
| 9 | `ultimo_turno` | DATE |  | Interna | Fecha del último turno registrado. Si es antigua, la persona probablemente ya no está activa. | Para rotación |

## dw.dim_tarifa

> La lista de precios, con fechas. Dice cuánto valía un pedido o una hora en un día dado.

- **Tipo:** Dimensión · **Grano:** 1 fila = 1 combinación comercio × programa × servicio × tipo de día × jornada, por periodo de vigencia
- **De dónde sale:** Hojas TARIFARIO y 'Maestro negociaciones' de los Facturador 2.0
- **Dominio:** Comercial · **Dueño:** Comercial / Facturación

| # | Columna | Tipo | Llave | Clasif. | Descripción | Regla / ejemplo |
|---|---|---|---|---|---|---|
| 1 | `tarifa_id` | INTEGER | PK | Interna | Número interno de una versión de tarifa. Cada cambio de precio crea una fila nueva con sus fechas de vigencia. |  |
| 2 | `cod_comercio` | VARCHAR(10) |  | Interna | Comercio al que aplica la tarifa. Cada cliente negocia sus propios precios. |  |
| 3 | `programa` | VARCHAR(30) |  | Interna | Programa al que aplica (Flash, Pedidos x demanda, Restaurantes…). |  |
| 4 | `servicio` | VARCHAR(15) |  | Interna | Servicio al que aplica: MOTO, CARRO o ALISTADOR. |  |
| 5 | `tipo_dia` | VARCHAR(10) |  | Interna | Tipo de día al que aplica: ORDINARIO, DOMINICAL o FESTIVO. Los domingos y festivos tienen tarifa más alta. | ORDINARIO \| DOMINICAL \| FESTIVO |
| 6 | `jornada` | VARCHAR(10) |  | Interna | Jornada a la que aplica: DIURNA o NOCTURNA. Las horas nocturnas se pagan y cobran a otro valor. | DIURNA \| NOCTURNA |
| 7 | `valor_pedido` | NUMERIC(12,2) |  | Confidencial | Precio por pedido entregado, en pesos. Es lo que se cobra o paga por cada pedido en modelos por producción. | >= 0 |
| 8 | `pedidos_garantizados_hora` | NUMERIC(6,2) |  | Confidencial | Cantidad de pedidos por hora que se garantiza pagar aunque no se hagan. Si la persona hace menos, se le paga el garantizado. | >= 0 |
| 9 | `valor_hora` | NUMERIC(12,2) |  | Confidencial | Precio por hora diurna disponible, en pesos. Se usa en los modelos que cobran o pagan por tiempo. | >= 0 |
| 10 | `valor_hora_nocturna` | NUMERIC(12,2) |  | Confidencial | Precio por hora nocturna, en pesos. Normalmente mayor que la diurna por el recargo. | >= 0 |
| 11 | `km_base` | NUMERIC(6,2) |  | Confidencial | Kilómetros incluidos en el valor del pedido. Lo que pase de aquí se cobra como km adicional. | >= 0 |
| 12 | `valor_km_adicional` | NUMERIC(12,2) |  | Confidencial | Precio de cada kilómetro por encima del km base, en pesos. | >= 0 |
| 13 | `minutos_espera` | SMALLINT |  | Confidencial | Minutos de espera en tienda incluidos sin costo. Pasado este tiempo se cobra tiempo adicional. | >= 0 |
| 14 | `valor_quincena` | NUMERIC(14,2) |  | Confidencial | Valor fijo por quincena, usado sobre todo para alistadores con pago fijo. | >= 0 |
| 15 | `horas_garantizadas_quincena` | NUMERIC(6,2) |  | Confidencial | Horas por usuario y quincena pactadas con el cliente (por ejemplo 96). Sirve para medir si se cumplió el contrato en cada PDV. | Ej. 96 |
| 16 | `vigente_desde` | DATE |  | Interna | Fecha desde la que rige esta tarifa. Un pedido usa la tarifa cuya vigencia contiene su fecha. |  |
| 17 | `vigente_hasta` | DATE |  | Interna | Fecha hasta la que rige; 9999-12-31 si es la actual. Dos versiones de la misma combinación nunca se pueden solapar. | No se solapan |

## dw.meta_lote

> El registro de cada entrega de datos (un Excel, un JSON o una llamada a una API): de dónde vino, con qué contrato y si se cargó bien.

- **Tipo:** Metadatos · **Grano:** 1 fila = 1 lote recibido
- **De dónde sale:** Generada por el ETL al recibir cada lote
- **Dominio:** Metadatos · **Dueño:** Gobierno de datos

| # | Columna | Tipo | Llave | Clasif. | Descripción | Regla / ejemplo |
|---|---|---|---|---|---|---|
| 1 | `lote_id` | INTEGER | PK | Interna | Número interno de cada entrega de datos recibida, sea un Excel, un archivo JSON o una respuesta de API. Lo usan todos los hechos para saber de dónde vino cada fila. |  |
| 2 | `tipo_fuente` | VARCHAR(10) |  | Interna | Formato en que llegó el lote: EXCEL, JSON, API o CSV. Define qué lector usa el ETL en el paso de extracción. | EXCEL \| JSON \| API \| CSV |
| 3 | `sistema_origen` | VARCHAR(30) |  | Interna | Sistema que envió el lote (DRIVE_EXCEL, APP_WUALA, ALLOCATOR, la API de un cliente…). Permite medir la calidad y la puntualidad de cada fuente por separado. | DRIVE_EXCEL \| APP_WUALA |
| 4 | `contrato` | VARCHAR(60) |  | Interna | Nombre del contrato de datos que el lote debe cumplir (por ejemplo pedidos_wuala). El contrato dice qué campos trae, de qué tipo, cuáles son obligatorios y cuál es la llave. Si el lote no lo cumple, se rechaza completo antes de tocar el modelo. | pedidos_wuala |
| 5 | `contrato_version` | VARCHAR(10) |  | Interna | Versión del contrato con la que se validó el lote (por ejemplo 1.0.0). Cuando la fuente agrega o cambia campos se publica una versión nueva, y así se sabe con qué reglas entró cada dato histórico. | 1.0.0 |
| 6 | `ubicacion` | VARCHAR(400) |  | Interna | Ruta completa del archivo en Google Drive o dirección (endpoint) de la API consultada. Permite volver al original para verificar. | G:\Unidades compartidas\… |
| 7 | `carpeta` | VARCHAR(120) |  | Interna | Carpeta de origen en Drive (por ejemplo PAGO QUINCENAL o FACTURADOR MOTOS). Solo aplica a los Excel; ayuda a clasificar el tipo de archivo. | PAGO QUINCENAL |
| 8 | `sha256` | CHAR(64) | NK | Interna | Huella digital del contenido del lote. Si llega otra vez el mismo contenido, no se vuelve a cargar; si cambió (un Excel corregido, un JSON reenviado con cambios), se reemplaza su carga. | Detecta cambios y duplicados |
| 9 | `periodo_desde` | DATE |  | Interna | Primer día que cubren los datos del lote (por ejemplo el inicio de la quincena). Sirve para saber qué periodos ya llegaron y detectar huecos. |  |
| 10 | `periodo_hasta` | DATE |  | Interna | Último día que cubren los datos del lote. Con periodo_desde se arma el calendario de cobertura por fuente: qué días tienen datos y cuáles faltan. | >= periodo_desde |
| 11 | `recibido_en` | TIMESTAMP |  | Interna | Fecha y hora en que llegó el lote o, para un Excel, su última modificación en Drive. Sirve para medir puntualidad de las fuentes y detectar correcciones tardías. |  |
| 12 | `version_regla` | VARCHAR(20) |  | Interna | Versión del archivo según la regla de precedencia (PAGO, CORRECCION, FORMULAS, COPIA…). Decide qué lote manda cuando hay varios del mismo periodo. | PAGO \| CORRECCION \| FORMULAS |
| 13 | `filas_recibidas` | INTEGER |  | Interna | Cantidad de registros que traía el lote. Es el punto de partida para comprobar que no se perdió nada en el camino. | >= 0 |
| 14 | `filas_cargadas` | INTEGER |  | Interna | Cantidad de registros que llegaron al modelo después de limpiar y deduplicar. La diferencia con las recibidas debe explicarse con rechazos o duplicados. | <= filas_recibidas |
| 15 | `filas_rechazadas` | INTEGER |  | Interna | Cantidad de registros que fueron a cuarentena por no cumplir una regla de calidad. Si supera el umbral acordado, el lote completo se detiene. | >= 0 |
| 16 | `cargado_en` | TIMESTAMP |  | Interna | Fecha y hora en que el ETL terminó de procesar el lote. |  |
| 17 | `estado_carga` | VARCHAR(15) |  | Interna | Ciclo de vida del lote: PENDIENTE (registrado, aún no leído), EXTRAIDO (copiado a raw), OK (integrado al modelo), OMITIDO (el archivo no tiene ninguna hoja reconocida), RECHAZADO (no se pudo leer o no cumplió su contrato) o REEMPLAZADO (llegó una versión corregida del mismo archivo y sus filas se borraron). | PENDIENTE \| EXTRAIDO \| OK \| OMITIDO \| RECHAZADO \| REEMPLAZADO |

## dw.map_codigo_fuente

> El traductor de códigos: cada sistema llama distinto a la misma tienda, cliente o persona, y esta tabla dice que todos son el mismo.

- **Tipo:** Metadatos · **Grano:** 1 fila = 1 código externo de un sistema, por periodo de vigencia
- **De dónde sale:** Mantenida por el dueño del dato; el ETL propone códigos nuevos sin mapear
- **Dominio:** Metadatos · **Dueño:** Gobierno de datos

| # | Columna | Tipo | Llave | Clasif. | Descripción | Regla / ejemplo |
|---|---|---|---|---|---|---|
| 1 | `mapeo_id` | INTEGER | PK | Interna | Número interno de cada equivalencia de código. |  |
| 2 | `entidad` | VARCHAR(20) | NK | Interna | Qué se está traduciendo: PDV, CLIENTE, ASOCIADO, SERVICIO o PROGRAMA. Indica en qué dimensión hay que buscar id_interno. | PDV \| CLIENTE \| ASOCIADO \| SERVICIO \| PROGRAMA |
| 3 | `sistema_origen` | VARCHAR(30) | NK | Interna | Sistema que usa el código externo. El mismo texto puede significar cosas distintas en dos sistemas, por eso la equivalencia es por sistema. | APP_WUALA \| ALLOCATOR \| CRUZ_VERDE_API |
| 4 | `codigo_externo` | VARCHAR(80) | NK | Interna | Código o nombre tal como lo manda el sistema (por ejemplo 'STO 130 GUADALUPE', '130' o el id de tienda de la API de un cliente). Es lo que el ETL busca al cargar. | 'STO 130 GUADALUPE' o '130' |
| 5 | `id_interno` | INTEGER |  | Interna | Llave de la dimensión a la que equivale el código (pdv_id, cliente_id, asociado_id…). Así, tres formas de escribir la misma tienda terminan en un solo pdv_id. | pdv_id, cliente_id… |
| 6 | `nombre_externo` | VARCHAR(120) |  | Interna | Nombre descriptivo que usa el sistema de origen. Ayuda al dueño del dato a revisar y aprobar el mapeo. |  |
| 7 | `vigente_desde` | DATE | NK | Interna | Fecha desde la que aplica la equivalencia. Si un sistema reutiliza un código para otra tienda, se cierra la anterior y se abre una nueva. |  |
| 8 | `vigente_hasta` | DATE |  | Interna | Fecha hasta la que aplica. 9999-12-31 indica que sigue vigente. | 9999-12-31 si sigue vigente |
| 9 | `estado` | VARCHAR(12) |  | Interna | PROPUESTO cuando el ETL encontró un código nuevo y sugirió a qué corresponde, APROBADO cuando el dueño del dato lo confirmó. Solo los aprobados se usan para cargar hechos; mientras tanto la fila apunta al miembro -1. | PROPUESTO \| APROBADO |
| 10 | `aprobado_por` | VARCHAR(60) |  | Interna | Rol que aprobó la equivalencia (no el nombre de la persona). Deja trazabilidad de quién decidió que dos códigos son lo mismo. | Responsable de datos |

## dw.dim_proveedor

> Las empresas que prestan el servicio de entrega en las tiendas (Wuala y otros operadores).

- **Tipo:** Dimensión · **Grano:** 1 fila = 1 proveedor
- **De dónde sale:** Matriz 'TIENDAS POR PROVEEDOR.xlsx' (columna Proveedor servicio usuario)
- **Dominio:** Operación · **Dueño:** Operaciones

| # | Columna | Tipo | Llave | Clasif. | Descripción | Regla / ejemplo |
|---|---|---|---|---|---|---|
| 1 | `proveedor_id` | INTEGER | PK | Interna | Llave sustituta del proveedor | Autonumérica |
| 2 | `proveedor` | VARCHAR(40) | NK | Interna | Nombre normalizado del proveedor | WUALA \| ENTREGAS LOGISTICAS \| SERGEM |

## dw.pdv_proveedor

> Qué proveedores atienden cada tienda y desde cuándo. Una tienda puede tener varios a la vez.

- **Tipo:** Dimensión · **Grano:** 1 fila = 1 tienda × 1 proveedor × 1 vigencia
- **De dónde sale:** Matriz 'TIENDAS POR PROVEEDOR.xlsx' (scripts/maintenance/cargar_proveedores.py)
- **Dominio:** Operación · **Dueño:** Operaciones

| # | Columna | Tipo | Llave | Clasif. | Descripción | Regla / ejemplo |
|---|---|---|---|---|---|---|
| 1 | `pdv_proveedor_id` | INTEGER | PK | Interna | Llave sustituta de la asignación | Autonumérica |
| 2 | `codigo_pdv` | VARCHAR(10) | NK | Interna | Código de la tienda (el mismo de dim_pdv; sobrevive a sus versiones) | '432' para SAO 432 |
| 3 | `proveedor_id` | INTEGER | NK | Interna | Proveedor que atiende la tienda (apunta a dim_proveedor) | Lo garantiza la carga |
| 4 | `vigente_desde` | DATE | NK | Interna | Fecha desde la que la matriz dice que el proveedor atiende la tienda | Fecha de carga de la matriz |
| 5 | `vigente_hasta` | DATE |  | Interna | Último día de la asignación; vacío si sigue vigente | Se cierra cuando una matriz nueva ya no la trae |
| 6 | `fuente` | VARCHAR(80) |  | Interna | Archivo de la matriz que creó la asignación | TIENDAS POR PROVEEDOR.xlsx |
| 7 | `cargado_en` | TIMESTAMP |  | Interna | Fecha y hora (Bogotá) en que el ETL insertó la fila por primera vez. Sirve para saber desde cuándo existe el dato en la base. | Hora de Bogotá |
