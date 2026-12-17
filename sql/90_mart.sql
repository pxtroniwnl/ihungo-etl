-- Paso 9: capa de consumo (mart). Vistas listas para tableros y regresiones. Sin datos personales:
-- las vistas se ejecutan con permisos de su dueño, así que nunca exponen cédula ni nombre.
CREATE OR REPLACE VIEW mart.vw_pedidos AS
SELECT f.pedido_id, f.codigo_pedido, d.fecha, d.anio, d.mes, d.quincena_corte, d.dia_semana, d.tipo_dia,
       c.cod_comercio AS cliente, p.codigo_pdv, p.tienda, p.formato, p.ciudad, p.regional, pr.programa, s.servicio,
       f.asociado_id, f.fuente, f.canal, f.tipo_orden, f.metodo_pago,
       f.ts_creacion_wuala, f.ts_inicio_tracking, f.ts_fin_tracking, f.minutos_totales, f.km_recorridos, f.cant_items,
       f.es_cancelado, f.es_transferido, f.es_alta_demanda, f.valor_pedido, f.valor_alta_demanda, f.valor_a_cobrar
FROM dw.fact_pedido f
JOIN dw.dim_fecha d USING (fecha_id) JOIN dw.dim_cliente c USING (cliente_id) JOIN dw.dim_pdv p USING (pdv_id)
JOIN dw.dim_programa pr USING (programa_id) JOIN dw.dim_servicio s USING (servicio_id);
COMMENT ON VIEW mart.vw_pedidos IS 'Un pedido por fila con sus descripciones (cliente, tienda, programa, fecha). Sin datos personales.';

CREATE OR REPLACE VIEW mart.vw_turnos AS
SELECT f.turno_id, f.id_disponibilidad, d.fecha, d.quincena_corte, d.dia_semana, d.tipo_dia,
       c.cod_comercio AS cliente, p.codigo_pdv, p.tienda, p.ciudad, p.regional, pr.programa, s.servicio, f.asociado_id,
       f.tipo_disponibilidad, f.estado, f.ts_inicio_programado, f.ts_fin_programado, f.ts_inicio_real, f.ts_fin_real,
       f.horas_programadas, f.horas_ejecutadas, f.horas_diurnas, f.horas_nocturnas, f.horas_de_mas, f.valor_total_horas
FROM dw.fact_turno f
JOIN dw.dim_fecha d USING (fecha_id) JOIN dw.dim_cliente c USING (cliente_id) JOIN dw.dim_pdv p USING (pdv_id)
JOIN dw.dim_programa pr USING (programa_id) JOIN dw.dim_servicio s USING (servicio_id);
COMMENT ON VIEW mart.vw_turnos IS 'Un turno del Allocator por fila, con horas programadas y ejecutadas. Sin datos personales.';

CREATE OR REPLACE VIEW mart.vw_liquidacion AS
SELECT f.liquidacion_id, d.fecha, f.periodo_pago, d.tipo_dia, c.cod_comercio AS cliente, p.codigo_pdv, p.tienda, p.ciudad,
       pr.programa, s.servicio, f.asociado_id, f.horas, f.cant_pedidos, f.valor_horas, f.valor_pedidos, f.valor_especiales,
       f.definicion, f.valor_pagado
FROM dw.fact_liquidacion f
JOIN dw.dim_fecha d USING (fecha_id) JOIN dw.dim_cliente c USING (cliente_id) JOIN dw.dim_pdv p USING (pdv_id)
JOIN dw.dim_programa pr USING (programa_id) JOIN dw.dim_servicio s USING (servicio_id);
COMMENT ON VIEW mart.vw_liquidacion IS 'Lo pagado a cada asociado por día y tienda (asociado seudonimizado).';

-- Base para regresiones: una fila por tienda y día con demanda, capacidad y costo
CREATE OR REPLACE VIEW mart.vw_base_regresion AS
WITH ped AS (
  SELECT fecha_id, pdv_id, count(*) FILTER (WHERE NOT es_cancelado) AS pedidos, count(*) FILTER (WHERE es_cancelado) AS cancelados,
         avg(minutos_totales) FILTER (WHERE NOT es_cancelado) AS minutos_promedio, avg(km_recorridos) AS km_promedio,
         sum(valor_a_cobrar) AS valor_cobrado
  FROM dw.fact_pedido GROUP BY 1, 2),
tur AS (
  SELECT fecha_id, pdv_id, count(*) AS turnos, count(DISTINCT asociado_id) AS asociados_turno,
         sum(horas_programadas) AS horas_programadas, sum(horas_ejecutadas) AS horas_ejecutadas
  FROM dw.fact_turno GROUP BY 1, 2),
