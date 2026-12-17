-- Paso 3: liquidación tipada (todas las variantes de archivo a un solo formato)
DROP TABLE IF EXISTS stg.liquidacion;
CREATE TABLE stg.liquidacion AS
WITH base AS (
  -- Formato 2025+: hoja "Info - QUINCENAL"
  SELECT r.lote_id, r.hoja, r.fila, 'raw.liq_quincenal'::text AS tabla_raw, d,
         d->>'cedula_asocoiado' AS ced, d->>'nombre_asociados' AS nom, util.fecha(d->>'fecha_inicio_2') AS fecha,
         d->>'p_venta' AS pdv_txt, d->>'ciudad' AS ciudad, d->>'regional' AS regional, d->>'cod_centro_costos' AS ccostos,
         d->>'comercio' AS comercio, d->>'servicios' AS serv, util.limpio(d->>'tipo_de_dia') AS tipo_dia,
         util.horas(d->>'cant_horas') AS horas, util.num(d->>'cant_pedidos') AS cant_pedidos,
         util.num(d->>'valor_horas') AS valor_horas, util.num(d->>'valor_pedidos') AS valor_pedidos,
         util.num(d->>'especiales') AS valor_especiales, util.limpio(d->>'definicion') AS definicion,
         util.num(d->>'valor_a_pagar') AS valor_pagado, util.limpio(d->>'q1_q2') AS periodo, NULL::numeric AS garantizado
  FROM raw.liq_quincenal r, LATERAL (SELECT r.datos AS d) x
  UNION ALL
  -- Formato 2024: domiciliarios (no trae tienda, solo ciudad)
  SELECT r.lote_id, r.hoja, r.fila, 'raw.liq_quincenal_2024_domi', d,
         d->>'identificacion', d->>'nombre_completo', util.fecha(d->>'fecha'),
         NULL, d->>'ciudad_tienda', NULL, NULL, 'OLIMPICA',
         CASE WHEN coalesce(util.num(d->>'garantizado_carro_olimpica'), 0) > 0 THEN 'CARRO' ELSE 'MOTO' END, NULL,
         NULL, NULL, NULL, util.num(d->>'suma_de_total_pedidos_olimpica'), NULL,
         util.limpio(d->>'garantizado_produccion'), util.num(d->>'valor_a_pagar'), NULL,
         coalesce(util.num(d->>'garantizado_motorizado_olimpica'), 0) + coalesce(util.num(d->>'garantizado_carro_olimpica'), 0)
  FROM raw.liq_quincenal_2024_domi r, LATERAL (SELECT r.datos AS d) x
  UNION ALL
  -- Formato 2024: alistadores
  SELECT r.lote_id, r.hoja, r.fila, 'raw.liq_quincenal_2024_alis', d,
         d->>'identificacion', d->>'nombre_completo', util.fecha(d->>'fecha_inicio_2'),
         d->>'punto_de_despacho', d->>'ciudad_tienda', NULL, NULL, d->>'comercio', 'ALISTADOR', NULL,
         NULL, NULL, NULL, NULL, NULL, 'GARANTIZADO', util.num(d->>'suma_de_valor_garantizado_alistador'), NULL, NULL
  FROM raw.liq_quincenal_2024_alis r, LATERAL (SELECT r.datos AS d) x
)
SELECT b.lote_id, b.hoja, b.fila, b.tabla_raw,
       util.cedula(b.ced) AS cedula, util.hash_cedula(b.ced) AS cedula_hash, util.limpio(b.nom) AS nombre,
       b.fecha, util.cliente(b.comercio, l.ubicacion) AS cliente,
       util.clave_pdv(util.cliente(b.comercio, l.ubicacion), b.pdv_txt) AS codigo_pdv, util.limpio(b.pdv_txt) AS pdv_texto,
       util.limpio(b.ciudad) AS ciudad, util.limpio(b.regional) AS regional, util.cedula(b.ccostos) AS cod_centro_costos,
       util.servicio(b.serv) AS servicio, util.programa(l.ubicacion, b.pdv_txt) AS programa,
       b.tipo_dia, b.horas, b.cant_pedidos, b.valor_horas, b.valor_pedidos, b.valor_especiales,
       b.definicion, b.valor_pagado, b.garantizado,
       (b.tabla_raw <> 'raw.liq_quincenal' AND b.fecha IS NULL AND b.valor_pagado IS NOT NULL) AS es_subtotal,
       coalesce((SELECT quincena_corte FROM dw.dim_fecha f WHERE f.fecha = b.fecha), b.periodo) AS periodo_pago,
       coalesce(p.prioridad, 0) AS prioridad, l.recibido_en, l.sistema_origen
