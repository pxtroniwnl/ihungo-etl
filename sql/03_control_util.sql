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

-- Llave de tienda única entre clientes: Olímpica usa el número ('130'); los demás llevan prefijo ('CV-122')
CREATE OR REPLACE FUNCTION util.clave_pdv(cliente TEXT, texto_pdv TEXT) RETURNS TEXT LANGUAGE sql IMMUTABLE AS $$
  SELECT CASE WHEN util.codigo_pdv(texto_pdv) IS NULL THEN NULL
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

-- Deja pasar un número solo si cabe en la columna destino (evita que un valor absurdo tumbe la carga)
CREATE OR REPLACE FUNCTION util.acotar(n NUMERIC, maximo NUMERIC) RETURNS NUMERIC LANGUAGE sql IMMUTABLE AS $$
  SELECT CASE WHEN n IS NULL OR abs(n) >= maximo THEN NULL ELSE round(n, 2) END
$$;
