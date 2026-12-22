-- Paso 3d: facturación tipada. Une todos los formatos de HISTORICO FACTURACION (2024 en adelante) en stg.facturacion
-- y aplica las reglas de negocio. Cada fila queda con motivo NULL (se carga a fact_facturacion) o con el motivo
-- por el que no se carga (control, duplicado, total, fuera de rango...). Nada se borra: todo se puede auditar.
--
-- Reglas (docs/09_decisiones_y_pendientes.md):
--  R1 Cliente por carpeta; programa y tipo de factura por archivo y hoja (util.cliente_factura / util.tipo_factura).
--  R2 Periodo por nombre de archivo (o de hoja para Hot, IQVIA y call center), luego carpeta (util.periodo_factura).
--  R3 Filas de total/subtotal no se cargan.
--  R4 Dentro de un archivo, si el mismo formato está en varias hojas del mismo periodo, manda la hoja "A FACTURAR".
--  R5 Olímpica: el detalle por negocio manda si cuadra con su hoja "Total Factura"; si no cuadra, se carga Total Factura.
--  R6 Una sola versión por factura (cliente, tipo, periodo): sin copias de analista/revisión; corrección > v# > original;
--     luego la más reciente. Además, dos archivos del mismo cliente, tipo y mes con el mismo total son la misma factura.
--  R7 Restaurantes: el consolidado quincenal reemplaza a las semanas que cubre.
--  R8 Vehículos de apoyo: el consolidado por concepto reemplaza a la tabla por tienda del mismo mes.
--  R9 "FACTURAS <mes> Q" de Olímpica: control; solo se cargan sus conceptos sin archivo propio ese mes.
--  R10 Solo periodos desde 2024-01-01 y no futuros.
DO $$
DECLARE t TEXT;
BEGIN
  FOREACH t IN ARRAY ARRAY['fac_total_factura', 'fac_negocio', 'fac_resumen_pdv', 'fac_demanda', 'fac_personal_fijo',
                           'fac_motos', 'fac_easy_track', 'fac_concepto', 'fac_vehiculos', 'fac_libre'] LOOP
    EXECUTE format('CREATE TABLE IF NOT EXISTS raw.%I (lote_id INTEGER NOT NULL REFERENCES dw.meta_lote ON DELETE CASCADE,
                    hoja VARCHAR(120) NOT NULL, fila INTEGER NOT NULL, datos JSONB NOT NULL, PRIMARY KEY (lote_id, hoja, fila))', t);
  END LOOP;
END $$;

