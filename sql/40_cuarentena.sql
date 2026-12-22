-- Paso 4: cuarentena. Las filas que no cumplen lo mínimo no entran al modelo; quedan registradas con su motivo.
-- La cuarentena refleja el estado actual: se recalcula completa en cada corrida.
ALTER TABLE stg.liquidacion ADD COLUMN motivo TEXT;
UPDATE stg.liquidacion SET motivo = CASE
  WHEN es_subtotal THEN 'SUBTOTAL|Fila de subtotal por persona del Excel (se usa para conciliar, no se carga)'
  WHEN cedula IS NULL AND cedula_hash IS NULL THEN 'SIN_CEDULA|Fila sin cédula del asociado (total, subtotal o fila incompleta)'
  WHEN fecha IS NULL THEN 'FECHA_INVALIDA|La fecha del servicio no se pudo interpretar'
  WHEN fecha NOT BETWEEN '2023-01-01' AND '2027-12-31' THEN 'FECHA_FUERA_RANGO|Fecha fuera del calendario 2023-2027'
  WHEN valor_pagado IS NULL AND horas IS NULL AND cant_pedidos IS NULL THEN 'SIN_MEDIDAS|Fila sin valor pagado, horas ni pedidos'
END;

ALTER TABLE stg.turno ADD COLUMN motivo TEXT;
UPDATE stg.turno SET motivo = CASE
  WHEN id_disponibilidad IS NULL THEN 'SIN_LLAVE|Fila sin id_disponibilidad'
  WHEN fecha IS NULL THEN 'FECHA_INVALIDA|El turno no tiene fecha de inicio interpretable'
  WHEN fecha NOT BETWEEN '2023-01-01' AND '2027-12-31' THEN 'FECHA_FUERA_RANGO|Fecha fuera del calendario 2023-2027'
  WHEN horas_ejecutadas < 0 OR horas_ejecutadas > 24 THEN 'HORAS_INVALIDAS|Horas ejecutadas fuera de 0-24'
END;

ALTER TABLE stg.pedido ADD COLUMN motivo TEXT;
UPDATE stg.pedido SET motivo = CASE
  WHEN codigo_pedido IS NULL OR codigo_pedido = '' THEN 'SIN_LLAVE|Fila sin código de pedido'
  WHEN length(codigo_pedido) > 40 THEN 'LLAVE_INVALIDA|Código de pedido de más de 40 caracteres'
  WHEN fecha IS NULL THEN 'FECHA_INVALIDA|El pedido no tiene fecha interpretable'
  WHEN fecha NOT BETWEEN '2023-01-01' AND '2027-12-31' THEN 'FECHA_FUERA_RANGO|Fecha fuera del calendario 2023-2027'
  WHEN pdv_texto ~ 'TIENDA PRUEBA' THEN 'PRUEBA|Pedido de la tienda de prueba de la plataforma'
END;

DELETE FROM cuarentena.fila WHERE tabla_raw IN ('raw.liq_quincenal', 'raw.liq_quincenal_2024_domi', 'raw.liq_quincenal_2024_alis',
                                                'raw.liq_quincenal_2024_total',
                                                'raw.allocator', 'raw.pedidos_wuala', 'raw.pedidos_explat', 'raw.json_pedidos_wuala',
                                                'raw.json_turnos_allocator', 'raw.json_liquidacion_plataforma');
INSERT INTO cuarentena.fila (corrida_id, lote_id, tabla_raw, hoja, fila, regla, motivo)
SELECT {{corrida_id}}, lote_id, tabla_raw, hoja, fila, split_part(motivo, '|', 1), split_part(motivo, '|', 2)
FROM (SELECT lote_id, tabla_raw, hoja, fila, motivo FROM stg.liquidacion WHERE motivo IS NOT NULL
      UNION ALL SELECT lote_id, tabla_raw, hoja, fila, motivo FROM stg.turno WHERE motivo IS NOT NULL
      UNION ALL SELECT lote_id, tabla_raw, hoja, fila, motivo FROM stg.pedido WHERE motivo IS NOT NULL) q;
