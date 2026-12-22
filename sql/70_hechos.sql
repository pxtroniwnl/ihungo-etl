-- Paso 7: hechos. Deduplicar por llave natural según la precedencia de fuentes, resolver dimensiones y cargar.
-- fact_pedido y fact_turno: upsert por llave natural (los id internos no cambian entre corridas).
-- fact_liquidacion: no tiene llave natural; se reconstruye con el lote ganador de cada (asociado, día, tienda, servicio).
SET search_path = dw;

-- ================================================================ fact_pedido
DROP TABLE IF EXISTS pg_temp.ped;
CREATE TEMP TABLE ped AS
SELECT s.*, row_number() OVER (PARTITION BY codigo_pedido ORDER BY prioridad DESC, recibido_en DESC, lote_id DESC, fila DESC) AS rn
FROM stg.pedido s WHERE motivo IS NULL;
CREATE INDEX ON ped (codigo_pedido);

DELETE FROM control.duplicado WHERE tabla = 'fact_pedido';
INSERT INTO control.duplicado (corrida_id, tabla, llave_natural, lote_ganador, lote_descartado, regla)
SELECT DISTINCT {{corrida_id}}, 'fact_pedido', p.codigo_pedido, g.lote_id, p.lote_id, 'precedencia de fuente, luego el más reciente'
FROM ped p JOIN ped g ON g.codigo_pedido = p.codigo_pedido AND g.rn = 1
WHERE p.rn > 1 AND p.lote_id <> g.lote_id;

INSERT INTO fact_pedido AS f (
  codigo_pedido, fecha_id, cliente_id, pdv_id, programa_id, servicio_id, asociado_id, asociado_alistador_id, tarifa_id, fuente,
  ts_creacion_cliente, ts_creacion_wuala, ts_inicio_picking, ts_fin_picking, ts_inicio_tracking, ts_fin_tracking, ts_promesa,
  minutos_totales, franja_programada, canal, tipo_orden, metodo_pago, km_recorridos, km_adicionales, cant_items, peso_kg,
  es_cancelado, es_transferido, es_alta_demanda, valor_factura_cliente, valor_garantia, valor_pedido, valor_alta_demanda, valor_a_cobrar,
  lote_id, sistema_origen, id_origen, hoja_origen, fila_origen, cargado_en, actualizado_en)
SELECT s.codigo_pedido, util.fecha_id(s.fecha), coalesce(c.cliente_id, -1), coalesce(p.pdv_id, -1), coalesce(pr.programa_id, -1),
       coalesce(sv.servicio_id, -1), coalesce(a.asociado_id, -1), al.asociado_id, -1, s.fuente,
       s.ts_creacion_cliente, s.ts_creacion_wuala, s.ts_inicio_picking, s.ts_fin_picking, s.ts_inicio_tracking, s.ts_fin_tracking, s.ts_promesa,
       util.acotar(s.minutos_totales, 1e6), s.franja_programada, s.canal, s.tipo_orden, s.metodo_pago,
       util.acotar(s.km_recorridos, 1e6), NULL, util.acotar(s.cant_items, 2e9)::int, util.acotar(s.peso_kg, 1e6),
       s.es_cancelado, s.es_transferido, s.es_alta_demanda,
       util.acotar(s.valor_factura_cliente, 1e12), util.acotar(s.valor_garantia, 1e10), util.acotar(s.valor_pedido, 1e10),
       util.acotar(s.valor_alta_demanda, 1e10), util.acotar(s.valor_a_cobrar, 1e10),
       s.lote_id, s.sistema_origen, s.codigo_pedido, left(s.hoja, 120), s.fila, now(), now()