DROP TABLE IF EXISTS stg.facturacion;
CREATE TABLE stg.facturacion AS
WITH base AS (
  -- Olímpica "Total Factura": concepto × distrito (la columna Unidad trae el valor unitario)
  SELECT r.lote_id, r.hoja, r.fila, 'TF'::text AS grupo, false AS es_control,
         d->>'concepto' AS concepto_txt, coalesce(d->>'distrito_negocio', d->>'regional_tipo_domicilio') AS pdv_txt,
         NULL::text AS pdv_codigo, util.num(d->>'cantidad') AS cantidad,
         util.num(coalesce(d->>'unidad', d->>'tarifa')) AS valor_unitario, util.num(d->>'total') AS valor,
         NULL::numeric AS dias, NULL::text AS cargo
  FROM raw.fac_total_factura r, LATERAL (SELECT r.datos AS d) x
  UNION ALL
  -- Olímpica detalle por negocio (bloque principal). En "garantizados" Total es la cantidad y Total_2 la plata.
  SELECT r.lote_id, r.hoja, r.fila, 'NEG', false, d->>'nombre', d->>'nombre',
         CASE WHEN util.limpio(d->>'nombre') ~ '^(SAO|STO|SDO|SPO|SMO) ?\d' THEN util.codigo_pdv(d->>'nombre')
              ELSE util.codigo_pdv(d->>'negocio') END,
         util.num(coalesce(d->>'pedidos', d->>'cantidad', d->>'transferencias', d->>'pedidos_presenciales',
                           d->>'garantizados_apoyos', d->>'garantizados')),
         util.num(d->>'tarifa'),
         util.num(CASE WHEN d ? 'garantizados' AND d ? 'total_2' THEN d->>'total_2' ELSE d->>'total' END), NULL, NULL
  FROM raw.fac_negocio r, LATERAL (SELECT r.datos AS d) x
  WHERE d->>'nombre' IS NOT NULL
  UNION ALL
  -- Bloques laterales (_2, _3) con su propia tarifa: otra sub-región en la misma hoja
  SELECT r.lote_id, r.hoja, r.fila, 'NEG', false, d->>('nombre' || s), d->>('nombre' || s),
         CASE WHEN util.limpio(d->>('nombre' || s)) ~ '^(SAO|STO|SDO|SPO|SMO) ?\d' THEN util.codigo_pdv(d->>('nombre' || s))
              ELSE util.codigo_pdv(d->>('negocio' || s)) END,
         util.num(d->>('pedidos' || s)), util.num(d->>('tarifa' || s)), util.num(d->>('total' || s)), NULL, NULL
  FROM raw.fac_negocio r, LATERAL (SELECT r.datos AS d) x, unnest(ARRAY['_2', '_3']) s
  WHERE d ? ('pedidos' || s) AND d ? ('tarifa' || s) AND NOT d ? 'garantizados' AND d->>('nombre' || s) IS NOT NULL
  UNION ALL
  -- Resumen a cobrar por tienda (Salvator's, Hot, FLASH, CMX). Hojas combinadas detalle+resumen: se toma el bloque _2.
  SELECT r.lote_id, r.hoja, r.fila, 'RES', false, 'PEDIDOS Y HORAS',
         CASE WHEN d ? 'fecha_dia' THEN d->>'pdv_2' ELSE coalesce(d->>'pdv', d->>'p_venta', d->>'punto_de_venta', d->>'zona') END,
         NULL, util.num(CASE WHEN d ? 'fecha_dia' THEN d->>'pedidos_facturados_2' ELSE d->>'pedidos_facturados' END), NULL,
         util.num(coalesce(d->>'total_a_cobrar', d->>'total')), NULL, NULL
  FROM raw.fac_resumen_pdv r, LATERAL (SELECT r.datos AS d) x
  UNION ALL
  -- Pedidos por demanda (Olímpica, Éticos, Cruz Verde), A FACTURAR o tabla dinámica
  SELECT r.lote_id, r.hoja, r.fila, 'DEM', false, 'PEDIDOS X DEMANDA',
         coalesce(d->>'tiendas', d->>'tienda', d->>'nombre_tienda', d->>'etiquetas_de_fila'), NULL,
         util.num(coalesce(d->>'pedidos', d->>'cuenta_de_codigo_pedido', d->>'n_pedidos')), NULL,
         util.num(coalesce(d->>'a_cobrar', d->>'suma_de_a_cobrar', d->>'suma_de_valor_a_cobrar', d->>'total_valor_a_cobrar')), NULL, NULL
  FROM raw.fac_demanda r, LATERAL (SELECT r.datos AS d) x
  -- En tablas dinámicas compactas las filas de grupo (ciudad) no traen número de tienda
  WHERE NOT (d ? 'etiquetas_de_fila' AND NOT d ? 'tiendas' AND NOT d ? 'tienda' AND coalesce(d->>'etiquetas_de_fila', '') !~ '\d')
  UNION ALL
  -- Personal fijo por días (la cédula se queda en raw; aquí solo días, valor día y total)
  SELECT r.lote_id, r.hoja, r.fila, 'PF', false, 'PERSONAL FIJO', coalesce(d->>'pdv', d->>'ciudad'), NULL,
         util.num(d->>'dias_ejecutados'), util.num(d->>'valor_dia_ordinario'),
         -- "Total adm": en la plantilla 2024-09 a 2025-02 es solo la administración (admon + AIU) y se suma al Total;
         -- en la de 2024-07 es el gran total (mayor que Total) y se toma tal cual.
         coalesce(util.num(coalesce(d->>'total_mas_adms', d->>'total_mas_admis')),
                  CASE WHEN util.num(d->>'total_adm') >= util.num(d->>'total') THEN util.num(d->>'total_adm')
                       ELSE util.num(d->>'total') + coalesce(util.num(d->>'total_adm'), 0) END,
                  util.num(d->>'sub_total')),
         util.num(d->>'dias_ejecutados'), d->>'cargo'
  FROM raw.fac_personal_fijo r, LATERAL (SELECT r.datos AS d) x
  -- Las hojas viejas que quedan copiadas en el archivo de otro mes se distinguen por su columna corte_<mes>_<aa> (ver R4)
  UNION ALL
  -- Olímpica motos (A facturar por tienda; el consolidado por servicio es control)
  SELECT r.lote_id, r.hoja, r.fila, 'MOT', d ? 'servicios', coalesce(d->>'servicios', 'MOTOS'), coalesce(d->>'p_venta', d->>'ciudad'), NULL,
         NULL, NULL, util.num(d->>'suma_de_valor_a_pagar'), NULL, 'MOTO'
  FROM raw.fac_motos r, LATERAL (SELECT r.datos AS d) x
  UNION ALL
  -- EASY TRACK: un pedido por fila (se agrega por tienda); la hoja DETALLE es control
  SELECT r.lote_id, r.hoja, min(r.fila), 'EZ', false, 'PEDIDOS EASY TRACK', r.datos->>'punto_de_venta', NULL,
         count(*), NULL, sum(util.num(r.datos->>'valor')), NULL, 'MOTO'
  FROM raw.fac_easy_track r WHERE r.datos ? 'id_del_pedido'
  GROUP BY r.lote_id, r.hoja, r.datos->>'punto_de_venta'
  UNION ALL
  SELECT r.lote_id, r.hoja, r.fila, 'EZ', true, 'DETALLE EASY TRACK',
         coalesce(d->>'punto_de_venta', d->>'ciudad', d->>'periodo', d->>'etiquetas_de_fila'), NULL,
         util.num(coalesce(d->>'cant_pedidos', d->>'cuenta_de_id_del_pedido')), NULL, util.num(d->>'suma_de_valor'), NULL, NULL
  FROM raw.fac_easy_track r, LATERAL (SELECT r.datos AS d) x
  WHERE NOT d ? 'id_del_pedido'
    AND util.limpio(concat_ws(' ', d->>'periodo', d->>'ciudad', d->>'punto_de_venta', d->>'etiquetas_de_fila')) !~ 'TOTAL'
  UNION ALL
  -- Facturas por concepto: call center (valor unitario), IQVIA (descripción), call center Olímpica (pedidos), vehículos (consolidado)
  SELECT r.lote_id, r.hoja, r.fila, 'CON', false,
         coalesce(d->>'concepto', d->>'descripcion', d->>'pedidos'), d->>'distrito_negocio', NULL,
         util.num(coalesce(d->>'cantidad', d->>'cantidades', d->>'cantida',
                           (SELECT v FROM jsonb_each_text(d) e(k, v) WHERE k ~ '^\d+_[a-z]+_\d+_[a-z]+$' LIMIT 1))),
         util.num(coalesce(d->>'valor_unit', d->>'valor',
                           (SELECT v FROM jsonb_each_text(d) e(k, v) WHERE k ~ '^tarifa_unitaria' LIMIT 1))),
         util.num(coalesce(d->>'valor_total', d->>'a_cobrar', d->>'total')), NULL, NULL
  FROM raw.fac_concepto r, LATERAL (SELECT r.datos AS d) x
  UNION ALL
  -- Vehículos de apoyo / pedidos especiales: tabla dinámica por tienda; el valor es la columna de plata de la tabla
  SELECT r.lote_id, r.hoja, r.fila, 'VEH', false, 'VEHICULOS DE APOYO',
         coalesce(d->>'punto_de_venta', d->>'escoge_un_punto_de_venta', d->>'escoge_el_punto_de_venta', d->>'tienda'), NULL,
         util.num(coalesce(d->>'cantidad', d->>'cantidad_de_pedidos', d->>'suma_de_cantidad_de_pedidos', d->>'pedidos')), NULL,
         (SELECT util.num(v) FROM jsonb_each_text(d) e(k, v)
          WHERE k ~ '(valor|total|taxi|carro)' AND k !~ '(cantidad|cuenta|pedidos$)' AND util.num(v) IS NOT NULL
          ORDER BY (k ~ '^suma_de') DESC, k LIMIT 1), NULL, 'CARRO'
  FROM raw.fac_vehiculos r, LATERAL (SELECT r.datos AS d) x
  UNION ALL
  -- "FACTURAS <mes> Q": cada fila con texto y número es una línea de factura (etiqueta | [cantidad | valor |] total)
  SELECT r.lote_id, r.hoja, r.fila, 'LIB', false, x.etiqueta, NULL, NULL,
         CASE WHEN cardinality(x.nums) >= 3 THEN x.nums[1] END,
         CASE WHEN cardinality(x.nums) >= 3 THEN x.nums[cardinality(x.nums) - 1] END,
         x.nums[cardinality(x.nums)], NULL, NULL
  FROM raw.fac_libre r
  CROSS JOIN LATERAL (
    SELECT (array_agg(v ORDER BY k) FILTER (WHERE util.num(v) IS NULL AND util.fecha(v) IS NULL))[1] AS etiqueta,
           array_agg(util.num(v) ORDER BY k) FILTER (WHERE util.num(v) IS NOT NULL) AS nums
    FROM (SELECT substr(e.key, 2)::int AS k, e.value AS v FROM jsonb_each_text(r.datos) e) c) x
  WHERE x.etiqueta IS NOT NULL AND cardinality(x.nums) >= 1
    AND x.nums[cardinality(x.nums)] BETWEEN -1e9 AND 1e9          -- excluye números de pedido de compra (46186...)
    AND util.limpio(x.etiqueta) !~ '(^PEDIDO$|PEDIDO ?N|N.? ?DE PEDIDO|^N°|^TOTAL|^CONCEPTO|^TIPO$|CANTIDAD)'
),
lote AS (
  SELECT l.lote_id, l.ubicacion, l.recibido_en, l.sistema_origen, coalesce(p.prioridad, 0) AS prioridad,
         lower(public.unaccent(replace(l.ubicacion, E'\\', '/'))) AS ruta,
         util.cliente_factura(l.ubicacion) AS cliente
  FROM dw.meta_lote l
  LEFT JOIN control.lote_prioridad p ON p.lote_id = l.lote_id
  WHERE l.estado_carga NOT IN ('REEMPLAZADO', 'RECHAZADO')
),
t AS (
  SELECT b.*, l.ubicacion, l.ruta, l.recibido_en, l.sistema_origen, l.prioridad, l.cliente,
         util.tipo_factura(l.ubicacion, b.hoja, b.grupo, l.cliente) AS tipo
  FROM base b JOIN lote l USING (lote_id)
)
SELECT t.lote_id, t.hoja, t.fila, t.grupo, t.es_control, t.cliente, t.tipo,
       CASE WHEN t.tipo ~ '^FLASH' THEN 'FLASH'
            WHEN t.tipo ~ '^EASY' THEN 'EASY_TRACK'
            WHEN t.tipo IN ('ASESORES_KIOSKO', 'POSTVENTA') THEN 'BPO'
            WHEN t.tipo ~ '^VEHICULOS' THEN 'VEHICULOS_APOYO'
            WHEN t.tipo ~ '^DEMANDA' THEN 'PEDIDOS_DEMANDA'
            WHEN t.tipo = 'CALL_CENTER' AND t.cliente <> 'OLIMPICA' THEN 'CALL_CENTER'
            WHEN t.tipo = 'RESTAURANTE' THEN 'RESTAURANTES'
            WHEN t.tipo IN ('IQVIA', 'PERSONAL_FIJO') THEN 'PERSONAL_FIJO'
            ELSE 'ESTACIONES' END AS programa,
       CASE WHEN coalesce(t.cargo, '') ~* 'alist' OR t.tipo ~ 'ALIST|SFS' THEN 'ALISTADOR'
            WHEN t.tipo ~ '^VEHICULOS' THEN 'CARRO'
            WHEN t.tipo ~ 'MOTO|DEMANDA|GARANT|TRANSFER|SERV_ADIC|PERSONAL_360|CALL|RESTAUR|EASY' THEN 'MOTO'
            ELSE 'N/A' END AS servicio,
       CASE WHEN t.grupo = 'PF' OR t.tipo IN ('IQVIA', 'ASESORES_KIOSKO', 'POSTVENTA') THEN 'DIA'
            WHEN t.tipo ~ '^VEHICULOS' THEN 'SERVICIO'
            WHEN t.tipo = 'RESTAURANTE' THEN 'PEDIDO'
            WHEN t.tipo ~ 'ALIST|SFS|FIJOS' THEN 'MES'
            ELSE 'PEDIDO' END AS unidad,
       left(util.limpio(t.concepto_txt), 120) AS concepto_txt, util.limpio(t.pdv_txt) AS pdv_texto,
       coalesce(t.pdv_codigo,
                util.clave_pdv(CASE t.cliente WHEN 'HOTPUNTO' THEN 'HOT' WHEN 'CMXSAS' THEN 'CMXSAS' ELSE t.cliente END, t.pdv_txt))
         AS codigo_pdv,
       p.inicio AS periodo_inicio, p.fin AS periodo_fin,
       t.cantidad, t.valor_unitario, t.valor, t.dias,
       NULL::text AS motivo,
       -- Penalidad de versión (R6): copias de analista o revisión pierden; corrección y v# ganan
       (CASE WHEN t.ruta ~ '/(daniela|karol|melissa|melisa|revision[a-z]*)/' THEN 2 ELSE 0 END
        + CASE WHEN t.ruta ~ 'copia|simulac|comparativ' THEN 4 ELSE 0 END) AS penalidad,
       (t.ruta ~ 'correcc?i?on|corecc|coreec|revisado')::int * 10
         + coalesce(substring(regexp_replace(t.ruta, '^.*/', '') FROM '(?:^|[^a-z])v ?(\d)(?:[^0-9]|$)')::int, 0) AS version,
       t.prioridad, t.recibido_en, t.sistema_origen, t.ubicacion
FROM t
CROSS JOIN LATERAL util.periodo_factura(t.ubicacion, t.hoja, t.cliente, t.recibido_en,
                                        t.cliente IN ('HOTPUNTO', 'IQVIA') OR t.tipo IN ('CALL_CENTER', 'ASESORES_KIOSKO')) p;
CREATE INDEX ON stg.facturacion (lote_id, hoja);
CREATE INDEX ON stg.facturacion (cliente, tipo, periodo_fin);

-- R1: archivos fuera de las carpetas de clientes, y un archivo de Hot en la carpeta 2024 que trae datos de 2023
UPDATE stg.facturacion SET motivo = 'SIN CLIENTE' WHERE cliente IS NULL;
-- Tampoco son facturas: consolidados anuales (repiten todo el año), reportes Admin Wuala (borradores de demanda)
UPDATE stg.facturacion SET motivo = 'ARCHIVO EXCLUIDO'
WHERE motivo IS NULL AND lower(public.unaccent(replace(ubicacion, E'\\', '/')))
      ~ '(/9 - hot punto multiple/2024/facturacion\.xlsx$|consolidado anual|consolidado +olim|admin.?wuala|/[^/]*\d+_[a-z]{3}_al_\d+_[a-z]{3}\d{4}\.xlsx$)';

-- Controles: consolidado de motos por servicio y DETALLE de EASY TRACK
UPDATE stg.facturacion SET motivo = 'CONTROL' WHERE motivo IS NULL AND es_control;

-- R3: totales, subtotales y filas vacías
UPDATE stg.facturacion SET motivo = 'FILA DE TOTAL'
WHERE motivo IS NULL AND (coalesce(concepto_txt, '') ~ '(^|\s)(SUB)?TOTAL(ES)?(\s|$)|^TOTAL'
                          OR coalesce(pdv_texto, '') ~ '(^|\s)(SUB)?TOTAL(ES)?(\s|$)|^TOTAL');
UPDATE stg.facturacion SET motivo = 'SIN VALOR' WHERE motivo IS NULL AND coalesce(valor, 0) = 0;

-- R2/R10: periodo
UPDATE stg.facturacion SET motivo = 'SIN PERIODO' WHERE motivo IS NULL AND periodo_fin IS NULL;
UPDATE stg.facturacion SET motivo = 'FUERA DE RANGO'
WHERE motivo IS NULL AND (periodo_fin < date '2024-01-01' OR periodo_inicio > current_date);

-- R4a: personal fijo. El encabezado trae corte_<mes>_<aa>. Cuando un archivo tiene varias hojas con distinto corte,
-- las de corte más viejo son copias de meses anteriores: se carga solo la del corte más reciente que no pase del mes
-- de la factura. (El corte no fija el periodo: hay plantillas que lo arrastran sin actualizar.)
DROP TABLE IF EXISTS pg_temp.corte_pf;
CREATE TEMP TABLE corte_pf AS
SELECT DISTINCT r.lote_id, r.hoja, make_date(2000 + substring(k FROM '_(\d{2})$')::int, util.mes_en(k), 1) AS corte
FROM raw.fac_personal_fijo r, jsonb_object_keys(r.datos) k
WHERE k ~ '^corte_[a-z]+_\d{2}$' AND util.mes_en(k) IS NOT NULL;
UPDATE stg.facturacion s SET motivo = 'HOJA DE OTRO CORTE'
FROM corte_pf c,
     (SELECT c2.lote_id, max(c2.corte) AS mejor FROM corte_pf c2
      JOIN (SELECT DISTINCT lote_id, periodo_fin FROM stg.facturacion WHERE grupo = 'PF') f USING (lote_id)
      WHERE c2.corte <= date_trunc('month', f.periodo_fin) GROUP BY 1) m
WHERE s.motivo IS NULL AND s.grupo = 'PF' AND s.lote_id = c.lote_id AND s.hoja = c.hoja
  AND m.lote_id = s.lote_id AND c.corte < m.mejor;

-- R4: dentro de un archivo y periodo, si el formato está en varias hojas manda la de "A FACTURAR"
UPDATE stg.facturacion s SET motivo = 'HOJA SECUNDARIA'
FROM (SELECT lote_id, grupo, periodo_fin,
             min(CASE WHEN lower(public.unaccent(hoja)) ~ 'factu' THEN 1
                      WHEN lower(public.unaccent(hoja)) ~ '^(hoja|sheet|tabla)' THEN 3 ELSE 2 END) AS mejor
      FROM stg.facturacion WHERE motivo IS NULL AND grupo IN ('DEM', 'PF', 'RES', 'VEH') GROUP BY 1, 2, 3) m
WHERE s.motivo IS NULL AND s.lote_id = m.lote_id AND s.grupo = m.grupo AND s.periodo_fin = m.periodo_fin
  AND CASE WHEN lower(public.unaccent(s.hoja)) ~ 'factu' THEN 1
           WHEN lower(public.unaccent(s.hoja)) ~ '^(hoja|sheet|tabla)' THEN 3 ELSE 2 END > m.mejor;
-- Personal fijo: dos hojas del mismo archivo y periodo con casi las mismas tiendas son versiones de la misma
-- factura (una quedó sin actualizar): se deja la más completa (mayor total).
DROP TABLE IF EXISTS pg_temp.pf_hoja;
CREATE TEMP TABLE pf_hoja AS
SELECT lote_id, periodo_fin, hoja, sum(valor) AS total, array_agg(DISTINCT pdv_texto) AS pdvs
FROM stg.facturacion WHERE motivo IS NULL AND grupo = 'PF' GROUP BY 1, 2, 3;
UPDATE stg.facturacion s SET motivo = 'HOJA SECUNDARIA'
FROM pf_hoja a JOIN pf_hoja b ON b.lote_id = a.lote_id AND b.periodo_fin = a.periodo_fin AND b.hoja <> a.hoja
WHERE s.motivo IS NULL AND s.grupo = 'PF' AND s.lote_id = a.lote_id AND s.hoja = a.hoja AND s.periodo_fin = a.periodo_fin
  AND (b.total > a.total OR (b.total = a.total AND b.hoja < a.hoja))
  AND cardinality(ARRAY(SELECT unnest(a.pdvs) INTERSECT SELECT unnest(b.pdvs))) >= 0.8 * least(cardinality(a.pdvs), cardinality(b.pdvs));

-- Misma hoja repetida dentro del archivo (dos hojas con el mismo total exacto): se deja una
UPDATE stg.facturacion s SET motivo = 'HOJA REPETIDA'
FROM (SELECT lote_id, grupo, hoja, periodo_fin,
             row_number() OVER (PARTITION BY lote_id, grupo, periodo_fin, round(sum(valor)) ORDER BY hoja) AS rn
      FROM stg.facturacion WHERE motivo IS NULL AND grupo NOT IN ('NEG', 'TF', 'LIB') GROUP BY 1, 2, 3, 4) h
WHERE s.motivo IS NULL AND s.lote_id = h.lote_id AND s.hoja = h.hoja AND s.grupo = h.grupo AND h.rn > 1;

-- R5: Olímpica detalle por negocio contra su hoja Total Factura
DROP TABLE IF EXISTS pg_temp.cuadre_tf;
CREATE TEMP TABLE cuadre_tf AS
SELECT lote_id, sum(valor) FILTER (WHERE grupo = 'TF') AS tf, sum(valor) FILTER (WHERE grupo = 'NEG') AS neg
FROM stg.facturacion WHERE motivo IS NULL AND grupo IN ('TF', 'NEG') GROUP BY 1;
UPDATE stg.facturacion s SET motivo = CASE WHEN s.grupo = 'TF' THEN 'CONTROL' ELSE motivo END
FROM cuadre_tf c
WHERE s.motivo IS NULL AND s.lote_id = c.lote_id AND s.grupo = 'TF' AND c.neg IS NOT NULL
  AND abs(c.neg - c.tf) <= greatest({{tolerancia_cop}}, abs(c.tf) * {{tolerancia_pct}} / 100.0);
UPDATE stg.facturacion s SET motivo = 'DETALLE NO CUADRA'
FROM cuadre_tf c
WHERE s.motivo IS NULL AND s.lote_id = c.lote_id AND s.grupo = 'NEG' AND c.tf IS NOT NULL
  AND abs(coalesce(c.neg, 0) - c.tf) > greatest({{tolerancia_cop}}, abs(c.tf) * {{tolerancia_pct}} / 100.0);

-- R6: una versión por factura. Factura = archivo × tipo × periodo.
DROP TABLE IF EXISTS pg_temp.fac;
CREATE TEMP TABLE fac AS
SELECT lote_id, cliente, tipo, programa, periodo_inicio, periodo_fin, bool_or(grupo = 'LIB') AS es_libre,
       max(penalidad) AS penalidad, max(version) AS version, max(prioridad) AS prioridad, max(recibido_en) AS recibido_en,
       sum(valor) AS total
FROM stg.facturacion WHERE motivo IS NULL GROUP BY 1, 2, 3, 4, 5, 6;

DROP TABLE IF EXISTS pg_temp.fac_rank;
CREATE TEMP TABLE fac_rank AS
SELECT f.*,
       row_number() OVER (PARTITION BY cliente, tipo, periodo_inicio, periodo_fin, es_libre
                          ORDER BY penalidad, version DESC, prioridad DESC, recibido_en DESC, lote_id DESC) AS rn_periodo,
       row_number() OVER (PARTITION BY cliente, tipo, date_trunc('month', periodo_fin), round(total), es_libre
                          ORDER BY penalidad, version DESC, prioridad DESC, recibido_en DESC, lote_id DESC) AS rn_total
FROM fac f;

DELETE FROM control.duplicado WHERE tabla = 'fact_facturacion';
INSERT INTO control.duplicado (corrida_id, tabla, llave_natural, lote_ganador, lote_descartado, regla)
SELECT DISTINCT {{corrida_id}}, 'fact_facturacion',
       left(p.cliente || '|' || p.tipo || '|' || p.periodo_inicio || '|' || p.periodo_fin, 120), g.lote_id, p.lote_id,
       CASE WHEN p.rn_periodo > 1 THEN 'misma factura y periodo: sin copia > corrección > v# > reciente'
            ELSE 'misma factura, mes y total: sin copia > corrección > v# > reciente' END
FROM fac_rank p
JOIN fac_rank g ON g.cliente = p.cliente AND g.tipo = p.tipo AND g.es_libre = p.es_libre
 AND ((p.rn_periodo > 1 AND g.rn_periodo = 1 AND g.periodo_inicio = p.periodo_inicio AND g.periodo_fin = p.periodo_fin)
   OR (p.rn_periodo = 1 AND p.rn_total > 1 AND g.rn_total = 1
       AND date_trunc('month', g.periodo_fin) = date_trunc('month', p.periodo_fin) AND round(g.total) = round(p.total)))
WHERE g.lote_id <> p.lote_id;

UPDATE stg.facturacion s SET motivo = 'VERSION DESCARTADA'
FROM fac_rank f
WHERE s.motivo IS NULL AND s.lote_id = f.lote_id AND s.tipo = f.tipo AND s.periodo_fin = f.periodo_fin
  AND s.periodo_inicio = f.periodo_inicio AND (s.grupo = 'LIB') = f.es_libre AND (f.rn_periodo > 1 OR f.rn_total > 1);

-- R7: restaurantes, el consolidado quincenal reemplaza las semanas que cubre
UPDATE stg.facturacion s SET motivo = 'CUBIERTO POR CONSOLIDADO'
WHERE s.motivo IS NULL AND s.tipo = 'RESTAURANTE' AND s.periodo_fin - s.periodo_inicio <= 7
  AND EXISTS (SELECT 1 FROM stg.facturacion q
              WHERE q.motivo IS NULL AND q.cliente = s.cliente AND q.tipo = 'RESTAURANTE'
                AND q.periodo_fin - q.periodo_inicio > 7 AND s.periodo_fin BETWEEN q.periodo_inicio AND q.periodo_fin);

-- R8: vehículos de apoyo, el consolidado por concepto reemplaza la tabla por tienda del mismo mes
UPDATE stg.facturacion s SET motivo = 'CUBIERTO POR CONSOLIDADO'
WHERE s.motivo IS NULL AND s.tipo = 'VEHICULOS'
  AND EXISTS (SELECT 1 FROM stg.facturacion q
              WHERE q.motivo IS NULL AND q.cliente = s.cliente AND q.tipo = 'VEHICULOS_CONSOLIDADO'
                AND date_trunc('month', q.periodo_fin) = date_trunc('month', s.periodo_fin));

-- R9: FACTURAS <mes> Q. Sus conceptos se cargan solo si ese mes no hay archivo propio de la misma familia
-- (GARANTIZADOS y GARANTIZADOS_APOYOS, VEHICULOS y VEHICULOS_CONSOLIDADO, DEMANDA y DEMANDA_MENSAJERIA son la misma familia).
UPDATE stg.facturacion s SET motivo = 'CONTROL'
WHERE s.motivo IS NULL AND s.grupo = 'LIB'
  AND EXISTS (SELECT 1 FROM stg.facturacion q
              WHERE q.motivo IS NULL AND q.grupo <> 'LIB' AND q.cliente = s.cliente
                AND (q.tipo = s.tipo
                     OR (split_part(q.tipo, '_', 1) = split_part(s.tipo, '_', 1)
                         AND split_part(q.tipo, '_', 1) IN ('GARANTIZADOS', 'VEHICULOS', 'DEMANDA')))
                AND date_trunc('month', q.periodo_fin) = date_trunc('month', s.periodo_fin));
