-- Paso 5: dimensiones. Clientes nuevos, tiendas (historia tipo 2) y asociados (seudonimizados).
SET search_path = dw;

-- Clientes que aparecen en los datos y aún no están en el catálogo
INSERT INTO dim_cliente (cod_comercio, comercio, activo)
SELECT DISTINCT cliente, cliente, true FROM (
  SELECT cliente FROM stg.liquidacion UNION SELECT cliente FROM stg.turno UNION SELECT cliente FROM stg.pedido) c
WHERE cliente IS NOT NULL
ON CONFLICT (cod_comercio) DO NOTHING;

-- ---------------------------------------------------------------- tiendas (SCD tipo 2)
DROP TABLE IF EXISTS pg_temp.pdv_nuevo;
CREATE TEMP TABLE pdv_nuevo AS
SELECT s.codigo_pdv, left(s.tienda, 80) AS tienda, util.formato_pdv(s.tienda) AS formato, left(s.zona, 30) AS zona,
       left(s.ciudad, 40) AS ciudad, left(s.regional, 30) AS regional, left(s.cod_centro_costos, 10) AS cod_centro_costos,
       coalesce(util.formato_pdv(s.tienda) = 'VIRTUAL', false) AS es_virtual
FROM stg.pdv s WHERE length(s.codigo_pdv) <= 10;

-- a) Tiendas nunca vistas: primera versión, vigente desde el inicio de la historia
INSERT INTO dim_pdv (codigo_pdv, tienda, formato, zona, ciudad, regional, cod_centro_costos, es_virtual, vigente_desde)
SELECT n.codigo_pdv, n.tienda, n.formato, n.zona, n.ciudad, n.regional, n.cod_centro_costos, n.es_virtual, '2023-01-01'
FROM pdv_nuevo n WHERE NOT EXISTS (SELECT 1 FROM dim_pdv d WHERE d.codigo_pdv = n.codigo_pdv);

-- b) Cambio real de un atributo ya conocido (valor viejo y nuevo distintos): cerrar versión y abrir otra desde hoy
DROP TABLE IF EXISTS pg_temp.pdv_cambio;
CREATE TEMP TABLE pdv_cambio AS
SELECT d.pdv_id, n.* FROM dim_pdv d JOIN pdv_nuevo n USING (codigo_pdv)
WHERE d.vigente_hasta IS NULL AND d.vigente_desde < current_date
  AND (   (n.tienda <> d.tienda) OR (n.zona <> d.zona) OR (n.ciudad <> d.ciudad)
       OR (n.regional <> d.regional) OR (n.cod_centro_costos <> d.cod_centro_costos));
UPDATE dim_pdv d SET vigente_hasta = current_date - 1 FROM pdv_cambio c WHERE d.pdv_id = c.pdv_id;
INSERT INTO dim_pdv (codigo_pdv, tienda, formato, zona, ciudad, regional, cod_centro_costos, es_virtual, vigente_desde)
SELECT c.codigo_pdv, coalesce(c.tienda, d.tienda), coalesce(c.formato, d.formato), coalesce(c.zona, d.zona),
       coalesce(c.ciudad, d.ciudad), coalesce(c.regional, d.regional), coalesce(c.cod_centro_costos, d.cod_centro_costos),
       c.es_virtual, current_date
FROM pdv_cambio c JOIN dim_pdv d ON d.pdv_id = c.pdv_id;

-- c) Completar huecos (valor vacío que ahora llega) o corregir la versión abierta hoy: en sitio
UPDATE dim_pdv d SET
  tienda = CASE WHEN d.vigente_desde = current_date THEN coalesce(n.tienda, d.tienda) ELSE coalesce(d.tienda, n.tienda) END,
  formato = coalesce(n.formato, d.formato),
  zona = CASE WHEN d.vigente_desde = current_date THEN coalesce(n.zona, d.zona) ELSE coalesce(d.zona, n.zona) END,
  ciudad = CASE WHEN d.vigente_desde = current_date THEN coalesce(n.ciudad, d.ciudad) ELSE coalesce(d.ciudad, n.ciudad) END,
  regional = CASE WHEN d.vigente_desde = current_date THEN coalesce(n.regional, d.regional) ELSE coalesce(d.regional, n.regional) END,
  cod_centro_costos = CASE WHEN d.vigente_desde = current_date THEN coalesce(n.cod_centro_costos, d.cod_centro_costos)
                           ELSE coalesce(d.cod_centro_costos, n.cod_centro_costos) END,
  es_virtual = n.es_virtual
FROM pdv_nuevo n
WHERE d.codigo_pdv = n.codigo_pdv AND d.vigente_hasta IS NULL;

-- ---------------------------------------------------------------- asociados (llave = cédula seudonimizada)
DROP TABLE IF EXISTS pg_temp.asoc;
CREATE TEMP TABLE asoc AS
SELECT cedula_hash, cedula, nombre, servicio, NULL::text AS vinculo, ciudad, fecha, recibido_en FROM stg.liquidacion WHERE motivo IS NULL
UNION ALL SELECT cedula_hash, cedula, nombre, servicio, vinculo, ciudad, fecha, recibido_en FROM stg.turno WHERE motivo IS NULL
UNION ALL SELECT cedula_hash, cedula, nombre, servicio, NULL, ciudad, fecha, recibido_en FROM stg.pedido WHERE motivo IS NULL
UNION ALL SELECT cedula_hash_alistador, cedula_alistador, nombre_alistador, 'ALISTADOR', NULL, ciudad, fecha, recibido_en
          FROM stg.pedido WHERE motivo IS NULL AND cedula_hash_alistador IS NOT NULL;

INSERT INTO dim_asociado AS d (cedula_hash, cedula, nombre, cargo, vinculo, ciudad_base, primer_turno, ultimo_turno)
SELECT cedula_hash,
       left(max(cedula), 15),
       left((array_agg(nombre ORDER BY nombre IS NULL, fecha DESC NULLS LAST, recibido_en DESC))[1], 120),
       CASE WHEN bool_or(servicio IN ('MOTO', 'CARRO')) THEN 'DOMICILIARIO' WHEN bool_or(servicio = 'ALISTADOR') THEN 'ALISTADOR' END,
       (array_agg(vinculo ORDER BY vinculo IS NULL, fecha DESC NULLS LAST))[1],
       left(mode() WITHIN GROUP (ORDER BY ciudad), 40),
       min(fecha), max(fecha)
FROM asoc WHERE cedula_hash IS NOT NULL
GROUP BY cedula_hash
ON CONFLICT (cedula_hash) DO UPDATE SET
  cedula = coalesce(EXCLUDED.cedula, d.cedula), nombre = coalesce(EXCLUDED.nombre, d.nombre),
  cargo = coalesce(EXCLUDED.cargo, d.cargo), vinculo = coalesce(EXCLUDED.vinculo, d.vinculo),
  ciudad_base = coalesce(EXCLUDED.ciudad_base, d.ciudad_base),
  primer_turno = least(EXCLUDED.primer_turno, d.primer_turno), ultimo_turno = greatest(EXCLUDED.ultimo_turno, d.ultimo_turno);

RESET search_path;