FROM ped s
LEFT JOIN dim_cliente c ON c.cod_comercio = s.cliente
LEFT JOIN dim_pdv p ON p.codigo_pdv = s.codigo_pdv AND s.fecha >= p.vigente_desde AND s.fecha <= coalesce(p.vigente_hasta, '9999-12-31')
LEFT JOIN dim_programa pr ON pr.programa = s.programa
LEFT JOIN dim_servicio sv ON sv.servicio = s.servicio
LEFT JOIN dim_asociado a ON a.cedula_hash = s.cedula_hash
LEFT JOIN dim_asociado al ON al.cedula_hash = s.cedula_hash_alistador
WHERE s.rn = 1
ON CONFLICT (codigo_pedido) DO UPDATE SET
  fecha_id = EXCLUDED.fecha_id, cliente_id = EXCLUDED.cliente_id, pdv_id = EXCLUDED.pdv_id, programa_id = EXCLUDED.programa_id,
  servicio_id = EXCLUDED.servicio_id, asociado_id = EXCLUDED.asociado_id, asociado_alistador_id = EXCLUDED.asociado_alistador_id,
  fuente = EXCLUDED.fuente, ts_creacion_cliente = EXCLUDED.ts_creacion_cliente, ts_creacion_wuala = EXCLUDED.ts_creacion_wuala,
  ts_inicio_picking = EXCLUDED.ts_inicio_picking, ts_fin_picking = EXCLUDED.ts_fin_picking,
  ts_inicio_tracking = EXCLUDED.ts_inicio_tracking, ts_fin_tracking = EXCLUDED.ts_fin_tracking, ts_promesa = EXCLUDED.ts_promesa,
  minutos_totales = EXCLUDED.minutos_totales, franja_programada = EXCLUDED.franja_programada, canal = EXCLUDED.canal,
  tipo_orden = EXCLUDED.tipo_orden, metodo_pago = EXCLUDED.metodo_pago, km_recorridos = EXCLUDED.km_recorridos,
  cant_items = EXCLUDED.cant_items, peso_kg = EXCLUDED.peso_kg, es_cancelado = EXCLUDED.es_cancelado,
  es_transferido = EXCLUDED.es_transferido, es_alta_demanda = EXCLUDED.es_alta_demanda,
  valor_factura_cliente = EXCLUDED.valor_factura_cliente, valor_garantia = EXCLUDED.valor_garantia,
  valor_pedido = EXCLUDED.valor_pedido, valor_alta_demanda = EXCLUDED.valor_alta_demanda, valor_a_cobrar = EXCLUDED.valor_a_cobrar,
  lote_id = EXCLUDED.lote_id, sistema_origen = EXCLUDED.sistema_origen, hoja_origen = EXCLUDED.hoja_origen,
  fila_origen = EXCLUDED.fila_origen, actualizado_en = now()
WHERE (f.lote_id, f.fila_origen, f.pdv_id, f.asociado_id, f.cliente_id, f.programa_id)
      IS DISTINCT FROM (EXCLUDED.lote_id, EXCLUDED.fila_origen, EXCLUDED.pdv_id, EXCLUDED.asociado_id, EXCLUDED.cliente_id, EXCLUDED.programa_id);

-- Pedidos cuyo archivo fue reemplazado o retirado y ya no están en ninguna fuente vigente
DELETE FROM fact_pedido f WHERE NOT EXISTS (SELECT 1 FROM ped s WHERE s.codigo_pedido = f.codigo_pedido);

-- ================================================================ fact_turno
DROP TABLE IF EXISTS pg_temp.tur;
CREATE TEMP TABLE tur AS
SELECT s.*, row_number() OVER (PARTITION BY id_disponibilidad ORDER BY prioridad DESC, recibido_en DESC, lote_id DESC, fila DESC) AS rn
FROM stg.turno s WHERE motivo IS NULL;
CREATE INDEX ON tur (id_disponibilidad);

-- La versión ganadora a veces no trae horas reales y otra versión del mismo turno sí.
-- Se completan las horas y marcas reales con la mejor versión que las tenga (> 0: las validaciones diarias y
-- liquidadores semanales de 2024 traen 0, que no es dato); el resto de campos sigue siendo del ganador.
UPDATE tur t SET
  horas_ejecutadas = x.horas_ejecutadas,
  ts_inicio_real   = coalesce(t.ts_inicio_real, x.ts_inicio_real),
  ts_fin_real      = coalesce(t.ts_fin_real, x.ts_fin_real),
  horas_diurnas    = coalesce(t.horas_diurnas, x.horas_diurnas),
  horas_nocturnas  = coalesce(t.horas_nocturnas, x.horas_nocturnas),
  horas_de_mas     = coalesce(t.horas_de_mas, x.horas_de_mas),
  valor_total_horas = coalesce(t.valor_total_horas, x.valor_total_horas)
