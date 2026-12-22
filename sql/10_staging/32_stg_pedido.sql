-- Paso 3: pedidos (exportación de Wuala con "Codigo pedido" e informe Explat/App.Wuala con "Codigo")
DROP TABLE IF EXISTS stg.pedido;
CREATE TABLE stg.pedido AS
WITH w AS (
  SELECT r.lote_id, r.hoja, r.fila, 'raw.pedidos_wuala'::text AS tabla_raw, r.datos AS d, l.ubicacion, l.recibido_en, l.sistema_origen,
         coalesce(p.prioridad, 0) + 10 AS prioridad,
         -- "fin tracking" viene dos veces: una es la fecha y otra la hora
         CASE WHEN util.fecha(r.datos->>'fin_tracking') IS NOT NULL THEN r.datos->>'fin_tracking' ELSE r.datos->>'fin_tracking_2' END AS fin_f,
         CASE WHEN util.fecha(r.datos->>'fin_tracking') IS NULL THEN r.datos->>'fin_tracking' ELSE r.datos->>'fin_tracking_2' END AS fin_h
  FROM raw.pedidos_wuala r
  JOIN dw.meta_lote l ON l.lote_id = r.lote_id AND l.estado_carga NOT IN ('REEMPLAZADO', 'RECHAZADO')
  LEFT JOIN control.lote_prioridad p ON p.lote_id = r.lote_id
), e AS (
  SELECT r.lote_id, r.hoja, r.fila, 'raw.pedidos_explat'::text AS tabla_raw, r.datos AS d, l.ubicacion, l.recibido_en, l.sistema_origen,
         coalesce(p.prioridad, 0) AS prioridad
  FROM raw.pedidos_explat r
  JOIN dw.meta_lote l ON l.lote_id = r.lote_id AND l.estado_carga NOT IN ('REEMPLAZADO', 'RECHAZADO')
  LEFT JOIN control.lote_prioridad p ON p.lote_id = r.lote_id
  WHERE util.limpio(r.datos->>'tipo_de_orden') IS DISTINCT FROM 'DISPONIBILIDAD'   -- esas filas son turnos, no pedidos
), j AS (
  -- Lotes JSON que llegan por contrato (contracts/pedidos_wuala.v1.json). Códigos externos se traducen con map_codigo_fuente.
  SELECT r.lote_id, r.hoja, r.fila, 'raw.json_pedidos_wuala'::text AS tabla_raw, r.datos AS d, l.recibido_en, l.sistema_origen,
         coalesce(p.prioridad, 0) AS prioridad,
         util.cliente(r.datos->>'cod_comercio', NULL) AS cliente,
         (SELECT pd.codigo_pdv FROM dw.map_codigo_fuente m JOIN dw.dim_pdv pd ON pd.pdv_id = m.id_interno
           WHERE m.entidad = 'PDV' AND m.sistema_origen = l.sistema_origen AND m.codigo_externo = r.datos->>'codigo_pdv'
             AND m.vigente_hasta IS NULL LIMIT 1) AS pdv_mapeado,
         (SELECT a.cedula_hash FROM dw.map_codigo_fuente m JOIN dw.dim_asociado a ON a.asociado_id = m.id_interno
           WHERE m.entidad = 'ASOCIADO' AND m.sistema_origen = l.sistema_origen AND m.codigo_externo = r.datos->>'id_domiciliario'
             AND m.vigente_hasta IS NULL LIMIT 1) AS cedula_hash
  FROM raw.json_pedidos_wuala r
  JOIN dw.meta_lote l ON l.lote_id = r.lote_id AND l.estado_carga NOT IN ('REEMPLAZADO', 'RECHAZADO')
  LEFT JOIN control.lote_prioridad p ON p.lote_id = r.lote_id
)
SELECT w.lote_id, w.hoja, w.fila, w.tabla_raw,
       upper(trim(regexp_replace(d->>'codigo_pedido', '\.0$', ''))) AS codigo_pedido,
       CASE WHEN d ? 'pedido_demanda' OR d ? 'valor_a_cobrar' THEN 'DEMANDA' ELSE 'APP_WUALA' END AS fuente,
       util.cliente(d->>'comercio', w.ubicacion, d->>'nombre_tienda') AS cliente,
       -- el nombre manda cuando es una tienda sin número conocida (TIENDA NOT FOOD, EXPODRINKS)
       util.clave_pdv(util.cliente(d->>'comercio', w.ubicacion, d->>'nombre_tienda'),
                      CASE WHEN util.pdv_por_nombre(d->>'nombre_tienda') IS NOT NULL THEN d->>'nombre_tienda'
                           ELSE coalesce(d->>'codigo_pdv', d->>'nombre_tienda') END) AS codigo_pdv,
       util.limpio(d->>'nombre_tienda') AS pdv_texto, util.limpio(d->>'nombre_ciudad') AS ciudad,
       util.programa(w.ubicacion, d->>'nombre_tienda') AS programa,
       CASE WHEN util.limpio(w.ubicacion) ~ 'CARRO' THEN 'CARRO' ELSE 'MOTO' END AS servicio,
       util.cedula(d->>'identificacion_motorizado') AS cedula, util.hash_cedula(d->>'identificacion_motorizado') AS cedula_hash,
       util.limpio(d->>'motorizado') AS nombre,
       util.cedula(d->>'identificacion_alistador') AS cedula_alistador, util.hash_cedula(d->>'identificacion_alistador') AS cedula_hash_alistador,
       util.limpio(d->>'alistador') AS nombre_alistador,
       util.momento(d->>'fecha_creacion_olimpica', d->>'hora_creacion_olimpica') AS ts_creacion_cliente,
       util.momento(d->>'fecha_creacion_wuala', d->>'hora_creacion_wuala') AS ts_creacion_wuala,
       util.momento(d->>'fecha_inicio_picking', d->>'hora_inicio_picking') AS ts_inicio_picking,
       util.momento(d->>'fecha_fin_picking', d->>'hora_fin_picking') AS ts_fin_picking,
       util.momento(d->>'fecha_inicio_tracking', d->>'hora_inicio_tracking') AS ts_inicio_tracking,
       coalesce(util.momento(w.fin_f, w.fin_h), util.momento(d->>'fecha_fin_pedido', d->>'hora_fin_pedido')) AS ts_fin_tracking,
       util.momento(d->>'fecha_programada_de_entrega', d->>'franaja_programada_de_entrega')
         + make_interval(secs => coalesce(util.horas(d->>'tiempo_promesa_de_entrega'), 0) * 3600) AS ts_promesa,
       round(coalesce(util.horas(d->>'tiempo_total_real_de_pedido'), util.horas(d->>'tiempo_total_pedido')) * 60, 2) AS minutos_totales,
       left(d->>'franaja_programada_de_entrega', 15) AS franja_programada,
       left(util.limpio(d->>'canal'), 30) AS canal, left(d->>'tipo_de_orden', 40) AS tipo_orden,
       left(util.limpio(d->>'metodo_de_pago'), 20) AS metodo_pago,
       coalesce(util.num(d->>'total_km'), util.num(d->>'kilometros_recorridos')) AS km_recorridos,
       util.num(d->>'cantidad_de_items') AS cant_items, util.num(d->>'peso_del_pedido') AS peso_kg,
       coalesce(util.si(d->>'pedido_cancelado'), false) AS es_cancelado,
       coalesce(util.si(d->>'pedido_tranferido'), false) AS es_transferido,
       coalesce(util.si(d->>'alta_demanda'), util.num(d->>'valor_alta_demanda') > 0, false) AS es_alta_demanda,
       util.num(d->>'valor_factura') AS valor_factura_cliente, util.num(d->>'garantia') AS valor_garantia,
       util.num(d->>'valor_pedido') AS valor_pedido, util.num(d->>'valor_alta_demanda') AS valor_alta_demanda,
       util.num(d->>'valor_a_cobrar') AS valor_a_cobrar,
       coalesce(util.fecha(d->>'fecha_pedido'), util.fecha(d->>'fecha_fin_pedido'), util.fecha(d->>'fecha_creacion_wuala')) AS fecha,
       w.prioridad, w.recibido_en, w.sistema_origen
