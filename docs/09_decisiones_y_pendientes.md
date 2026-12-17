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
