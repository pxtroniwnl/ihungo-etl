-- Extensiones y esquemas por capa
CREATE EXTENSION IF NOT EXISTS unaccent SCHEMA public;
CREATE EXTENSION IF NOT EXISTS pgcrypto SCHEMA public;
CREATE SCHEMA IF NOT EXISTS raw;
CREATE SCHEMA IF NOT EXISTS stg;
CREATE SCHEMA IF NOT EXISTS cuarentena;
CREATE SCHEMA IF NOT EXISTS mart;
CREATE SCHEMA IF NOT EXISTS util;
COMMENT ON SCHEMA raw IS 'Copia fiel de cada hoja (o JSON) recibido, con lote, hoja y fila. Solo agrega; acceso restringido al ETL.';
COMMENT ON SCHEMA stg IS 'Datos tipados, limpios y sin duplicados, listos para el modelo. Se reconstruye en cada corrida.';
COMMENT ON SCHEMA cuarentena IS 'Filas rechazadas por reglas bloqueantes, con el motivo.';
COMMENT ON SCHEMA mart IS 'Vistas de análisis: una definición oficial por indicador.';
COMMENT ON SCHEMA util IS 'Funciones de limpieza usadas por el ETL.';
