-- Tablas operativas del ETL y funciones de limpieza
CREATE TABLE IF NOT EXISTS control.archivo_visto (
  ubicacion VARCHAR(400) PRIMARY KEY,
  tamano    BIGINT NOT NULL,
  mtime     TIMESTAMP NOT NULL,
  sha256    CHAR(64) NOT NULL,
  visto_en  TIMESTAMP NOT NULL
);
COMMENT ON TABLE control.archivo_visto IS 'Tamaño, fecha y huella de cada archivo visto: evita recalcular la huella de archivos que no cambiaron.';

CREATE TABLE IF NOT EXISTS control.lote_prioridad (
  lote_id   INTEGER PRIMARY KEY REFERENCES dw.meta_lote ON DELETE CASCADE,
  prioridad SMALLINT NOT NULL
);
COMMENT ON TABLE control.lote_prioridad IS 'Prioridad del lote según la regla de precedencia (mayor gana ante duplicados).';

CREATE TABLE IF NOT EXISTS cuarentena.fila (
  cuarentena_id BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
  corrida_id INTEGER NOT NULL REFERENCES control.corrida,
  lote_id    INTEGER NOT NULL REFERENCES dw.meta_lote ON DELETE CASCADE,
  tabla_raw  VARCHAR(80) NOT NULL,
  hoja       VARCHAR(120) NOT NULL,
  fila       INTEGER NOT NULL,
  regla      VARCHAR(40) NOT NULL,
  motivo     VARCHAR(300) NOT NULL,
  registrado_en TIMESTAMP NOT NULL DEFAULT now()
);
COMMENT ON TABLE cuarentena.fila IS 'Filas que no entraron al modelo y por qué. El dato original sigue en raw (lote, hoja, fila).';

-- ------------------------------------------------------------------ funciones de limpieza
CREATE OR REPLACE FUNCTION util.limpio(t TEXT) RETURNS TEXT LANGUAGE sql IMMUTABLE AS $$
  SELECT nullif(regexp_replace(upper(trim(public.unaccent(t))), '\s+', ' ', 'g'), '')
$$;

CREATE OR REPLACE FUNCTION util.num(t TEXT) RETURNS NUMERIC LANGUAGE plpgsql IMMUTABLE AS $$
DECLARE s TEXT;
BEGIN
  IF t IS NULL THEN RETURN NULL; END IF;
  s := regexp_replace(trim(t), '[\s$]', '', 'g');
  IF s = '' OR s = '-' THEN RETURN NULL; END IF;
  -- Texto con signo de pesos: el punto es separador de miles ('$ 65.000' = 65000)
  IF t ~ '\$' AND s ~ '^-?\d{1,3}(\.\d{3})+(,\d+)?$' THEN
    RETURN replace(replace(s, '.', ''), ',', '.')::numeric;
  END IF;
  -- Número tal como lo serializa el lector (Excel numérico): punto decimal
  IF s ~ '^-?\d+(\.\d+)?([eE][-+]?\d+)?$' THEN RETURN s::numeric; END IF;
  -- 1.234.567,89 (formato colombiano)
  IF s ~ '^-?\d{1,3}(\.\d{3})+(,\d+)?$' OR s ~ '^-?\d+,\d+$' THEN
    RETURN replace(replace(s, '.', ''), ',', '.')::numeric;
  END IF;
  -- 1,234,567.89
  IF s ~ '^-?\d{1,3}(,\d{3})+(\.\d+)?$' THEN RETURN replace(s, ',', '')::numeric; END IF;
  RETURN NULL;
END $$;