FROM base b
JOIN dw.meta_lote l ON l.lote_id = b.lote_id AND l.estado_carga NOT IN ('REEMPLAZADO', 'RECHAZADO')
LEFT JOIN control.lote_prioridad p ON p.lote_id = b.lote_id;
CREATE INDEX ON stg.liquidacion (cedula_hash, fecha);

-- Formato 2024 de domiciliarios: es una tabla dinámica. Las filas por día traen lo garantizado y lo producido;
-- la fila de subtotal de cada persona (sin fecha) dice si en la quincena se le pagó GARANTIZADO o PRODUCCION.
-- El valor del día es el que corresponde a esa definición.
UPDATE stg.liquidacion d
SET definicion = coalesce(s.definicion, d.definicion),
    valor_pagado = CASE WHEN coalesce(s.definicion, '') ~ 'PRODUC' THEN d.valor_pedidos
                        WHEN s.definicion IS NOT NULL THEN d.garantizado
                        ELSE greatest(d.garantizado, coalesce(d.valor_pedidos, 0)) END
FROM stg.liquidacion d2
LEFT JOIN LATERAL (SELECT x.definicion FROM stg.liquidacion x
                   WHERE x.lote_id = d2.lote_id AND x.tabla_raw = d2.tabla_raw AND x.es_subtotal
                     AND x.cedula_hash = d2.cedula_hash LIMIT 1) s ON true
WHERE d.tabla_raw = 'raw.liq_quincenal_2024_domi' AND NOT d.es_subtotal AND d.fecha IS NOT NULL
  AND d2.lote_id = d.lote_id AND d2.hoja = d.hoja AND d2.fila = d.fila;

-- Definiciones especiales (CARRO, ESPECIAL...): el subtotal del Excel es un valor acordado que no sale de las
-- columnas del día. La diferencia se reparte entre los días de la persona (en proporción a lo del día) y queda
-- marcada en valor_especiales, para que el total cargado cuadre con lo que realmente se pagó.
WITH p AS (
  SELECT lote_id, tabla_raw, cedula_hash,
         sum(valor_pagado) FILTER (WHERE es_subtotal) AS sub,
         sum(coalesce(valor_pagado, 0)) FILTER (WHERE NOT es_subtotal AND fecha IS NOT NULL) AS dia,
         count(*) FILTER (WHERE NOT es_subtotal AND fecha IS NOT NULL) AS n
  FROM stg.liquidacion WHERE tabla_raw = 'raw.liq_quincenal_2024_domi'
  GROUP BY 1, 2, 3)
UPDATE stg.liquidacion d
SET valor_especiales = round((p.sub - p.dia) * CASE WHEN p.dia > 0 THEN coalesce(d.valor_pagado, 0) / p.dia ELSE 1.0 / p.n END, 2),
    valor_pagado = coalesce(d.valor_pagado, 0)
                   + round((p.sub - p.dia) * CASE WHEN p.dia > 0 THEN coalesce(d.valor_pagado, 0) / p.dia ELSE 1.0 / p.n END, 2)
FROM p
WHERE d.lote_id = p.lote_id AND d.tabla_raw = p.tabla_raw AND d.cedula_hash = p.cedula_hash
  AND NOT d.es_subtotal AND d.fecha IS NOT NULL AND p.n > 0 AND abs(p.sub - p.dia) > 1;
