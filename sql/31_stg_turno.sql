-- Paso 3: turnos del Allocator (todas las variantes de la exportación)
-- La tabla JSON del Allocator solo existe cuando ha publicado; se crea vacía para que el paso corra igual
CREATE TABLE IF NOT EXISTS raw.json_turnos_allocator (
  lote_id integer NOT NULL REFERENCES dw.meta_lote(lote_id) ON DELETE CASCADE,
  hoja varchar(120) NOT NULL, fila integer NOT NULL, datos jsonb NOT NULL,
  PRIMARY KEY (lote_id, hoja, fila));
DROP TABLE IF EXISTS stg.turno;
CREATE TABLE stg.turno AS
SELECT r.lote_id, r.hoja, r.fila, 'raw.allocator'::text AS tabla_raw,
       util.num(d->>'id_disponibilidad')::bigint AS id_disponibilidad,
       util.cedula(d->>'cedula_asocoiado') AS cedula, util.hash_cedula(d->>'cedula_asocoiado') AS cedula_hash,
       util.limpio(d->>'nombre_asociados') AS nombre,
       util.cliente(d->>'comercio', l.ubicacion, d->>'p_venta') AS cliente,
       util.clave_pdv(util.cliente(d->>'comercio', l.ubicacion, d->>'p_venta'), coalesce(d->>'p_venta', d->>'codigo_tienda')) AS codigo_pdv,
       util.limpio(d->>'p_venta') AS pdv_texto, util.limpio(d->>'ciudad') AS ciudad,
       util.limpio(d->>'regional') AS regional, util.cedula(d->>'cod_centro_costos') AS cod_centro_costos,
       util.servicio(d->>'servicios') AS servicio, util.programa(l.ubicacion, d->>'p_venta') AS programa,
       left(util.limpio(d->>'tipo_disponibilidad'), 15) AS tipo_disponibilidad, left(util.limpio(d->>'estado'), 30) AS estado,
       util.momento(d->>'fecha_de_inicio', d->>'hora_de_inicio') AS ts_inicio_programado,
       util.momento(d->>'fecha_de_finalizacion', d->>'hora_de_finalizacion') AS ts_fin_programado,
       util.momento(d->>'fecha_de_inicio_real', d->>'hora_de_inicio_real') AS ts_inicio_real,
       util.momento(d->>'fecha_de_finalizacion_real', d->>'hora_de_finalizacion_real') AS ts_fin_real,
       util.horas(d->>'total_horas_programadas') AS horas_prog_excel,
       coalesce(util.horas(d->>'total_horas_ejecutadas'), util.horas(d->>'ejecutadas'), util.horas(d->>'cantidad_horas_reales')) AS horas_ejecutadas,
       util.horas(d->>'horas_diurnas') AS horas_diurnas, util.horas(d->>'horas_nocturnas') AS horas_nocturnas,
       util.horas(d->>'tiempo_de_mas') AS horas_de_mas,
       util.num(d->>'valor_final_total_horas') AS valor_total_horas,
       CASE WHEN util.si(d->>'proveedor_exter') THEN 'PROVEEDOR_EXTERNO' WHEN util.si(d->>'dependiente') THEN 'DEPENDIENTE' END AS vinculo,
       coalesce(p.prioridad, 0) + CASE WHEN d ? 'valor_final_total_horas' THEN 5 ELSE 0 END AS prioridad,
       l.recibido_en, l.sistema_origen
