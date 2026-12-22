<!-- Archivo GENERADO por docs/generar_docs.py. No editar a mano: cambia modelo/ o gobierno/ y vuelve a generar. -->

# 6b. Catálogo de gobierno (generado)

Todo lo de esta página se carga en el esquema `gobierno` al crear la base (`sql/04_catalogo.sql` y `sql/05_permisos.sql`). Cambiarlo es cambiar `gobierno/generar.py` y regenerar.

## Dominios y responsables

| Dominio | Qué cubre | Dueño | Administrador | Custodio técnico | Tablas |
|---|---|---|---|---|---|
| Facturación | Lo que se cobra a cada cliente por PDV y periodo. | Líder de facturación | Analista de facturación | Equipo de datos/TI | `fact_facturacion`, `dim_cliente` |
| Liquidación | Lo que se paga a cada asociado por día, PDV y programa. | Líder de nómina/liquidaciones | Analista de liquidaciones | Equipo de datos/TI | `fact_liquidacion`, `dim_asociado` |
| Operación | Pedidos, turnos, tiendas y servicios: lo que pasó en la calle. | Líder de operaciones | Coordinador de operaciones | Equipo de datos/TI | `fact_pedido`, `fact_turno`, `dim_pdv`, `dim_servicio`, `dim_proveedor`, `pdv_proveedor` |
| Comercial | Tarifas negociadas y líneas de negocio. | Líder comercial | Analista de facturación | Equipo de datos/TI | `dim_tarifa`, `dim_programa` |
| Metadatos | Calendario, lotes de carga y equivalencias de códigos. | Responsable de datos | Equipo de datos | Equipo de datos/TI | `meta_lote`, `map_codigo_fuente`, `dim_fecha` |

> Los dueños están escritos como cargos. Falta poner los nombres reales (decisión pendiente).

## Glosario de negocio (definiciones oficiales de indicadores)

| Término | Definición | Cálculo | Dónde se consulta | Dominio |
|---|---|---|---|---|
| **Pedido entregado** | Pedido con hora de fin de tracking y no cancelado. | `es_cancelado = false AND ts_fin_tracking IS NOT NULL` | `mart.vw_kpi_pdv_quincena` | Operación |
| **Tiempo total de entrega** | Minutos desde que el cliente crea el pedido hasta que se entrega. | `avg(minutos_totales) de pedidos entregados` | `mart.vw_kpi_pdv_quincena` | Operación |
| **Cumplimiento de promesa** | Porcentaje de pedidos entregados a la hora prometida o antes. | `count(ts_fin_tracking <= ts_promesa) / count(*)` | `mart.vw_kpi_pdv_quincena` | Operación |
| **Productividad por hora** | Pedidos entregados por cada hora ejecutada en un PDV. | `pedidos entregados / sum(horas_ejecutadas)` | `mart.vw_kpi_pdv_quincena` | Operación |
| **Cumplimiento de horas garantizadas** | Horas ejecutadas frente a las horas garantizadas por contrato en la quincena. | `sum(horas_ejecutadas) / horas_garantizadas_quincena` | `mart.vw_kpi_pdv_quincena` | Comercial |
| **Valor cobrado** | Total facturado al cliente en el periodo, sin IVA. | `sum(fact_facturacion.valor)` | `mart.vw_margen` | Facturación |
| **Valor pagado** | Total liquidado a los asociados en el periodo. | `sum(fact_liquidacion.valor_pagado)` | `mart.vw_margen` | Liquidación |
| **Margen operativo** | Diferencia entre lo cobrado y lo pagado por PDV y periodo. | `valor cobrado - valor pagado` | `mart.vw_margen` | Facturación |
| **Quincena de corte** | Periodo de facturación de Olímpica: del 26 al 10 y del 11 al 25. | `dim_fecha.quincena_corte` |  | Metadatos |

## Reglas de calidad

Se ejecutan al final de cada corrida con `gobierno.ejecutar_reglas(corrida)`. El resultado queda en `gobierno.resultado_calidad` (historial) y cada regla que falla abre un incidente en `gobierno.incidente`.

- **BLOQUEO:** si falla, la corrida termina `CON_DIFERENCIAS` y no se debe publicar el dato sin revisar.
- **CUARENTENA:** el problema está en filas concretas; se revisan y corrigen en la fuente.
- **ALERTA:** se informa; no detiene nada.

