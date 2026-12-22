# 9. Decisiones tomadas y pendientes

## Decisiones tomadas

| Fecha | Decisión | Motivo |
|---|---|---|
| 2026-12 | Los Excel originales son **de solo lectura**; el ETL nunca los modifica, mueve ni borra. | Regla del dueño de los datos. |
| 2026-12 | Los datos no se suben a servicios externos; PostgreSQL corre en el PC de ihungo con Docker Desktop. | Datos sensibles (cédulas, pagos). |
| 2026-12 | No se cargan los archivos de USUARIOS ACTIVOS. | Datos personales que no se necesitan. |
| 2026-12 | Modelo estrella v2.1 aprobado; v2.2 agrega `meta_lote`, `map_codigo_fuente`, columnas de linaje y contratos JSON para ingesta continua. | Uso futuro: ingesta diaria y consulta por toda la empresa. |
| 2026-12 | Arquitectura ELT: Python extrae a `raw`, SQL transforma. | Reprocesar sin releer Excel; lógica legible en SQL. |
| 2026-12 | Gobernanza generada por el ETL (catálogo, reglas, linaje, incidentes, permisos por columna). | Pedido explícito: gobernanza clara y viva, no solo un documento. |
| 2026-12 | Cédulas seudonimizadas con HMAC-SHA256 y sal secreta. | Analizar por persona sin exponer la identidad. |
| 2026-12 | Llave de tienda común: Olímpica usa el número ('22'); los demás clientes llevan prefijo (CV-, ET-, SV-, HP-). | Evitar que la tienda 22 de Olímpica choque con la 22 de Cruz Verde. |
| 2026-12 | Quincena de corte Olímpica: Q1 = 26 del mes anterior al 10; Q2 = 11 al 25. | Así factura el cliente. |

## Pendientes de definir con el negocio

| Tema | Qué hay que decidir | Valor provisional en el código |
|---|---|---|
| Precedencia de versiones | Qué archivo manda cuando el mismo registro aparece en varios | VALIDACION > FACTURADOR > PAGO > CORRECCION > LIQUIDADOR > INFO > BASE (`config.yaml`) |
| Tolerancia de conciliación | Cuánta diferencia se acepta entre Excel y base | $1.000 o 0,5 % por archivo |
| Restaurantes | Si se cargan los 88 facturadores de ~100 MB | Excluidos |
| Fuente de 2024 | Qué archivo es la verdad para 2024 | Los PAGO quincenales (Detallado domiciliario/alistador) |
| "Valor Factura" | Qué significa la columna en las exportaciones de pedidos | Se carga como `valor_factura_cliente` (Confidencial) |
| Promesa de entrega | Si `ts_promesa` = fecha programada + franja + tiempo de promesa | Así se calcula (supuesto) |
| Responsables | Nombres reales de dueños y administradores por dominio | Solo cargos |
| `fact_venta_pdv_mes` | Si se agrega una tabla de ventas de las tiendas para modelar demanda | No existe |
| Acceso en red | Cuándo y para quién abrir la base fuera del PC | Solo `127.0.0.1` |

## Segunda ola de fuentes

En la prueba con las muestras, 30 de 55 archivos quedaron `OMITIDO` porque tienen formatos todavía no soportados. Estos son los siguientes a incorporar:

