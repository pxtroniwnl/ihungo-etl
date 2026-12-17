-- Capas internas: solo el ETL las lee y escribe. Los analistas consultan dw, mart y gobierno.
REVOKE ALL ON SCHEMA raw, stg, cuarentena, util FROM PUBLIC;
GRANT USAGE, CREATE ON SCHEMA raw, stg, cuarentena, util, mart TO etl_carga;
GRANT ALL ON ALL TABLES IN SCHEMA raw, stg, cuarentena TO etl_carga;
ALTER DEFAULT PRIVILEGES IN SCHEMA raw, stg, cuarentena GRANT ALL ON TABLES TO etl_carga;
GRANT USAGE ON SCHEMA mart TO lector, analista, datos_personales;
ALTER DEFAULT PRIVILEGES IN SCHEMA mart GRANT SELECT ON TABLES TO analista, datos_personales;
GRANT USAGE ON SCHEMA cuarentena TO gobierno_admin;
GRANT SELECT ON ALL TABLES IN SCHEMA cuarentena TO gobierno_admin;
