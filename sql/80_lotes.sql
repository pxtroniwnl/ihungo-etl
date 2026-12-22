-- Paso 8: cierre de lotes. Periodo que cubre cada archivo, filas cargadas y rechazadas, linaje y conciliación.
SET search_path = dw;

DROP TABLE IF EXISTS pg_temp.cuenta;
CREATE TEMP TABLE cuenta AS
WITH f AS (
  SELECT lote_id, 'dw.fact_pedido'::text AS tabla, count(*) AS n FROM fact_pedido GROUP BY 1
  UNION ALL SELECT lote_id, 'dw.fact_turno', count(*) FROM fact_turno GROUP BY 1
  UNION ALL SELECT lote_id, 'dw.fact_liquidacion', count(*) FROM fact_liquidacion GROUP BY 1
  UNION ALL SELECT lote_id, 'dw.fact_facturacion', count(*) FROM fact_facturacion GROUP BY 1)
SELECT * FROM f;

DROP TABLE IF EXISTS pg_temp.periodo;
CREATE TEMP TABLE periodo AS
SELECT lote_id, min(fecha) AS desde, max(fecha) AS hasta FROM (
  SELECT lote_id, fecha FROM stg.liquidacion WHERE motivo IS NULL
  UNION ALL SELECT lote_id, fecha FROM stg.turno WHERE motivo IS NULL
  UNION ALL SELECT lote_id, fecha FROM stg.pedido WHERE motivo IS NULL
  UNION ALL SELECT lote_id, periodo_inicio FROM stg.facturacion WHERE motivo IS NULL
  UNION ALL SELECT lote_id, periodo_fin FROM stg.facturacion WHERE motivo IS NULL) q
GROUP BY lote_id;

UPDATE meta_lote l SET
  periodo_desde = p.desde, periodo_hasta = p.hasta,
  filas_cargadas = coalesce((SELECT sum(n) FROM cuenta c WHERE c.lote_id = l.lote_id), 0),
  filas_rechazadas = (SELECT count(*) FROM cuarentena.fila q WHERE q.lote_id = l.lote_id),
  cargado_en = now(),
  estado_carga = CASE WHEN l.estado_carga IN ('EXTRAIDO', 'OK') THEN 'OK' ELSE l.estado_carga END
FROM (SELECT lote_id FROM meta_lote WHERE estado_carga IN ('EXTRAIDO', 'OK')) x
LEFT JOIN periodo p USING (lote_id)
WHERE l.lote_id = x.lote_id;

-- Linaje de esta corrida: qué lote alimentó qué hecho y cuántas filas quedaron en cuarentena
INSERT INTO gobierno.linaje (corrida_id, lote_id, tabla_raw, tabla_destino, filas_insertadas, filas_cuarentena)
SELECT {{corrida_id}}, c.lote_id, 'stg', c.tabla, c.n,
       (SELECT count(*) FROM cuarentena.fila q WHERE q.lote_id = c.lote_id)
FROM cuenta c;

-- Lotes con demasiadas filas en cuarentena abren incidente (umbral en config: max_pct_cuarentena_lote)
INSERT INTO gobierno.incidente (corrida_id, lote_id, tipo, severidad, descripcion, dominio)
SELECT {{corrida_id}}, l.lote_id, 'CALIDAD', 'ALERTA',
       left(format('%s de %s filas (%s%%) quedaron en cuarentena en %s', l.filas_rechazadas, l.filas_recibidas,
              round(100.0 * l.filas_rechazadas / nullif(l.filas_recibidas, 0), 1), l.ubicacion), 500), 'Metadatos'
FROM meta_lote l
WHERE l.estado_carga = 'OK' AND l.filas_recibidas > 0
  AND 100.0 * l.filas_rechazadas / l.filas_recibidas > {{max_pct_cuarentena}}
  AND NOT EXISTS (SELECT 1 FROM gobierno.incidente i WHERE i.lote_id = l.lote_id AND i.tipo = 'CALIDAD' AND i.estado = 'ABIERTO');

-- Conciliación de pagos por archivo: total del Excel contra total que quedó en la base.
-- Total del Excel = sus propios subtotales por persona cuando los trae (formato 2024); si no, la suma de sus filas.
-- Total cargado = lo que quedó en fact_liquidacion de ese archivo + lo que otro archivo de mayor precedencia ya trae.
-- La diferencia es plata que se perdió en cuarentena o en la interpretación del archivo.
DELETE FROM control.conciliacion WHERE tabla = 'fact_liquidacion';
INSERT INTO control.conciliacion (corrida_id, lote_id, tabla, periodo, valor_excel, valor_cargado, dentro_umbral)
SELECT {{corrida_id}}, e.lote_id, 'fact_liquidacion', coalesce(e.periodos, 'SIN PERIODO'), e.total,
       coalesce(c.total, 0) + coalesce(d.total, 0),
       abs(coalesce(c.total, 0) + coalesce(d.total, 0) - e.total) <= greatest({{tolerancia_cop}}, abs(e.total) * {{tolerancia_pct}} / 100.0)
FROM (SELECT lote_id, left(string_agg(DISTINCT periodo_pago, ', ') FILTER (WHERE NOT es_subtotal), 30) AS periodos,
             coalesce(sum(valor_pagado) FILTER (WHERE es_subtotal), sum(coalesce(valor_pagado, 0))) AS total
      FROM stg.liquidacion GROUP BY 1) e
LEFT JOIN (SELECT lote_id, sum(coalesce(valor_pagado, 0)) AS total FROM fact_liquidacion GROUP BY 1) c USING (lote_id)
LEFT JOIN (SELECT lote_id, sum(coalesce(valor_pagado, 0)) AS total FROM pg_temp.liq WHERE rk > 1 GROUP BY 1) d USING (lote_id)
WHERE e.total <> 0;

-- Conciliación de facturación por archivo: total de su hoja de control contra lo cargado de ese archivo.
--   Olímpica: "Total Factura" contra el detalle por negocio (o Total Factura si el detalle no cuadró).
--   EASY TRACK: hoja DETALLE contra los pedidos de la hoja INFORMACIÓN.   Motos: Consolidado contra A facturar.
-- Solo archivos cuya factura quedó cargada (los descartados por versión están en control.duplicado).
DELETE FROM control.conciliacion WHERE tabla = 'fact_facturacion';
INSERT INTO control.conciliacion (corrida_id, lote_id, tabla, periodo, valor_excel, valor_cargado, dentro_umbral)
SELECT {{corrida_id}}, e.lote_id, 'fact_facturacion', e.periodo, e.total, coalesce(c.total, 0),
       abs(coalesce(c.total, 0) - e.total) <= greatest({{tolerancia_cop}}, abs(e.total) * {{tolerancia_pct}} / 100.0)
FROM (SELECT lote_id, left(min(tipo) || ' ' || min(periodo_inicio) || '/' || max(periodo_fin), 30) AS periodo, sum(valor) AS total
      FROM stg.facturacion
      WHERE (grupo = 'TF' AND (motivo IS NULL OR motivo = 'CONTROL')) OR (es_control AND motivo = 'CONTROL')
      GROUP BY 1) e
JOIN (SELECT lote_id, sum(valor) AS total FROM fact_facturacion GROUP BY 1) c USING (lote_id)
WHERE e.total <> 0;

RESET search_path;