1. Liquidaciones semanales Eje y Occidente, y Rest + Olímpica 360 (y sus "información semanal").
2. Pagos pendientes y novedades (Guacarí).
3. "Revisión de horas - detallado".
4. Facturación mensual por cliente (A FACTURAR, Olímpica Hoja1, Salvator's, Hot Punto, Tabla) → `fact_facturacion`.
5. Hoja TARIFARIO de los Facturadores 2.0 (tabla con varias secciones) → `dim_tarifa`.
6. Easy Track, vehículos de apoyo y pedidos especiales.

## Facturación 2024–2026 (HISTORICO FACTURACION)

Fuente: `G:\Unidades compartidas\REPORTE FACTURACION WUALA\HISTORICO FACTURACION` (1.408 archivos leídos, 0 errores).
Formatos en `config/familias.yaml` (familias `fac_*`), unión en `sql/34_stg_facturacion.sql`, carga en `sql/70_hechos.sql`.
Cada fila de `stg.facturacion` que no se carga tiene un `motivo`:

| Regla | Motivo |
|---|---|
| Cliente por carpeta (no por comercio): Olímpica, Cruz Verde, Éticos, Salvator's, Hot Punto, CMX SAS, IQVIA | `SIN CLIENTE` |
| Se excluyen: consolidado anual Olímpica, informes Admin Wuala (borradores de demanda), Hot Punto 2024 "facturacion.xlsx" | `ARCHIVO EXCLUIDO` |
| Consolidados ("Total Factura", "Consolidado", "Detalle" de Easy Track, "FACTURAS Q") sirven para cuadrar, no se suman | `CONTROL` |
| Filas de total, sin valor o con periodo antes de 2024 o en el futuro | `FILA DE TOTAL`, `SIN VALOR`, `FUERA DE RANGO` |
| Periodo: rango explícito "del N al M", semana, Q1/Q2 (Olímpica 26–10 / 11–25; otros 1–15 / 16–fin) o mes (Olímpica 26–25). Hot Punto, IQVIA, call center y asesores toman el mes de la hoja | `SIN PERIODO` |
| Personal fijo: hojas con un corte más viejo que el del archivo son copias de meses anteriores | `HOJA DE OTRO CORTE` |
| Personal fijo: valor = "total más adm"; si no viene, Total + Total adm (cuando "Total adm" es solo la administración) o Total adm (cuando es el gran total) | — |
| Varias hojas de cobro del mismo archivo y periodo: gana la llamada "A facturar"; si dos hojas tienen casi las mismas tiendas, la de mayor total | `HOJA SECUNDARIA` |
| Dos hojas con el mismo total exacto | `HOJA REPETIDA` |
| Olímpica por negocio: si el detalle cuadra con "Total Factura" (±$1.000 o 0,5 %) se carga el detalle; si no, el Total Factura | `DETALLE NO CUADRA` |
| Una versión por factura (cliente, tipo, periodo o mismo total del mes): gana corrección > v# > original; fuera de carpetas de analistas y sin "copia/simulación/comparativo"; luego la más reciente. Descartes en `control.duplicado` | `VERSION DESCARTADA` |
| Restaurantes: semanas que ya están en la factura quincenal consolidada | `CUBIERTO POR CONSOLIDADO` |
| "FACTURAS <mes> Q" solo aporta conceptos que no tienen archivo propio ese mes | `CONTROL` |

Por qué la facturación supera de lejos a la liquidación: alistadores, personal fijo (asesores, BPO, IQVIA),
pedidos garantizados y restaurantes no se pagan por la liquidación de asociados; solo motos/carros de Olímpica
(y Éticos 2026) tienen liquidación. Vistas para el dashboard: `mart.vw_facturacion`, `mart.vw_margen`, `mart.vw_cuadre_anual`.

Pendientes de facturación:
- Olímpica por negocio: unas 8.800 filas de detalle no cuadran con su Total Factura y se carga el total (sin tienda).
- Alistadores 2024 quedan ~13 % por debajo de lo que dice "FACTURAS Q" (1.721 vs 1.988 M ene–nov).
- Kokoriko y Piccolo solo tienen facturación 2022–2023 (fuera de alcance). Digitación no se cargó (es 2023).

## Liquidación 2024: pago quincenal que había quedado omitido (18-dic-2026)

Los incidentes "No se pudo leer" de la corrida 1 eran cortes de red con Drive; la corrida 2 leyó esos archivos.
El hueco de ene–jun 2024 (y sep/oct/nov/dic bajos) era de **formato**: 85 archivos de `LIQUIDACION 2024\PAGO QUINCENAL`
quedaron `OMITIDO` porque sus hojas tienen otros nombres ("DETALLADO - DOMIC", "DETALLADO OLIMP - ALIST",
"Detallado domiciliario FLASH"…) y columnas (`fecha` / `fecha_inicio_2`, con o sin `suma_de_valor_`).

- Familias `liq_2024_*` en `config/familias.yaml`, solo para la carpeta de 2024. Excluyen novedades, pagos pendientes,
  validaciones, auditorías, "valores viejos", "días y pedidos" y pedidos especiales (son cálculos o copias).
- Feb-Q2 a dic 2024: detalle diario por persona (mismas tablas raw que el formato 2024 ya soportado).
- Ene Q1 a feb Q2 2024: solo hay **total por persona y quincena** (`raw.liq_quincenal_2024_total`). Fecha = fin de la
  quincena (del nombre del archivo o carpeta, `util.periodo_factura`). Tienda solo si el archivo la trae.
- Extracción dirigida: `scripts/extraer_liquidacion_2024.py` (23 de 30 archivos aportaron hojas; los otros 7 son copias
  intermedias del mismo pago). Corrida corta: `scripts/probar_liquidacion.py` (no toca pedidos, turnos ni facturación).
- Los archivos repetidos de la misma quincena (p. ej. "PAGO" y "DETALLADO" de marzo Q1) se resuelven con la regla de
  versiones de `fact_liquidacion` (una fila por asociado · día · tienda · servicio).

## Proveedor por tienda (18-dic-2026)

Fuente: `TIENDAS POR PROVEEDOR.xlsx` (raíz del repo). Se carga con `scripts/cargar_proveedores.py [ruta] [--desde fecha]`.

- `dw.dim_proveedor` (WUALA, ENTREGAS LOGISTICAS, SERGEM, SERVIFLASH, MARKETMIX, INCOPAC) y `dw.pdv_proveedor`
  (tienda × proveedor × vigencia). **Una tienda puede tener varios proveedores** (10 tiendas en la matriz actual).
- La matriz no trae fechas. **Decisión: vigente desde la fecha de carga** (18-dic-2026). Lo anterior a esa fecha sale
  "SIN ASIGNAR". Si llega una matriz nueva: lo que ya no aparece se cierra el día anterior, lo nuevo se abre y lo
  igual no cambia. Para asignar historia, cargar matrices antiguas con `--desde`.
- Código de tienda con `util.clave_pdv` (igual que los hechos); sin número, por nombre. EXPODRINKS no se pudo ubicar.
- Vistas: `mart.vw_pdv_proveedor` (una fila por tienda × proveedor, para listas de filtro) y la columna `proveedores`
  ("ENTREGAS LOGISTICAS, SERGEM") en `vw_pedidos`, `vw_turnos`, `vw_liquidacion`, `vw_facturacion`, `vw_margen`,
  `vw_base_regresion` y `vw_kpi_pdv_quincena`, resuelta a la fecha del hecho (en `vw_margen`, al cierre de la quincena).
  **Para sumar dinero filtre por la columna `proveedores`** (p. ej. `proveedores LIKE '%SERGEM%'`); unir los hechos con
  `vw_pdv_proveedor` cuenta dos veces las tiendas con dos proveedores.
- Regla de calidad INT-04: tiendas de la matriz que no existen en `dim_pdv`.

## Revisión de calidad de datos (18-dic-2026)

| # | Problema visto en el tablero | Causa | Qué se hizo |
|---|---|---|---|
| 1 | 7.446 pedidos sin tienda en nov-26 (18 %) | "TIENDA NOT FOOD" y "EXPODRINKS" no traen número | Código por nombre: `NOTFOOD`, `EXPODRINKS` (`util.pdv_por_nombre`). "TIENDA PRUEBA" va a cuarentena (`PRUEBA`) |
| 2 | Turnos sep–dic 2024 casi sin horas | La fuente no las trae: las otras versiones (validaciones diarias, liquidadores semanales) traen 0, que no es dato. Con horas > 0: sep 458, oct 37, nov 21, dic 29 turnos de ~12.000 | `fact_turno` completa horas con otra versión solo si trae > 0 (`sql/70_hechos.sql`). En el mart un turno con 0 horas cuenta como sin horas: pedidos por hora oficial queda vacío y el estimado usa horas programadas |
| 3 | Turno de la tienda 340 con −21.770 millones (y 2 negativos más) | `valor_final_total_horas` negativo en la hoja Allocator de los Facturador 2.0 de 2026 | Se carga vacío; regla VAL-03 lo cuenta |
| 4 | 1.652 pedidos con más de 200 km | Dato de origen (sobre todo pedidos por demanda) | **Sin cambios por ahora** (decisión del negocio) |
| 5 | Cancelados sin marcar en jul, oct y dic-26 | La exportación trae `pedido cancelado` = NO en todo el mes; en oct y dic casi no hay pedidos sin entrega, así que parece que vienen sin los cancelados | Pedidos del mart = entregados según el glosario (no cancelado **y** con hora de entrega). Regla COM-03 avisa de meses sin cancelados |
| 6 | Sin horas de ene–mar 2024 | Los turnos del Allocator empiezan el 2024-04-09 y la liquidación 2024 no trae horas | Límite de la fuente: pedidos por hora queda vacío |
| 7 | 110 códigos SV- | Turnos sin comercio en carpetas de Salvator's/informes se tomaban como Salvator's por la carpeta; "SALVATOR'S PDV 38/92" sin comercio quedaban como Olímpica 38/92 | `util.cliente(comercio, ubicación, texto_tienda)`: el texto de la tienda manda. Quedan SV-21, 38, 84, 92 y 93. Las tiendas que ningún dato usa se borran de `dim_pdv` |
| 8 | 6.597 filas de facturación cruzan de mes | **Es correcto**: Olímpica cobra del 26 al 10 / del 11 al 25 (mes del 26 al 25) y los restaurantes por semana | Sin cambio de datos. Las pruebas deben comparar por `quincena_corte` (o `anio`/`mes` de `vw_facturacion`). Regla CON-03: periodos de más de 35 días |

Pedidos por hora (`vw_base_regresion`, `vw_kpi_pdv_quincena`):
- `pedidos_por_hora` (oficial): solo horas ejecutadas reales y solo tienda-día con al menos el 80 % de los turnos con horas
  (`cobertura_horas`); si no, vacío. Ya no se completa con horas pagadas.
- `pedidos_por_hora_estimado`: usa `horas_estimadas` = ejecutadas o, si faltan, programadas. Mirar junto con `cobertura_horas`.

Aplicado sobre la base con un parche directo (corrida 13, `PARCHE`), sin reconstruir. "TIENDA PRUEBA" resultó ser
7.294 pedidos (ago-2024 a nov-2026, sobre todo oct–nov 2025; casi sin domiciliario y sin valor a cobrar): salieron de
`fact_pedido` a cuarentena. Ya estaban sin tienda, así que no afectaban rankings ni regionales.

Pendientes con el negocio:
- Ciudad y regional de NOTFOOD y EXPODRINKS.
- INT-01: quedan 35.147 pedidos sin tienda (2,6 %) en otros meses.
- Confirmar con operación si las exportaciones de jul, oct y dic-2026 vienen sin las filas canceladas.
- Horas de sep-2024 y de ene–mar 2024: buscar otra fuente (p. ej. "Revisión de horas - detallado", segunda ola).
- Km > 200: revisar con operación si es un error de unidad.

## Resultado de la prueba con muestras (17-dic-2026)

| Medida | Valor |
|---|---|
| Archivos leídos / cargados / omitidos | 55 / 25 / 30 |
| Pedidos | 25.340 |
| Turnos | 13.121 |
| Pagos (asociado × día) | 8.979 |
| Tiendas / asociados | 206 / 829 |
| Filas en cuarentena | 297 (todas subtotales del formato 2024) |
| Conciliación de los 3 pagos quincenales (2024, 2025, 2026) | Diferencias de $0,06, $0,29 y −$0,06 |
| Reglas que fallan | CON-01 (68 pedidos con entrega antes de la salida a ruta; dato de origen) y OPO-01 (archivos históricos, esperado) |