FROM w
UNION ALL
SELECT e.lote_id, e.hoja, e.fila, e.tabla_raw,
       upper(trim(regexp_replace(d->>'codigo', '\.0$', ''))),
       'APP_WUALA',
       util.cliente(d->>'comercio', e.ubicacion, d->>'punto_de_despacho'),
       util.clave_pdv(util.cliente(d->>'comercio', e.ubicacion, d->>'punto_de_despacho'), d->>'punto_de_despacho'),
       util.limpio(d->>'punto_de_despacho'), util.limpio(d->>'ciudad_tienda'),
       util.programa(e.ubicacion, d->>'punto_de_despacho'),
       util.servicio(coalesce(d->>'vehiculo', d->>'cargo')),
       util.cedula(d->>'identificacion'), util.hash_cedula(d->>'identificacion'),
       util.limpio(concat_ws(' ', d->>'nombre', d->>'apellidos')),
       NULL, NULL, NULL,
       NULL, util.momento(d->>'fecha_de_inicio', NULL), NULL, NULL,
       util.momento(d->>'fecha_de_inicio', NULL), util.momento(d->>'fecha_de_fin', NULL), NULL,
       round(extract(epoch FROM util.momento(d->>'fecha_de_fin', NULL) - util.momento(d->>'fecha_de_inicio', NULL))::numeric / 60, 2),
       NULL, NULL, left(d->>'tipo_de_orden', 40), left(util.limpio(d->>'pago'), 20),
       NULL, NULL, NULL,
       coalesce(util.si(d->>'cancelado'), false), false, false,
       NULL, NULL, NULL, NULL, NULL,
       coalesce(util.fecha(d->>'fecha_de_fin'), util.fecha(d->>'fecha_de_inicio')),
       e.prioridad, e.recibido_en, e.sistema_origen