FROM (SELECT DISTINCT ON (id_disponibilidad) id_disponibilidad, horas_ejecutadas, ts_inicio_real, ts_fin_real,
             horas_diurnas, horas_nocturnas, horas_de_mas, valor_total_horas
      FROM tur WHERE rn > 1 AND horas_ejecutadas > 0
      ORDER BY id_disponibilidad, rn) x
WHERE t.rn = 1 AND coalesce(t.horas_ejecutadas, 0) = 0 AND t.id_disponibilidad = x.id_disponibilidad;

DELETE FROM control.duplicado WHERE tabla = 'fact_turno';
INSERT INTO control.duplicado (corrida_id, tabla, llave_natural, lote_ganador, lote_descartado, regla)
SELECT DISTINCT {{corrida_id}}, 'fact_turno', t.id_disponibilidad::text, g.lote_id, t.lote_id, 'el que trae valor final de horas, luego el más reciente'
FROM tur t JOIN tur g ON g.id_disponibilidad = t.id_disponibilidad AND g.rn = 1
WHERE t.rn > 1 AND t.lote_id <> g.lote_id;

INSERT INTO fact_turno AS f (
  id_disponibilidad, fecha_id, cliente_id, pdv_id, programa_id, servicio_id, asociado_id, tarifa_id, tipo_disponibilidad, estado,
  ts_inicio_programado, ts_fin_programado, ts_inicio_real, ts_fin_real, horas_programadas, horas_ejecutadas, horas_diurnas,
  horas_nocturnas, horas_de_mas, valor_hora_aplicado, valor_total_horas,
  lote_id, sistema_origen, id_origen, hoja_origen, fila_origen, cargado_en, actualizado_en)
SELECT s.id_disponibilidad, util.fecha_id(s.fecha), coalesce(c.cliente_id, -1), coalesce(p.pdv_id, -1), coalesce(pr.programa_id, -1),
       coalesce(sv.servicio_id, -1), coalesce(a.asociado_id, -1), -1, s.tipo_disponibilidad, s.estado,
       s.ts_inicio_programado, s.ts_fin_programado, s.ts_inicio_real, s.ts_fin_real,
       util.acotar(s.horas_programadas, 1e4), util.acotar(s.horas_ejecutadas, 1e4), util.acotar(s.horas_diurnas, 1e4),
       util.acotar(s.horas_nocturnas, 1e4), util.acotar(s.horas_de_mas, 1e4),
       util.acotar(s.valor_total_horas / nullif(s.horas_ejecutadas, 0), 1e10), util.acotar(s.valor_total_horas, 1e12),
       s.lote_id, s.sistema_origen, s.id_disponibilidad::text, left(s.hoja, 120), s.fila, now(), now()
FROM tur s
LEFT JOIN dim_cliente c ON c.cod_comercio = s.cliente
LEFT JOIN dim_pdv p ON p.codigo_pdv = s.codigo_pdv AND s.fecha >= p.vigente_desde AND s.fecha <= coalesce(p.vigente_hasta, '9999-12-31')
LEFT JOIN dim_programa pr ON pr.programa = s.programa
LEFT JOIN dim_servicio sv ON sv.servicio = s.servicio
LEFT JOIN dim_asociado a ON a.cedula_hash = s.cedula_hash
WHERE s.rn = 1
ON CONFLICT (id_disponibilidad) DO UPDATE SET
  fecha_id = EXCLUDED.fecha_id, cliente_id = EXCLUDED.cliente_id, pdv_id = EXCLUDED.pdv_id, programa_id = EXCLUDED.programa_id,
  servicio_id = EXCLUDED.servicio_id, asociado_id = EXCLUDED.asociado_id, tipo_disponibilidad = EXCLUDED.tipo_disponibilidad,
  estado = EXCLUDED.estado, ts_inicio_programado = EXCLUDED.ts_inicio_programado, ts_fin_programado = EXCLUDED.ts_fin_programado,
  ts_inicio_real = EXCLUDED.ts_inicio_real, ts_fin_real = EXCLUDED.ts_fin_real, horas_programadas = EXCLUDED.horas_programadas,
  horas_ejecutadas = EXCLUDED.horas_ejecutadas, horas_diurnas = EXCLUDED.horas_diurnas, horas_nocturnas = EXCLUDED.horas_nocturnas,
  horas_de_mas = EXCLUDED.horas_de_mas, valor_hora_aplicado = EXCLUDED.valor_hora_aplicado, valor_total_horas = EXCLUDED.valor_total_horas,
  lote_id = EXCLUDED.lote_id, sistema_origen = EXCLUDED.sistema_origen, hoja_origen = EXCLUDED.hoja_origen,
  fila_origen = EXCLUDED.fila_origen, actualizado_en = now()