FROM raw.allocator r
CROSS JOIN LATERAL (SELECT r.datos AS d) x
JOIN dw.meta_lote l ON l.lote_id = r.lote_id AND l.estado_carga NOT IN ('REEMPLAZADO', 'RECHAZADO')
LEFT JOIN control.lote_prioridad p ON p.lote_id = r.lote_id
UNION ALL
-- Turnos limpios y valorados por la plataforma de liquidación (contratos/turnos_allocator.v1.json).
-- Traen cedula_hash, nunca la cédula; las horas ya vienen calculadas (tolerancia de llegada tarde incluida).
SELECT r.lote_id, r.hoja, r.fila, 'raw.json_turnos_allocator',
       (d->>'id_disponibilidad')::bigint, NULL, d->>'cedula_hash', NULL,
       util.cliente(d->>'comercio', NULL, d->>'punto_venta'), util.clave_pdv(util.cliente(d->>'comercio', NULL, d->>'punto_venta'), d->>'punto_venta'),
       util.limpio(d->>'punto_venta'), util.limpio(d->>'ciudad'), NULL, NULL,
       d->>'servicio', util.programa(NULL, d->>'punto_venta'),
       left(util.limpio(d->>'tipo_disponibilidad'), 15), left(util.limpio(d->>'estado'), 30),
       (d->>'inicio_programado')::timestamptz AT TIME ZONE 'America/Bogota', (d->>'fin_programado')::timestamptz AT TIME ZONE 'America/Bogota',
       (d->>'inicio_real')::timestamptz AT TIME ZONE 'America/Bogota', (d->>'fin_real')::timestamptz AT TIME ZONE 'America/Bogota',
       NULL, (d->>'horas_ejecutadas')::numeric, NULL, NULL, NULL, (d->>'valor_total_horas')::numeric, NULL,
       coalesce(p.prioridad, 0), l.recibido_en, l.sistema_origen
FROM raw.json_turnos_allocator r
CROSS JOIN LATERAL (SELECT r.datos AS d) x
JOIN dw.meta_lote l ON l.lote_id = r.lote_id AND l.estado_carga NOT IN ('REEMPLAZADO', 'RECHAZADO')
LEFT JOIN control.lote_prioridad p ON p.lote_id = r.lote_id;
ALTER TABLE stg.turno ADD COLUMN fecha DATE, ADD COLUMN horas_programadas NUMERIC(6,2);
-- Algunas fechas de fin vienen mal digitadas en el Excel (p. ej. año 2050) y dan miles de horas:
-- las duraciones que no caben en NUMERIC(6,2) (10.000 h o más) quedan sin dato en vez de tumbar la corrida.
UPDATE stg.turno SET fecha = coalesce(ts_inicio_programado::date, ts_inicio_real::date),
  horas_programadas = (SELECT CASE WHEN abs(h) < 9999.995 THEN h END FROM (SELECT coalesce(horas_prog_excel,
     round((extract(epoch FROM ts_fin_programado - ts_inicio_programado
            + CASE WHEN ts_fin_programado < ts_inicio_programado THEN interval '1 day' ELSE interval '0' END) / 3600)::numeric, 2)) AS h) x);
-- Mismo criterio para las demás horas que van a columnas NUMERIC(6,2) de fact_turno
UPDATE stg.turno SET
  horas_ejecutadas = CASE WHEN abs(horas_ejecutadas) < 9999.995 THEN horas_ejecutadas END,
  horas_diurnas    = CASE WHEN abs(horas_diurnas)    < 9999.995 THEN horas_diurnas END,
  horas_nocturnas  = CASE WHEN abs(horas_nocturnas)  < 9999.995 THEN horas_nocturnas END,
  horas_de_mas     = CASE WHEN abs(horas_de_mas)     < 9999.995 THEN horas_de_mas END
WHERE abs(horas_ejecutadas) >= 9999.995 OR abs(horas_diurnas) >= 9999.995
   OR abs(horas_nocturnas) >= 9999.995 OR abs(horas_de_mas) >= 9999.995;
-- Valor total de horas negativo: dato imposible en la hoja Allocator de los Facturador 2.0 (p. ej. −21.770 millones
-- en la tienda 340, may-2026). El turno se conserva; el valor queda sin dato (regla VAL-03).
UPDATE stg.turno SET valor_total_horas = NULL WHERE valor_total_horas < 0;
CREATE INDEX ON stg.turno (id_disponibilidad);