FROM e
UNION ALL
SELECT j.lote_id, j.hoja, j.fila, j.tabla_raw,
       upper(trim(d->>'codigo_pedido')), 'API', j.cliente,
       coalesce(j.pdv_mapeado, util.clave_pdv(j.cliente, d->>'codigo_pdv')), util.limpio(d->>'nombre_tienda'),
       util.limpio(d->>'ciudad'), util.programa(NULL, d->>'nombre_tienda'),
       coalesce(d->>'servicio', 'MOTO'),
       -- contrato 1.1.0: la plataforma de liquidación manda la cédula seudonimizada (mismo HMAC que util.hash_cedula)
       NULL, coalesce(j.cedula_hash, d->>'cedula_hash_domiciliario'), NULL, NULL, d->>'cedula_hash_alistador', NULL,
       NULL, (d->>'creado_en')::timestamptz AT TIME ZONE 'America/Bogota',
       (d->>'inicio_picking')::timestamptz AT TIME ZONE 'America/Bogota', (d->>'fin_picking')::timestamptz AT TIME ZONE 'America/Bogota',
       (d->>'inicio_tracking')::timestamptz AT TIME ZONE 'America/Bogota', (d->>'entregado_en')::timestamptz AT TIME ZONE 'America/Bogota',
       (d->>'promesa_en')::timestamptz AT TIME ZONE 'America/Bogota',
       round(extract(epoch FROM (d->>'entregado_en')::timestamptz - (d->>'creado_en')::timestamptz)::numeric / 60, 2),
       NULL, NULL, NULL, left(d->>'metodo_pago', 20),
       (d->>'km_recorridos')::numeric, (d->>'cant_items')::numeric, NULL,
       d->>'estado' = 'CANCELADO', false, false,
       NULL, NULL, NULL, NULL, (d->>'valor_a_cobrar')::numeric,
       ((d->>'creado_en')::timestamptz AT TIME ZONE 'America/Bogota')::date,
       j.prioridad, j.recibido_en, j.sistema_origen
FROM j;
CREATE INDEX ON stg.pedido (codigo_pedido);