CREATE OR REPLACE FUNCTION util.fecha(t TEXT) RETURNS DATE LANGUAGE plpgsql IMMUTABLE AS $$
DECLARE s TEXT := trim(t); n NUMERIC;
BEGIN
  IF s IS NULL OR s = '' THEN RETURN NULL; END IF;
  IF s ~ '^\d{4}-\d{2}-\d{2}' THEN RETURN substr(s, 1, 10)::date; END IF;
  IF s ~ '^\d{1,2}/\d{1,2}/\d{4}' THEN RETURN to_date(substring(s from '^\d{1,2}/\d{1,2}/\d{4}'), 'DD/MM/YYYY'); END IF;
  IF s ~ '^\d{1,2}-\d{1,2}-\d{4}' THEN RETURN to_date(substring(s from '^\d{1,2}-\d{1,2}-\d{4}'), 'DD-MM-YYYY'); END IF;
  n := util.num(s);
  IF n BETWEEN 30000 AND 60000 THEN RETURN date '1899-12-30' + floor(n)::int; END IF;  -- serial de Excel
  RETURN NULL;
EXCEPTION WHEN others THEN RETURN NULL;
END $$;

-- Hora del día. Acepta '8:05', '08:05:09', '2026-12-01 08:05:09', '1899-12-30 08:05' y fracciones de día de Excel.
CREATE OR REPLACE FUNCTION util.hora(t TEXT) RETURNS TIME LANGUAGE plpgsql IMMUTABLE AS $$
DECLARE s TEXT := trim(t); n NUMERIC;
BEGIN
  IF s IS NULL OR s = '' THEN RETURN NULL; END IF;
  IF s ~ '^\d{4}-\d{2}-\d{2}[ T]\d{1,2}:\d{2}' THEN s := regexp_replace(s, '^\d{4}-\d{2}-\d{2}[ T]', ''); END IF;
  IF s ~ '^\d{1,2}:\d{2}(:\d{2}(\.\d+)?)?\s*([aApP]\.?\s*[mM]\.?)?$' THEN
    IF s ~* 'p\.?\s*m' THEN RETURN (regexp_replace(s, '\s*[aApP]\.?\s*[mM]\.?$', '')::time
                                     + CASE WHEN split_part(s, ':', 1)::int < 12 THEN interval '12 hours' ELSE interval '0' END);
    ELSIF s ~* 'a\.?\s*m' THEN RETURN (regexp_replace(s, '\s*[aApP]\.?\s*[mM]\.?$', '')::time
                                     - CASE WHEN split_part(s, ':', 1)::int = 12 THEN interval '12 hours' ELSE interval '0' END);
    END IF;
    IF split_part(s, ':', 1)::int >= 24 THEN RETURN NULL; END IF;
    RETURN s::time;
  END IF;
  n := util.num(s);
  IF n >= 0 AND n < 1 THEN RETURN (interval '1 day' * n)::time; END IF;
  RETURN NULL;
EXCEPTION WHEN others THEN RETURN NULL;
END $$;

-- Duración en horas decimales. Acepta '7:05:00', '31:05', '4 days, 12:14:00', '1899-12-31 07:05:00' (duración guardada como fecha) y decimales.
CREATE OR REPLACE FUNCTION util.horas(t TEXT) RETURNS NUMERIC LANGUAGE plpgsql IMMUTABLE AS $$
DECLARE s TEXT := lower(trim(t)); d INT := 0; p TEXT[]; n NUMERIC;
BEGIN
  IF s IS NULL OR s = '' THEN RETURN NULL; END IF;
  IF s ~ '^1899-12-(30|31) ' OR s ~ '^1900-01-\d{2} ' THEN
    d := (substr(s, 1, 10)::date - date '1899-12-30');
    s := split_part(s, ' ', 2);
  ELSIF s ~ '^-?\d+ days?, ' THEN
    d := split_part(s, ' ', 1)::int;
    s := split_part(s, ', ', 2);
  END IF;
  IF s ~ '^-?\d+:\d{2}(:\d{2}(\.\d+)?)?$' THEN
    p := string_to_array(ltrim(s, '-'), ':');
    n := p[1]::numeric + p[2]::numeric / 60 + coalesce(p[3]::numeric, 0) / 3600;
    IF s LIKE '-%' THEN n := -n; END IF;
    RETURN round(d * 24 + n, 4);
  END IF;
  n := util.num(s);
  RETURN CASE WHEN n IS NULL THEN NULL ELSE round(d * 24 + n, 4) END;
