-- Paso 3: catálogo de tiendas (hoja Parametros + todas las tiendas vistas en pedidos, turnos y pagos)
DROP TABLE IF EXISTS stg.pdv;
CREATE TABLE stg.pdv AS
WITH vistos AS (
  SELECT util.cliente(r.datos->>'comercio', l.ubicacion, coalesce(r.datos->>'punto_de_venta', r.datos->>'tiendas')) AS cliente,
         util.clave_pdv(util.cliente(r.datos->>'comercio', l.ubicacion, coalesce(r.datos->>'punto_de_venta', r.datos->>'tiendas')),
                        coalesce(r.datos->>'punto_de_venta', r.datos->>'tiendas', r.datos->>'codigo')) AS codigo_pdv,
         util.limpio(coalesce(r.datos->>'punto_de_venta', r.datos->>'tiendas')) AS tienda,
         util.limpio(r.datos->>'zona') AS zona, NULL::text AS ciudad, NULL::text AS regional, NULL::text AS cod_centro_costos,
         l.recibido_en, 3 AS peso
  FROM raw.parametros r JOIN dw.meta_lote l USING (lote_id)
  WHERE l.estado_carga NOT IN ('REEMPLAZADO', 'RECHAZADO')
  UNION ALL SELECT cliente, codigo_pdv, pdv_texto, NULL, ciudad, regional, cod_centro_costos, recibido_en, 2 FROM stg.liquidacion
  UNION ALL SELECT cliente, codigo_pdv, pdv_texto, NULL, ciudad, regional, cod_centro_costos, recibido_en, 2 FROM stg.turno
  UNION ALL SELECT cliente, codigo_pdv, pdv_texto, NULL, ciudad, NULL, NULL, recibido_en, 1 FROM stg.pedido
)
SELECT codigo_pdv,
       (array_agg(tienda ORDER BY tienda IS NULL, tienda ~ '^\d+$', peso DESC, recibido_en DESC))[1] AS tienda,
       (array_agg(zona ORDER BY zona IS NULL, recibido_en DESC))[1] AS zona,
       (array_agg(ciudad ORDER BY ciudad IS NULL, recibido_en DESC))[1] AS ciudad,
       (array_agg(regional ORDER BY regional IS NULL, recibido_en DESC))[1] AS regional,
       (array_agg(cod_centro_costos ORDER BY cod_centro_costos IS NULL, recibido_en DESC))[1] AS cod_centro_costos
FROM vistos WHERE codigo_pdv IS NOT NULL
GROUP BY codigo_pdv;