liq AS (
  SELECT fecha_id, pdv_id, count(DISTINCT asociado_id) AS asociados_pagados, sum(horas) AS horas_pagadas,
         sum(valor_pagado) AS valor_pagado
  FROM dw.fact_liquidacion GROUP BY 1, 2)
SELECT d.fecha, d.anio, d.mes, d.dia_semana, d.quincena_corte, d.tipo_dia, d.es_festivo,
       p.codigo_pdv, p.tienda, p.formato, p.ciudad, p.regional, p.es_virtual,
       coalesce(ped.pedidos, 0) AS pedidos, coalesce(ped.cancelados, 0) AS cancelados, ped.minutos_promedio, ped.km_promedio,
       coalesce(tur.turnos, 0) AS turnos, coalesce(tur.asociados_turno, 0) AS asociados_turno,
       tur.horas_programadas, tur.horas_ejecutadas, liq.asociados_pagados, liq.horas_pagadas, liq.valor_pagado, ped.valor_cobrado,
       round(ped.pedidos / nullif(coalesce(tur.horas_ejecutadas, liq.horas_pagadas), 0), 3) AS pedidos_por_hora,
       round(liq.valor_pagado / nullif(ped.pedidos, 0), 0) AS costo_por_pedido
FROM (SELECT fecha_id, pdv_id FROM ped UNION SELECT fecha_id, pdv_id FROM tur UNION SELECT fecha_id, pdv_id FROM liq) k
JOIN dw.dim_fecha d USING (fecha_id) JOIN dw.dim_pdv p USING (pdv_id)
LEFT JOIN ped USING (fecha_id, pdv_id) LEFT JOIN tur USING (fecha_id, pdv_id) LEFT JOIN liq USING (fecha_id, pdv_id);
COMMENT ON VIEW mart.vw_base_regresion IS 'Una fila por tienda y día: pedidos, turnos, horas y pago. Punto de partida para regresiones de demanda y costo.';

CREATE OR REPLACE VIEW mart.vw_kpi_pdv_quincena AS
SELECT quincena_corte, codigo_pdv, tienda, ciudad, regional,
       sum(pedidos) AS pedidos, sum(cancelados) AS cancelados, sum(horas_ejecutadas) AS horas_ejecutadas,
       sum(horas_pagadas) AS horas_pagadas, sum(valor_pagado) AS valor_pagado, sum(valor_cobrado) AS valor_cobrado,
       round(sum(pedidos) / nullif(sum(coalesce(horas_ejecutadas, horas_pagadas)), 0), 3) AS pedidos_por_hora,
       round(sum(valor_pagado) / nullif(sum(pedidos), 0), 0) AS costo_por_pedido
FROM mart.vw_base_regresion
GROUP BY 1, 2, 3, 4, 5;
COMMENT ON VIEW mart.vw_kpi_pdv_quincena IS 'Indicadores por tienda y quincena de corte (26-10 / 11-25).';

CREATE OR REPLACE VIEW mart.vw_margen AS
WITH cobro AS (
  SELECT d.quincena_corte, f.cliente_id, sum(f.valor) AS facturado FROM dw.fact_facturacion f JOIN dw.dim_fecha d USING (fecha_id) GROUP BY 1, 2
  UNION ALL
  SELECT d.quincena_corte, f.cliente_id, sum(f.valor_a_cobrar) FROM dw.fact_pedido f JOIN dw.dim_fecha d USING (fecha_id)
  WHERE NOT EXISTS (SELECT 1 FROM dw.fact_facturacion) GROUP BY 1, 2),
pago AS (
  SELECT d.quincena_corte, f.cliente_id, sum(f.valor_pagado) AS pagado FROM dw.fact_liquidacion f JOIN dw.dim_fecha d USING (fecha_id) GROUP BY 1, 2)
SELECT quincena_corte, c.cod_comercio AS cliente, sum(cobro.facturado) AS facturado, sum(pago.pagado) AS pagado,
       sum(cobro.facturado) - sum(pago.pagado) AS margen
FROM cobro FULL JOIN pago USING (quincena_corte, cliente_id) JOIN dw.dim_cliente c USING (cliente_id)
GROUP BY 1, 2;
COMMENT ON VIEW mart.vw_margen IS 'Cobrado al cliente contra pagado a asociados por quincena. Mientras no se cargue fact_facturacion usa valor_a_cobrar de los pedidos.';

GRANT SELECT ON ALL TABLES IN SCHEMA mart TO analista, datos_personales;