EXCEPTION WHEN others THEN RETURN NULL;
END $$;

CREATE OR REPLACE FUNCTION util.momento(f TEXT, h TEXT) RETURNS TIMESTAMP LANGUAGE sql IMMUTABLE AS $$
  SELECT CASE WHEN util.fecha(f) IS NULL THEN NULL
              ELSE util.fecha(f) + coalesce(util.hora(h), util.hora(f), time '00:00') END
$$;

CREATE OR REPLACE FUNCTION util.si(t TEXT) RETURNS BOOLEAN LANGUAGE sql IMMUTABLE AS $$
  SELECT CASE WHEN util.limpio(t) IN ('SI','S','TRUE','VERDADERO','1','X','YES') THEN true
              WHEN util.limpio(t) IN ('NO','N','FALSE','FALSO','0') THEN false END
$$;

-- Código numérico de tienda: 'STO 022 CENTRO SABANALARGA' -> '22'; '752' -> '752'; '013 - Flash' -> '13'
CREATE OR REPLACE FUNCTION util.codigo_pdv(t TEXT) RETURNS TEXT LANGUAGE sql IMMUTABLE AS $$
  SELECT CASE WHEN substring(t from '(\d+)') IS NULL THEN NULL
              ELSE ltrim(substring(t from '(\d+)'), '0') END
$$;

CREATE OR REPLACE FUNCTION util.formato_pdv(t TEXT) RETURNS TEXT LANGUAGE sql IMMUTABLE AS $$
  SELECT CASE WHEN util.limpio(t) ~ '^(SAO|STO|SDO|SPO|SMO)\b' THEN substr(util.limpio(t), 1, 3)
              WHEN util.limpio(t) ~ 'FLASH' THEN 'VIRTUAL'
              WHEN util.limpio(t) ~ '^ECONOMIA' THEN 'ECONOMIA' ELSE NULL END
$$;

-- Cédula: solo dígitos (quita puntos y el '.0' que deja Excel)
CREATE OR REPLACE FUNCTION util.cedula(t TEXT) RETURNS TEXT LANGUAGE sql IMMUTABLE AS $$
  SELECT nullif(regexp_replace(regexp_replace(trim(t), '\.0+$', ''), '\D', '', 'g'), '')
$$;

-- Seudónimo de la cédula: HMAC-SHA256 con la sal secreta de la sesión (variable ihungo.sal, viene del .env)
CREATE OR REPLACE FUNCTION util.hash_cedula(t TEXT) RETURNS CHAR(64) LANGUAGE sql STABLE AS $$
  SELECT CASE WHEN util.cedula(t) IS NULL THEN NULL
              ELSE encode(public.hmac(util.cedula(t), current_setting('ihungo.sal'), 'sha256'), 'hex') END
$$;

CREATE OR REPLACE FUNCTION util.servicio(t TEXT) RETURNS TEXT LANGUAGE sql IMMUTABLE AS $$
  SELECT CASE WHEN util.limpio(t) ~ 'ALIST' THEN 'ALISTADOR'
              WHEN util.limpio(t) ~ 'CARRO|CAMION|VAN|TAXI' THEN 'CARRO'
              WHEN util.limpio(t) ~ 'MOTO|DOMICIL' THEN 'MOTO'
              ELSE coalesce(util.limpio(t), 'N/A') END
$$;

CREATE OR REPLACE FUNCTION util.fecha_id(d DATE) RETURNS INTEGER LANGUAGE sql IMMUTABLE AS $$
  SELECT CASE WHEN d IS NULL THEN -1 ELSE to_char(d, 'YYYYMMDD')::int END
$$;

