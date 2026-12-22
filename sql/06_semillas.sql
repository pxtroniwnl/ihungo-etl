-- Miembros "desconocido" (-1) y catálogos fijos. Idempotente.
SET search_path = dw;
INSERT INTO dim_fecha (fecha_id, fecha, anio, mes, dia_semana, semana_operativa, quincena_corte, quincena_inicio, quincena_fin, tipo_dia, es_festivo)
VALUES (-1, '1900-01-01', 1900, 1, 'N/A', 0, 'N/A', '1900-01-01', '1900-01-01', 'N/A', false) ON CONFLICT DO NOTHING;
INSERT INTO dim_cliente (cliente_id, cod_comercio, comercio, activo) VALUES (-1, 'N/A', 'DESCONOCIDO', false) ON CONFLICT DO NOTHING;
INSERT INTO dim_pdv (pdv_id, codigo_pdv, tienda, es_virtual, vigente_desde, vigente_hasta)
VALUES (-1, 'N/A', 'PDV DESCONOCIDO', false, '1900-01-01', '9999-12-31') ON CONFLICT DO NOTHING;
INSERT INTO dim_programa (programa_id, programa, modelo_cobro, esquema_pago) VALUES
 (-1, 'N/A', 'N/A', 'N/A'),
 (1, 'ESTACIONES', 'GARANTIZADO', 'QUINCENAL'),
 (2, 'FLASH', 'POR_PEDIDO_HORA', 'QUINCENAL'),
 (3, 'PEDIDOS_DEMANDA', 'POR_PEDIDO', 'QUINCENAL'),
 (4, 'RESTAURANTES', 'GARANTIZADO', 'SEMANAL'),
 (5, 'OLIMPICA_360', 'GARANTIZADO', 'SEMANAL'),
 (6, 'EJE_OCCIDENTE', 'GARANTIZADO', 'SEMANAL'),
 (7, 'VEHICULOS_APOYO', 'POR_SERVICIO', 'QUINCENAL'),
 (8, 'ESPECIALES', 'POR_SERVICIO', 'SEMANAL'),
 -- Líneas que solo aparecen en facturación (HISTORICO FACTURACION)
 (9, 'EASY_TRACK', 'POR_PEDIDO', 'N/A'),
 (10, 'BPO', 'MENSUALIDAD', 'N/A'),
 (11, 'CALL_CENTER', 'POR_SERVICIO', 'N/A'),
 (12, 'PERSONAL_FIJO', 'MENSUALIDAD', 'N/A')
ON CONFLICT DO NOTHING;
INSERT INTO dim_servicio (servicio_id, servicio, rol) VALUES
 (-1, 'N/A', 'N/A'), (1, 'MOTO', 'DOMICILIARIO'), (2, 'CARRO', 'DOMICILIARIO'), (3, 'ALISTADOR', 'ALISTADOR')
ON CONFLICT DO NOTHING;
INSERT INTO dim_asociado (asociado_id, cedula_hash, nombre) VALUES (-1, repeat('0', 64), 'DESCONOCIDO') ON CONFLICT DO NOTHING;
INSERT INTO dim_tarifa (tarifa_id, cod_comercio, programa, servicio, tipo_dia, jornada, vigente_desde, vigente_hasta)
VALUES (-1, 'N/A', 'N/A', 'N/A', 'N/A', 'N/A', '1900-01-01', '9999-12-31') ON CONFLICT DO NOTHING;
INSERT INTO dim_cliente (cod_comercio, comercio, activo) VALUES
 ('OLIMPICA', 'OLIMPICA', true), ('ETICOS', 'ETICOS', true), ('CRUZVERDE', 'CRUZ VERDE', true),
 ('SALVATORS', 'SALVATORS', true), ('HOTPUNTO', 'HOT PUNTO MULTIPLE', true), ('IQVIA', 'IQVIA', true),
 ('CMXSAS', 'CMXSAS', true)
ON CONFLICT (cod_comercio) DO NOTHING;