| Id | Dimensión | Qué verifica | Tabla | Severidad | Umbral % | Filas fallidas = | Dominio |
|---|---|---|---|---|---|---|---|
| UNI-01 | Unicidad | Un codigo_pedido aparece una sola vez | `fact_pedido` | BLOQUEO | 0 | `SELECT count(*) - count(DISTINCT codigo_pedido) FROM dw.fact_pedido` | Operación |
| UNI-02 | Unicidad | Un id_disponibilidad aparece una sola vez | `fact_turno` | BLOQUEO | 0 | `SELECT count(*) - count(DISTINCT id_disponibilidad) FROM dw.fact_turno` | Operación |
| INT-01 | Integridad | Pedidos con PDV no reconocido (miembro -1) | `fact_pedido` | ALERTA | 1 | `SELECT count(*) FROM dw.fact_pedido WHERE pdv_id = -1` | Operación |
| INT-02 | Integridad | Pagos con asociado no reconocido (miembro -1) | `fact_liquidacion` | ALERTA | 1 | `SELECT count(*) FROM dw.fact_liquidacion WHERE asociado_id = -1` | Liquidación |
| COM-01 | Completitud | Pedidos por demanda entregados sin valor a cobrar | `fact_pedido` | CUARENTENA | 0.5 | `SELECT count(*) FROM dw.fact_pedido WHERE NOT es_cancelado AND fuente = 'DEMANDA' AND valor_a_cobrar IS NULL` | Facturación |
| VAL-01 | Validez | Horas ejecutadas por turno entre 0 y 24 | `fact_turno` | CUARENTENA | 0 | `SELECT count(*) FROM dw.fact_turno WHERE horas_ejecutadas NOT BETWEEN 0 AND 24` | Operación |
| VAL-02 | Validez | Valores pagados no negativos | `fact_liquidacion` | CUARENTENA | 0 | `SELECT count(*) FROM dw.fact_liquidacion WHERE valor_pagado < 0` | Liquidación |
| VAL-03 | Validez | Valor total de horas del turno no negativo (los negativos del Excel se cargan vacíos) | `fact_turno` | ALERTA | 0 | `SELECT count(*) FROM stg.turno s JOIN raw.allocator r USING (lote_id, hoja, fila) WHERE util.num(r.datos->>'valor_final_total_horas') < 0` | Operación |
| COM-03 | Completitud | Meses con más de 5.000 pedidos de la app y ningún cancelado (exportación sin marcar cancelaciones) | `fact_pedido` | ALERTA | 0 | `SELECT count(*) FROM (SELECT d.anio, d.mes FROM dw.fact_pedido f JOIN dw.dim_fecha d USING (fecha_id) WHERE f.fuente = 'APP_WUALA' GROUP BY 1, 2 HAVING count(*) > 5000 AND count(*) FILTER (WHERE f.es_cancelado) = 0) x` | Operación |
| CON-03 | Consistencia | Periodo de facturación de más de 35 días (cruzar de mes es normal: corte 26-10 / 11-25 y semanas) | `fact_facturacion` | ALERTA | 0 | `SELECT count(*) FROM dw.fact_facturacion WHERE periodo_fin - periodo_inicio > 35` | Facturación |
| CON-01 | Consistencia | La entrega no ocurre antes de la salida a ruta | `fact_pedido` | CUARENTENA | 0 | `SELECT count(*) FROM dw.fact_pedido WHERE ts_fin_tracking < ts_inicio_tracking` | Operación |
| CON-02 | Consistencia | Horas diurnas + nocturnas = horas ejecutadas (±0,05) | `fact_turno` | ALERTA | 1 | `SELECT count(*) FROM dw.fact_turno WHERE coalesce(horas_diurnas,0) + coalesce(horas_nocturnas,0) > 0 AND abs(coalesce(horas_diurnas,0) + coalesce(horas_nocturnas,0) - horas_ejecutadas) > 0.05` | Operación |
| VIG-01 | Vigencia | Tarifas sin vigencias solapadas para la misma combinación | `dim_tarifa` | BLOQUEO | 0 | `SELECT count(*) FROM dw.dim_tarifa a JOIN dw.dim_tarifa b ON a.tarifa_id < b.tarifa_id AND a.cod_comercio = b.cod_comercio AND a.programa = b.programa AND a.servicio = b.servicio AND a.tipo_dia = b.tipo_dia AND a.jornada = b.jornada AND a.vigente_desde <= b.vigente_hasta AND b.vigente_desde <= a.vigente_hasta` | Comercial |
| CNC-01 | Conciliación | Periodos cuyo total cargado no cuadra con el Excel | `fact_liquidacion` | BLOQUEO | 0 | `SELECT count(*) FROM control.conciliacion WHERE tabla = 'fact_liquidacion' AND NOT dentro_umbral` | Liquidación |
| CNC-02 | Conciliación | Facturas cuyo total cargado no cuadra con su hoja de control (Total Factura, DETALLE, Consolidado) | `fact_facturacion` | ALERTA | 5 | `SELECT count(*) FROM control.conciliacion WHERE tabla = 'fact_facturacion' AND NOT dentro_umbral` | Facturación |
| INT-03 | Integridad | Valor facturado sin tienda reconocida (Olímpica factura varios conceptos por distrito) | `fact_facturacion` | ALERTA | 40 | `SELECT count(*) FROM dw.fact_facturacion WHERE pdv_id = -1` | Facturación |
| COM-02 | Completitud | Meses 2024 en adelante de un cliente con liquidación pero sin facturación | `fact_facturacion` | ALERTA | 0 | `SELECT count(*) FROM (SELECT DISTINCT left(d.quincena_corte, 7) m, l.cliente_id FROM dw.fact_liquidacion l JOIN dw.dim_fecha d USING (fecha_id) WHERE d.fecha >= '2024-01-01') x WHERE NOT EXISTS (SELECT 1 FROM dw.fact_facturacion f JOIN dw.dim_fecha d2 USING (fecha_id) WHERE f.cliente_id = x.cliente_id AND left(d2.quincena_corte, 7) = x.m)` | Facturación |
| INT-04 | Integridad | Tiendas de la matriz de proveedores que no existen en dim_pdv | `pdv_proveedor` | ALERTA | 5 | `SELECT count(*) FROM dw.pdv_proveedor x WHERE vigente_hasta IS NULL AND NOT EXISTS (SELECT 1 FROM dw.dim_pdv p WHERE p.codigo_pdv = x.codigo_pdv)` | Operación |
| OPO-01 | Oportunidad | Lotes recibidos más de 3 días después del cierre del periodo | `meta_lote` | ALERTA | 10 | `SELECT count(*) FROM dw.meta_lote WHERE recibido_en > periodo_hasta + interval '3 days'` | Metadatos |
| CTR-01 | Validez | Lotes rechazados por no cumplir su contrato | `meta_lote` | ALERTA | 5 | `SELECT count(*) FROM dw.meta_lote WHERE estado_carga = 'RECHAZADO'` | Metadatos |