-- Borra todo lo que aportó un lote (para recargar un archivo corregido). El lote queda en meta_lote como historia.
CREATE OR REPLACE FUNCTION control.borrar_lote(p_lote INTEGER) RETURNS VOID LANGUAGE plpgsql AS $$
DECLARE r RECORD;
BEGIN
  DELETE FROM dw.fact_pedido WHERE lote_id = p_lote;
  DELETE FROM dw.fact_turno WHERE lote_id = p_lote;
  DELETE FROM dw.fact_liquidacion WHERE lote_id = p_lote;
  DELETE FROM dw.fact_facturacion WHERE lote_id = p_lote;
  DELETE FROM cuarentena.fila WHERE lote_id = p_lote;
  FOR r IN SELECT table_schema, table_name FROM information_schema.columns
           WHERE table_schema = 'raw' AND column_name = 'lote_id' LOOP
    EXECUTE format('DELETE FROM %I.%I WHERE lote_id = $1', r.table_schema, r.table_name) USING p_lote;
  END LOOP;
END $$;

-- Cliente según la columna de comercio o, si no viene, según la carpeta del archivo
CREATE OR REPLACE FUNCTION util.cliente(comercio TEXT, ubicacion TEXT) RETURNS TEXT LANGUAGE sql IMMUTABLE AS $$
  SELECT CASE
    WHEN util.limpio(comercio) ~ 'CRUZ ?VERDE' OR (comercio IS NULL AND util.limpio(ubicacion) ~ 'CRUZ VERDE') THEN 'CRUZVERDE'
    WHEN util.limpio(comercio) ~ 'ETICO' OR (comercio IS NULL AND util.limpio(ubicacion) ~ 'ETICO') THEN 'ETICOS'
    WHEN util.limpio(comercio) ~ 'SALVATOR|CUCINARE' OR (comercio IS NULL AND util.limpio(ubicacion) ~ 'SALVATOR') THEN 'SALVATORS'
    WHEN util.limpio(comercio) ~ 'HOT PUNTO|HPM' OR (comercio IS NULL AND util.limpio(ubicacion) ~ 'HOT PUNTO') THEN 'HOTPUNTO'
    WHEN util.limpio(comercio) ~ 'OLIMP' OR comercio IS NULL THEN 'OLIMPICA'
    ELSE left(regexp_replace(util.limpio(comercio), '[^A-Z0-9]', '', 'g'), 10) END
$$;