WHERE (f.lote_id, f.fila_origen, f.pdv_id, f.asociado_id, f.cliente_id, f.programa_id, f.horas_ejecutadas, f.valor_total_horas)
      IS DISTINCT FROM (EXCLUDED.lote_id, EXCLUDED.fila_origen, EXCLUDED.pdv_id, EXCLUDED.asociado_id, EXCLUDED.cliente_id,
                        EXCLUDED.programa_id, EXCLUDED.horas_ejecutadas, EXCLUDED.valor_total_horas);

DELETE FROM fact_turno f WHERE NOT EXISTS (SELECT 1 FROM tur s WHERE s.id_disponibilidad = f.id_disponibilidad);

-- ================================================================ fact_liquidacion
DROP TABLE IF EXISTS pg_temp.liq;
CREATE TEMP TABLE liq AS
SELECT s.*, rank() OVER (PARTITION BY cedula_hash, fecha, coalesce(codigo_pdv, ''), servicio
                         ORDER BY prioridad DESC, recibido_en DESC, lote_id DESC) AS rk
FROM stg.liquidacion s WHERE motivo IS NULL;

DELETE FROM control.duplicado WHERE tabla = 'fact_liquidacion';
INSERT INTO control.duplicado (corrida_id, tabla, llave_natural, lote_ganador, lote_descartado, regla)
SELECT DISTINCT {{corrida_id}}, 'fact_liquidacion',
       left(l.cedula_hash, 16) || '|' || l.fecha || '|' || coalesce(l.codigo_pdv, '') || '|' || l.servicio, g.lote_id, l.lote_id,
       'VALIDACION > PAGO > CORRECCION > LIQUIDADOR, luego el más reciente'
FROM liq l JOIN liq g ON g.rk = 1 AND g.cedula_hash = l.cedula_hash AND g.fecha = l.fecha
  AND coalesce(g.codigo_pdv, '') = coalesce(l.codigo_pdv, '') AND g.servicio = l.servicio
WHERE l.rk > 1;

DELETE FROM fact_liquidacion;
INSERT INTO fact_liquidacion (
  fecha_id, cliente_id, pdv_id, programa_id, servicio_id, asociado_id, tarifa_id, periodo_pago, horas, cant_pedidos,
  km_adicionales, valor_horas, valor_pedidos, valor_km_adicional, valor_especiales, valor_descuentos, definicion, valor_pagado,
  lote_id, sistema_origen, id_origen, hoja_origen, fila_origen, cargado_en, actualizado_en)
SELECT util.fecha_id(s.fecha), coalesce(c.cliente_id, -1), coalesce(p.pdv_id, -1), coalesce(pr.programa_id, -1),
       coalesce(sv.servicio_id, -1), coalesce(a.asociado_id, -1), -1, left(s.periodo_pago, 20),
       util.acotar(s.horas, 1e4), util.acotar(s.cant_pedidos, 2e9)::int, NULL,
       util.acotar(s.valor_horas, 1e12), util.acotar(s.valor_pedidos, 1e12), NULL, util.acotar(s.valor_especiales, 1e12), NULL,
       left(s.definicion, 15), util.acotar(s.valor_pagado, 1e12),
       s.lote_id, s.sistema_origen, left(s.lote_id || ':' || s.hoja || ':' || s.fila, 80), left(s.hoja, 120), s.fila, now(), now()