## Roles y políticas de acceso

| Rol | Para quién | Ve clasificación | Aprueba | Revisión |
|---|---|---|---|---|
| `lector` | Consulta general: operación y conteos, sin valores de dinero ni datos personales. | INT | Dueño del dominio | Semestral |
| `analista` | Análisis y regresiones: todo menos datos personales. | INT,CONF | Dueño del dominio | Semestral |
| `datos_personales` | Nómina y cumplimiento legal: incluye cédula y nombre. | INT,CONF,PII | Responsable de datos + dueño de Liquidación | Trimestral |
| `etl_carga` | Usuario técnico del ETL: escribe en todas las capas. | INT,CONF,PII | Custodio técnico | Anual |
| `gobierno_admin` | Mantiene catálogo, contratos, reglas, mapeos e incidentes. | INT | Responsable de datos | Anual |

## Matriz de acceso por columna

Columnas que **no** son internas. Todo lo que no aparece aquí es visible para los tres roles de consulta.

| Tabla | Columna | Clasificación | lector | analista | datos_personales |
|---|---|---|---|---|---|
| `fact_pedido` | `valor_factura_cliente` | Confidencial | no | sí | sí |
| `fact_pedido` | `valor_garantia` | Confidencial | no | sí | sí |
| `fact_pedido` | `valor_pedido` | Confidencial | no | sí | sí |
| `fact_pedido` | `valor_alta_demanda` | Confidencial | no | sí | sí |
| `fact_pedido` | `valor_a_cobrar` | Confidencial | no | sí | sí |
| `fact_turno` | `valor_hora_aplicado` | Confidencial | no | sí | sí |
| `fact_turno` | `valor_total_horas` | Confidencial | no | sí | sí |
| `fact_liquidacion` | `valor_horas` | Confidencial | no | sí | sí |
| `fact_liquidacion` | `valor_pedidos` | Confidencial | no | sí | sí |
| `fact_liquidacion` | `valor_km_adicional` | Confidencial | no | sí | sí |
| `fact_liquidacion` | `valor_especiales` | Confidencial | no | sí | sí |
| `fact_liquidacion` | `valor_descuentos` | Confidencial | no | sí | sí |
| `fact_liquidacion` | `valor_pagado` | Confidencial | no | sí | sí |
| `fact_facturacion` | `valor_unitario` | Confidencial | no | sí | sí |
| `fact_facturacion` | `valor` | Confidencial | no | sí | sí |
| `dim_asociado` | `cedula_hash` | Confidencial | no | sí | sí |
| `dim_asociado` | `cedula` | Personal (restringida) | no | no | sí |
| `dim_asociado` | `nombre` | Personal (restringida) | no | no | sí |
| `dim_asociado` | `vinculo` | Confidencial | no | sí | sí |
| `dim_tarifa` | `valor_pedido` | Confidencial | no | sí | sí |
| `dim_tarifa` | `pedidos_garantizados_hora` | Confidencial | no | sí | sí |
| `dim_tarifa` | `valor_hora` | Confidencial | no | sí | sí |
| `dim_tarifa` | `valor_hora_nocturna` | Confidencial | no | sí | sí |
| `dim_tarifa` | `km_base` | Confidencial | no | sí | sí |
| `dim_tarifa` | `valor_km_adicional` | Confidencial | no | sí | sí |
| `dim_tarifa` | `minutos_espera` | Confidencial | no | sí | sí |
| `dim_tarifa` | `valor_quincena` | Confidencial | no | sí | sí |
| `dim_tarifa` | `horas_garantizadas_quincena` | Confidencial | no | sí | sí |