-- Cliente mirando también el texto de la tienda (revisión de calidad 18-dic-2026):
--  1. "SALVATOR'S PDV 38" es Salvator's aunque la fila no traiga comercio (antes quedaba como Olímpica 38).
--  2. Sin comercio, en carpetas de restaurantes (Salvator's, Hot Punto) los Facturador/informes traen el Allocator
--     de todas las tiendas: si el texto es una tienda Olímpica ('001 SAO 053 ...', 'STO 575') es Olímpica, no la carpeta.
CREATE OR REPLACE FUNCTION util.cliente(comercio TEXT, ubicacion TEXT, texto_pdv TEXT) RETURNS TEXT LANGUAGE sql IMMUTABLE AS $$
  SELECT CASE
    WHEN util.limpio(texto_pdv) ~ 'SALVATOR' THEN 'SALVATORS'
    WHEN util.limpio(comercio) IS NULL AND util.limpio(ubicacion) ~ 'SALVATOR|HOT PUNTO'
         AND util.limpio(texto_pdv) !~ 'HOT PUNTO|HPM|CUCINARE'
         AND util.limpio(texto_pdv) ~ '^\d+ |\m(SAO|STO|SDO|SPO|SMO)\M|OLIMPICA' THEN 'OLIMPICA'
    ELSE util.cliente(comercio, ubicacion) END
$$;

-- Tiendas que llegan sin número: código fijo por nombre (lista cerrada; lo demás sigue sin tienda)
CREATE OR REPLACE FUNCTION util.pdv_por_nombre(texto_pdv TEXT) RETURNS TEXT LANGUAGE sql IMMUTABLE AS $$
  SELECT CASE WHEN util.limpio(texto_pdv) ~ 'NOT ?FOOD' THEN 'NOTFOOD'
              WHEN util.limpio(texto_pdv) ~ 'EXPO ?DRINKS' THEN 'EXPODRINKS' END
$$;

-- Llave de tienda única entre clientes: Olímpica usa el número ('130'); los demás llevan prefijo ('CV-122')
CREATE OR REPLACE FUNCTION util.clave_pdv(cliente TEXT, texto_pdv TEXT) RETURNS TEXT LANGUAGE sql IMMUTABLE AS $$
  SELECT CASE WHEN util.pdv_por_nombre(texto_pdv) IS NOT NULL THEN util.pdv_por_nombre(texto_pdv)
              WHEN util.codigo_pdv(texto_pdv) IS NULL THEN NULL
              WHEN cliente = 'OLIMPICA' THEN util.codigo_pdv(texto_pdv)
              ELSE CASE cliente WHEN 'CRUZVERDE' THEN 'CV' WHEN 'ETICOS' THEN 'ET' WHEN 'SALVATORS' THEN 'SV'
                                WHEN 'HOTPUNTO' THEN 'HP' ELSE left(cliente, 3) END || '-' || util.codigo_pdv(texto_pdv) END
$$;

-- Programa (línea de negocio) según la carpeta del archivo y la tienda
CREATE OR REPLACE FUNCTION util.programa(ubicacion TEXT, texto_pdv TEXT) RETURNS TEXT LANGUAGE sql IMMUTABLE AS $$
  SELECT CASE
    WHEN util.limpio(texto_pdv) ~ 'FLASH' OR util.limpio(ubicacion) ~ 'FLASH' THEN 'FLASH'
    WHEN util.limpio(ubicacion) ~ 'PEDIDOS X DEMANDA|PEDIDOS ESPECIALES|ETICO|CRUZ VERDE' THEN 'PEDIDOS_DEMANDA'
    WHEN util.limpio(ubicacion) ~ 'EJE Y OCC' THEN 'EJE_OCCIDENTE'
    WHEN util.limpio(ubicacion) ~ 'VEHICULOS DE APOYO' THEN 'VEHICULOS_APOYO'
    WHEN util.limpio(ubicacion) ~ 'OLIMP ?360' THEN 'OLIMPICA_360'
    WHEN util.limpio(ubicacion) ~ 'REST|SALVATOR|HOT PUNTO' THEN 'RESTAURANTES'
    ELSE 'ESTACIONES' END
$$;

-- ------------------------------------------------------------------ facturación (HISTORICO FACTURACION)
-- Último mes nombrado en un texto ('del 26 de marzo al 10 de abril q1' -> 4). Acepta abreviaturas (ene, sep, agt...).
CREATE OR REPLACE FUNCTION util.mes_en(t TEXT) RETURNS INT LANGUAGE sql IMMUTABLE AS $$
  SELECT CASE left(m, 3) WHEN 'ene' THEN 1 WHEN 'feb' THEN 2 WHEN 'mar' THEN 3 WHEN 'abr' THEN 4 WHEN 'may' THEN 5
                         WHEN 'jun' THEN 6 WHEN 'jul' THEN 7 WHEN 'ago' THEN 8 WHEN 'agt' THEN 8 WHEN 'sep' THEN 9
                         WHEN 'set' THEN 9 WHEN 'oct' THEN 10 WHEN 'nov' THEN 11 WHEN 'dic' THEN 12 WHEN 'die' THEN 12 END
  FROM (SELECT x[1] AS m, o FROM regexp_matches(lower(public.unaccent(coalesce(t, ''))),
          '(?:^|[^a-z])(enero|ene|febrero|feb|marzo|mar|abril|abr|mayo|may|junio|jun|julio|jul|agosto|agost|agos|ago|agt|septiembre|septiembe|septembre|setiembre|sept|sep|octubre|oct|noviembre|nov|diciembre|dieciembre|dic)(?=[^a-z]|q\d|$)',
          'g') WITH ORDINALITY AS r(x, o)) q
  ORDER BY o DESC LIMIT 1
$$;

-- Último año 2020-2029 escrito en un texto
CREATE OR REPLACE FUNCTION util.anio_en(t TEXT) RETURNS INT LANGUAGE sql IMMUTABLE AS $$
  SELECT x[1]::int FROM regexp_matches(coalesce(t, ''), '(?:^|[^0-9])(202[0-9])(?=[^0-9]|$)', 'g') WITH ORDINALITY AS r(x, o)
  ORDER BY o DESC LIMIT 1
$$;

-- Periodo cobrado por un archivo de facturación, deducido del nombre (o de la hoja si usar_hoja y la hoja nombra un mes),
-- luego de la carpeta (mes y año) y por último de la fecha en que se recibió el archivo.
--   'del 26 de sep al 10 de oct' -> rango explícito;  'sem 5 ... al 9 feb' -> semana que termina ese día;
--   Q1/Q2 -> quincena (Olímpica: 26-10 / 11-25; los demás: 1-15 / 16-fin);  sin Q -> mes (Olímpica: 26 al 25).
CREATE OR REPLACE FUNCTION util.periodo_factura(ruta TEXT, hoja TEXT, cliente TEXT, recibido TIMESTAMP, usar_hoja BOOLEAN,
                                                OUT inicio DATE, OUT fin DATE) LANGUAGE plpgsql IMMUTABLE AS $$
DECLARE
  r TEXT := lower(public.unaccent(replace(coalesce(ruta, ''), E'\\', '/')));
  h TEXT := lower(public.unaccent(coalesce(hoja, '')));
  arch TEXT; carp TEXT; src TEXT;
  m INT; y INT; fm INT; fy INT; q INT; d_al INT; d_del INT; base DATE; eom DATE;
  olim BOOLEAN := (cliente = 'OLIMPICA');
BEGIN
  arch := regexp_replace(regexp_replace(r, '^.*/', ''), '\.[a-z]+$', '');
  carp := regexp_replace(r, '/[^/]*$', '');
  fm := util.mes_en(carp);
  fy := util.anio_en(carp);
  src := CASE WHEN usar_hoja AND util.mes_en(h) IS NOT NULL THEN h ELSE arch END;
  m := coalesce(util.mes_en(src), CASE WHEN src = h THEN util.mes_en(arch) END, fm);
  y := coalesce(util.anio_en(src), util.anio_en(arch));
  IF y IS NULL AND fy IS NOT NULL THEN
    y := fy;
    IF fm = 1 AND m = 12 THEN y := y - 1; ELSIF fm = 12 AND m = 1 THEN y := y + 1; END IF;
  END IF;
  IF m IS NULL OR y IS NULL THEN
    base := (recibido - interval '10 days')::date;
    y := coalesce(y, extract(year FROM base)::int);
    m := coalesce(m, extract(month FROM base)::int);
  END IF;
  base := make_date(y, m, 1);
  eom := (base + interval '1 month')::date - 1;

  IF src ~ 'q\s?[12]\s*y\s*q\s?[12]' THEN q := NULL;
  ELSE
    -- La Q puede venir pegada al mes ('diciembreQ1', 'abrilq2')
    q := substring(src FROM '(?:^|[^a-z]|bre|ero|zo|ril|yo|nio|lio|sto|ene|feb|mar|abr|may|jun|jul|ago|sep|oct|nov|dic)q\s?([12])(?:[^0-9]|$)')::int;
    IF q IS NULL AND src = arch THEN q := substring(carp FROM '/q\s?([12])(?:/|$)')::int; END IF;
  END IF;
  d_al := (SELECT x[1]::int FROM regexp_matches(src, '(?:^|[^a-z])al\s+(\d{1,2})(?:[^0-9]|$)', 'g') WITH ORDINALITY AS t(x, o)
           ORDER BY o DESC LIMIT 1);
  d_del := substring(src FROM '(?:^|[^a-z])del?\s+(\d{1,2})(?:[^0-9]|$)')::int;

  IF d_al BETWEEN 1 AND 31 AND (d_del BETWEEN 1 AND 31 OR src ~ '(^|[^a-z])sem(ana)?\s*\d') THEN
    fin := base + (least(d_al, extract(day FROM eom)::int) - 1);
    IF d_del IS NULL THEN inicio := fin - 6;
    ELSIF d_del <= d_al THEN inicio := base + (d_del - 1);
    ELSE inicio := (base - interval '1 month')::date + (d_del - 1);
    END IF;
  ELSIF q = 1 THEN
    IF olim THEN inicio := (base - interval '1 month')::date + 25; fin := base + 9;
    ELSE inicio := base; fin := base + 14; END IF;
  ELSIF q = 2 THEN
    IF olim THEN inicio := base + 10; fin := base + 24;
    ELSE inicio := base + 15; fin := eom; END IF;
  ELSE
    IF olim THEN inicio := (base - interval '1 month')::date + 25; fin := base + 24;
    ELSE inicio := base; fin := eom; END IF;
  END IF;
EXCEPTION WHEN others THEN inicio := NULL; fin := NULL;
END $$;

-- Cliente de un archivo de facturación según su carpeta en HISTORICO FACTURACION
CREATE OR REPLACE FUNCTION util.cliente_factura(ruta TEXT) RETURNS TEXT LANGUAGE sql IMMUTABLE AS $$
  SELECT CASE
    WHEN r ~ '/historico facturacion/1 - olimpica/' THEN 'OLIMPICA'
    WHEN r ~ '/historico facturacion/2 - cruz verde/' THEN 'CRUZVERDE'
    WHEN r ~ '/historico facturacion/3 - eticos/' THEN 'ETICOS'
    WHEN r ~ '/historico facturacion/4 - salvators/' THEN 'SALVATORS'
    WHEN r ~ '/historico facturacion/9 - hot punto' THEN 'HOTPUNTO'
    WHEN r ~ '/historico facturacion/cmx' THEN 'CMXSAS'
    WHEN r ~ '/historico facturacion/8 - iqvia/' THEN 'IQVIA'
  END
  FROM (SELECT lower(public.unaccent(replace(ruta, E'\\', '/'))) AS r) x
$$;

-- Tipo de factura (concepto) según el archivo, la hoja y el formato. Es la llave para elegir una sola versión por periodo.
CREATE OR REPLACE FUNCTION util.tipo_factura(ruta TEXT, hoja TEXT, grupo TEXT, cliente TEXT) RETURNS TEXT LANGUAGE sql IMMUTABLE AS $$
  SELECT CASE
    WHEN cliente = 'IQVIA' THEN 'IQVIA'
    WHEN cliente IN ('SALVATORS', 'HOTPUNTO', 'CMXSAS') THEN
      CASE WHEN grupo = 'CON' THEN 'CALL_CENTER' ELSE 'RESTAURANTE' END
    WHEN cliente IN ('ETICOS', 'CRUZVERDE') THEN 'DEMANDA'
    WHEN grupo = 'LIB' THEN
      -- 2024: "telefónicos y presenciales" es la factura principal de motorizados; "V2" es la de ajuste (archivo propio)
      CASE WHEN h ~ 'telefonicos|ped tely|pedidos motorizados' THEN
             CASE WHEN h ~ '(^|[^a-z])v ?2' THEN 'MOTORIZADOS_V2' ELSE 'MOTORIZADOS' END
           WHEN h ~ 'garantizados (y )?apoyos' THEN 'GARANTIZADOS_APOYOS'
           WHEN h ~ 'garantizad' THEN 'GARANTIZADOS'
           WHEN h ~ 'personal modelo' THEN 'PERSONAL_360'
           WHEN h ~ 'servicios adicionales|plus adicionales' THEN 'SERV_ADICIONALES'
           WHEN h ~ 'transferencia' THEN 'TRANSFERENCIAS'
           WHEN h ~ 'valor fijo' THEN 'MOTORIZADOS_FIJOS'
           WHEN h ~ 'apoyo mo' THEN 'APOYO_MOTORIZADOS'
           WHEN h ~ 'alistadores' THEN 'ALISTADORES'
           WHEN h ~ 'vehiculo' THEN 'VEHICULOS'
           WHEN h ~ 'demanda' THEN 'DEMANDA'
           WHEN h ~ 'ship from store' THEN 'FLASH_SFS'
           WHEN h ~ 'asesor|kiosk' THEN 'ASESORES_KIOSKO'
           ELSE left(upper(regexp_replace(regexp_replace(h, '\s*(q\s?\d|v\d)\s*', ' ', 'g'), '[^a-z]+', '_', 'g')), 30) END
    WHEN r ~ 'easy track' OR grupo = 'EZ' OR a ~ 'pedidos mercado' THEN
      CASE WHEN a ~ 'mercado' THEN 'EASY_MERCADO' WHEN a ~ 'flash' THEN 'EASY_FLASH' ELSE 'EASY_GENERALES' END
    WHEN a ~ 'call center' THEN 'CALL_CENTER'
    WHEN r ~ 'vehic|pedidos esp' THEN CASE WHEN grupo = 'CON' THEN 'VEHICULOS_CONSOLIDADO' ELSE 'VEHICULOS' END
    WHEN a ~ 'demanda' THEN CASE WHEN a ~ 'mensajeria' AND a !~ 'demanda y mensajeria' THEN 'DEMANDA_MENSAJERIA' ELSE 'DEMANDA' END
    WHEN a ~ 'alistadores sfs' THEN 'FLASH_SFS'
    WHEN a ~ 'flash' AND a ~ 'alistador' THEN 'FLASH_ALISTADORES'
    WHEN r ~ 'flash' THEN 'FLASH_MOTOS'
    WHEN a ~ 'motos' THEN 'MOTOS'
    WHEN a ~ 'postventa' THEN 'POSTVENTA'
    -- "Facturación <mes>" de la carpeta general es la misma factura de asesores kiosko de la carpeta BPO
    WHEN a ~ 'kiosk|asesor' OR r ~ 'olimpica bpo' OR (grupo = 'PF' AND a ~ '^[0-9 ]*facturaci') THEN 'ASESORES_KIOSKO'
    WHEN grupo = 'DEM' THEN 'DEMANDA'
    WHEN a ~ 'ihungo_motorizados' THEN 'MOTORIZADOS_FIJOS'
    WHEN a ~ 'garantizad[oa]s? apoyo' THEN 'GARANTIZADOS_APOYOS'
    WHEN a ~ 'garantizad' THEN 'GARANTIZADOS'
    WHEN a ~ 'pedidos motorizados' THEN CASE WHEN a ~ '(^|[^a-z])v ?2' THEN 'MOTORIZADOS_V2' ELSE 'MOTORIZADOS' END
    WHEN a ~ 'motorizados fijos' THEN 'MOTORIZADOS_FIJOS'
    WHEN a ~ 'apoyos? motorizados' THEN 'APOYO_MOTORIZADOS'
    WHEN a ~ 'servicios adicionales' THEN 'SERV_ADICIONALES'
    WHEN a ~ 'transferencia' THEN 'TRANSFERENCIAS'
    WHEN a ~ 'personal modelo' THEN 'PERSONAL_360'
    WHEN a ~ 'alistador' THEN 'ALISTADORES'
    WHEN grupo = 'PF' THEN 'PERSONAL_FIJO'
    ELSE 'OTROS' END
  FROM (SELECT lower(public.unaccent(replace(ruta, E'\\', '/'))) AS r,
               regexp_replace(lower(public.unaccent(replace(ruta, E'\\', '/'))), '^.*/', '') AS a,
               lower(public.unaccent(coalesce(hoja, ''))) AS h) x
$$;

-- Deja pasar un número solo si cabe en la columna destino (evita que un valor absurdo tumbe la carga)
CREATE OR REPLACE FUNCTION util.acotar(n NUMERIC, maximo NUMERIC) RETURNS NUMERIC LANGUAGE sql IMMUTABLE AS $$
  SELECT CASE WHEN n IS NULL OR abs(n) >= maximo THEN NULL ELSE round(n, 2) END
$$;