FROM liq s
LEFT JOIN dim_cliente c ON c.cod_comercio = s.cliente
LEFT JOIN dim_pdv p ON p.codigo_pdv = s.codigo_pdv AND s.fecha >= p.vigente_desde AND s.fecha <= coalesce(p.vigente_hasta, '9999-12-31')
LEFT JOIN dim_programa pr ON pr.programa = s.programa
LEFT JOIN dim_servicio sv ON sv.servicio = s.servicio
LEFT JOIN dim_asociado a ON a.cedula_hash = s.cedula_hash
WHERE s.rk = 1;

-- ================================================================ fact_facturacion
-- stg.facturacion ya trae resueltas las versiones (control.duplicado) y los controles; se carga lo que quedó sin motivo.
-- Fecha = último día del periodo cobrado (así la quincena de corte de dim_fecha es la de la factura).
-- Tienda: por código (como en los demás hechos) y, si no trae número, por nombre exacto de la tienda.
DELETE FROM fact_facturacion;
INSERT INTO fact_facturacion (
  fecha_id, cliente_id, pdv_id, programa_id, servicio_id, tarifa_id, periodo_inicio, periodo_fin, concepto, unidad,
  cantidad, valor_unitario, valor, dias_ejecutados, dias_festivos,
  lote_id, sistema_origen, id_origen, hoja_origen, fila_origen, cargado_en, actualizado_en)
SELECT util.fecha_id(s.periodo_fin), coalesce(c.cliente_id, -1), coalesce(p.pdv_id, pn.pdv_id, -1), coalesce(pr.programa_id, -1),
       coalesce(sv.servicio_id, -1), -1, s.periodo_inicio, s.periodo_fin, left(s.tipo, 30), left(s.unidad, 10),
       util.acotar(s.cantidad, 1e10), util.acotar(s.valor_unitario, 1e10), util.acotar(s.valor, 1e12),
       util.acotar(s.dias, 32000)::smallint, NULL,
       s.lote_id, s.sistema_origen, left(s.lote_id || ':' || s.hoja || ':' || s.fila, 80), left(s.hoja, 120), s.fila, now(), now()
FROM stg.facturacion s
LEFT JOIN dim_cliente c ON c.cod_comercio = s.cliente
LEFT JOIN dim_pdv p ON p.codigo_pdv = s.codigo_pdv AND s.periodo_fin >= p.vigente_desde
                   AND s.periodo_fin <= coalesce(p.vigente_hasta, '9999-12-31') AND p.pdv_id <> -1
LEFT JOIN LATERAL (SELECT x.pdv_id FROM dim_pdv x
                   WHERE p.pdv_id IS NULL AND s.pdv_texto IS NOT NULL AND util.limpio(x.tienda) = s.pdv_texto
                   ORDER BY x.pdv_id LIMIT 1) pn ON true
LEFT JOIN dim_programa pr ON pr.programa = s.programa
LEFT JOIN dim_servicio sv ON sv.servicio = s.servicio
WHERE s.motivo IS NULL AND util.fecha_id(s.periodo_fin) IN (SELECT fecha_id FROM dim_fecha);

-- ================================================================ tiendas huérfanas
-- Códigos que ya no salen de ninguna fuente ni los usa ningún hecho (p. ej. los SV- que eran tiendas Olímpica
-- mal clasificadas por la carpeta, corregido el 18-dic-2026). Se borran para que no aparezcan en filtros.
DELETE FROM dim_pdv d
WHERE d.pdv_id <> -1
  AND NOT EXISTS (SELECT 1 FROM stg.pdv s WHERE s.codigo_pdv = d.codigo_pdv)
  AND NOT EXISTS (SELECT 1 FROM pdv_proveedor x WHERE x.codigo_pdv = d.codigo_pdv)
  AND NOT EXISTS (SELECT 1 FROM map_codigo_fuente m WHERE m.entidad = 'PDV' AND m.id_interno = d.pdv_id)
  AND NOT EXISTS (SELECT 1 FROM fact_pedido f WHERE f.pdv_id = d.pdv_id)
  AND NOT EXISTS (SELECT 1 FROM fact_turno f WHERE f.pdv_id = d.pdv_id)
  AND NOT EXISTS (SELECT 1 FROM fact_liquidacion f WHERE f.pdv_id = d.pdv_id)
  AND NOT EXISTS (SELECT 1 FROM fact_facturacion f WHERE f.pdv_id = d.pdv_id);

RESET search_path;
