# Esquema del modelo dimensional (fuente única para el diagrama, el diccionario y el DDL).
# Cada columna: (nombre, tipo, llave, descripción, regla/ejemplo, clasificación)
# llave: PK, FK>tabla, NK (llave natural única), '' ; clasificación: INT (interna), CONF (confidencial), PII (restringida)

T = {}

def tabla(nombre, tipo, eli5, grano, origen, dueno, cols):
    T[nombre] = dict(tipo=tipo, eli5=eli5, grano=grano, origen=origen, dueno=dueno, cols=cols)

META = [
    ("lote_id", "INTEGER", "FK>meta_lote", "Lote (archivo, JSON o llamada a API) del que salió la fila", "Linaje obligatorio", "INT"),
    ("sistema_origen", "VARCHAR(30)", "", "Sistema que generó el dato", "DRIVE_EXCEL | APP_WUALA | ALLOCATOR", "INT"),
    ("id_origen", "VARCHAR(80)", "", "Identificador del registro en su sistema de origen", "Ej. id del JSON", "INT"),
    ("hoja_origen", "VARCHAR(120)", "", "Hoja del Excel o ruta dentro del JSON de origen", "Ej. 'Info - QUINCENAL' o '$.pedidos'", "INT"),
    ("fila_origen", "INTEGER", "", "Fila del Excel o posición del registro en el lote", "> 0", "INT"),
    ("cargado_en", "TIMESTAMP", "", "Momento de la primera carga en la base", "Hora de Bogotá", "INT"),
    ("actualizado_en", "TIMESTAMP", "", "Momento de la última actualización de la fila", ">= cargado_en", "INT"),
]

tabla("dim_fecha", "Dimensión",
      "Un calendario: una fila por día que dice en qué semana, quincena y tipo de día cae.",
      "1 fila = 1 día", "Generada por código + hoja 'Parametros' de los facturadores (festivos y cortes)",
      "Facturación", [
    ("fecha_id", "INTEGER", "PK", "Llave del día en formato AAAAMMDD", "20261210", "INT"),
    ("fecha", "DATE", "NK", "Fecha calendario", "2026-12-10", "INT"),
    ("anio", "SMALLINT", "", "Año calendario", "2024 a 2026", "INT"),
    ("mes", "SMALLINT", "", "Mes calendario", "1 a 12", "INT"),
    ("dia_semana", "VARCHAR(10)", "", "Nombre del día", "LUNES … DOMINGO", "INT"),
    ("semana_operativa", "SMALLINT", "", "Semana de pago/cobro usada por la operación", "1 a 53", "INT"),
    ("quincena_corte", "VARCHAR(20)", "", "Quincena de corte de Olímpica (26–10 y 11–25)", "'ENERO Q1' empieza el 26-dic", "INT"),
    ("quincena_inicio", "DATE", "", "Primer día de la quincena de corte", "2026-11-26", "INT"),
    ("quincena_fin", "DATE", "", "Último día de la quincena de corte", "2026-12-10", "INT"),
    ("tipo_dia", "VARCHAR(10)", "", "Tipo de día para tarifas", "ORDINARIO | DOMINICAL | FESTIVO", "INT"),
    ("es_festivo", "BOOLEAN", "", "Indica festivo nacional", "Según calendario oficial de Colombia", "INT"),
])

tabla("dim_cliente", "Dimensión",
      "La lista de empresas a las que se les presta el servicio, cada una escrita una sola vez.",
      "1 fila = 1 comercio", "TARIFARIO (COD MARCA, COD COMERCIO) y columna Comercio",
      "Comercial", [
    ("cliente_id", "INTEGER", "PK", "Llave sustituta del cliente", "Autonumérica", "INT"),
    ("cod_marca", "VARCHAR(10)", "", "Código de marca del tarifario", "501", "INT"),
    ("marca", "VARCHAR(60)", "", "Marca", "OLIMPICA", "INT"),
    ("cod_comercio", "VARCHAR(10)", "NK", "Código de comercio", "Único", "INT"),
    ("comercio", "VARCHAR(80)", "", "Nombre normalizado del comercio", "CUCINARE S.A.S", "INT"),
    ("activo", "BOOLEAN", "", "Cliente con operación vigente", "true/false", "INT"),
])

tabla("dim_pdv", "Dimensión",
      "La lista oficial de tiendas. Cada tienda queda escrita una sola vez, aunque en los Excel aparezca de 4 formas.",
      "1 fila = 1 punto de venta (versión vigente)", "Hoja 'Parametros', TARIFARIO y columnas p_venta / Punto de despacho",
      "Operaciones", [
    ("pdv_id", "INTEGER", "PK", "Llave sustituta del PDV", "Autonumérica; -1 = desconocido", "INT"),
    ("codigo_pdv", "VARCHAR(10)", "NK", "Código numérico de la tienda", "'130' para STO 130", "INT"),
    ("tienda", "VARCHAR(80)", "", "Nombre normalizado", "STO 130 GUADALUPE", "INT"),
    ("formato", "VARCHAR(10)", "", "Formato de tienda", "SAO | STO | SDO | ECONOMIA | VIRTUAL", "INT"),
    ("zona", "VARCHAR(30)", "", "Zona operativa", "ETCCTGZN01, MANGA", "INT"),
    ("ciudad", "VARCHAR(40)", "", "Ciudad", "CALI", "INT"),
    ("regional", "VARCHAR(30)", "", "Regional", "COSTA | OCCIDENTE | EJE CAFETERO", "INT"),
    ("cod_centro_costos", "VARCHAR(10)", "", "Centro de costos contable", "50108", "INT"),
    ("es_virtual", "BOOLEAN", "", "PDV lógico sin tienda física", "true para '013 - Flash'", "INT"),
    ("vigente_desde", "DATE", "NK", "Inicio de vigencia de esta versión (SCD2)", "", "INT"),
    ("vigente_hasta", "DATE", "", "Fin de vigencia (9999-12-31 si vigente)", "", "INT"),
])

tabla("dim_programa", "Dimensión",
      "El tipo de negocio. Cada programa cobra y paga con reglas distintas.",
      "1 fila = 1 línea de negocio", "Catálogo definido en el ETL a partir de carpetas y TARIFARIO",
      "Comercial", [
    ("programa_id", "SMALLINT", "PK", "Llave del programa", "", "INT"),
    ("programa", "VARCHAR(30)", "NK", "Nombre", "FLASH | PEDIDOS_X_DEMANDA | ESTACIONES | RESTAURANTES | VEHICULOS_APOYO | ESPECIALES", "INT"),
    ("modelo_cobro", "VARCHAR(20)", "", "Cómo se le cobra al cliente", "POR_PEDIDO | POR_HORA | MENSUALIDAD | MIXTO", "INT"),
    ("esquema_pago", "VARCHAR(20)", "", "Cada cuánto se paga al asociado", "SEMANAL | QUINCENAL", "INT"),
])

tabla("dim_servicio", "Dimensión",
      "Qué hace la persona: entrega en moto, entrega en carro o alista pedidos en tienda.",
      "1 fila = 1 servicio", "Columnas servicios / Cargo / Vehiculo", "Operaciones", [
    ("servicio_id", "SMALLINT", "PK", "Llave del servicio", "", "INT"),
    ("servicio", "VARCHAR(15)", "NK", "Servicio", "MOTO | CARRO | ALISTADOR", "INT"),
    ("rol", "VARCHAR(15)", "", "Rol", "DOMICILIARIO | ALISTADOR", "INT"),
])

tabla("dim_asociado", "Dimensión",
      "Las personas que trabajan. Es la única tabla con datos personales, y por eso tiene candado.",
      "1 fila = 1 persona", "Columnas Identificacion / cedula asocoiado / nombre", "Talento humano / Nómina", [
    ("asociado_id", "INTEGER", "PK", "Llave sustituta (la usan los hechos)", "Autonumérica", "INT"),
    ("cedula_hash", "CHAR(64)", "NK", "SHA-256 de la cédula con sal secreta", "Permite cruzar sin ver la cédula", "CONF"),
    ("cedula", "VARCHAR(15)", "", "Número de documento", "Solo rol nómina", "PII"),
    ("nombre", "VARCHAR(120)", "", "Nombre completo normalizado", "Solo rol nómina", "PII"),
    ("cargo", "VARCHAR(20)", "", "Cargo", "DOMICILIARIO | ALISTADOR", "INT"),
    ("vinculo", "VARCHAR(20)", "", "Tipo de vínculo", "DEPENDIENTE | PROVEEDOR_EXTERNO", "CONF"),
    ("ciudad_base", "VARCHAR(40)", "", "Ciudad donde opera", "", "INT"),
    ("primer_turno", "DATE", "", "Fecha del primer turno registrado", "Para rotación", "INT"),
    ("ultimo_turno", "DATE", "", "Fecha del último turno registrado", "Para rotación", "INT"),
])

tabla("dim_tarifa", "Dimensión",
      "La lista de precios, con fechas. Dice cuánto valía un pedido o una hora en un día dado.",
      "1 fila = 1 combinación comercio × programa × servicio × tipo de día × jornada, por periodo de vigencia",
      "Hojas TARIFARIO y 'Maestro negociaciones' de los Facturador 2.0", "Comercial / Facturación", [
    ("tarifa_id", "INTEGER", "PK", "Llave sustituta de la versión de tarifa", "", "INT"),
    ("cod_comercio", "VARCHAR(10)", "", "Comercio al que aplica", "", "INT"),
    ("programa", "VARCHAR(30)", "", "Programa al que aplica", "", "INT"),
    ("servicio", "VARCHAR(15)", "", "Servicio al que aplica", "", "INT"),
    ("tipo_dia", "VARCHAR(10)", "", "Tipo de día", "ORDINARIO | DOMINICAL | FESTIVO", "INT"),
    ("jornada", "VARCHAR(10)", "", "Jornada", "DIURNA | NOCTURNA", "INT"),
    ("valor_pedido", "NUMERIC(12,2)", "", "Valor por pedido (COP)", ">= 0", "CONF"),
    ("pedidos_garantizados_hora", "NUMERIC(6,2)", "", "Pedidos garantizados por hora", ">= 0", "CONF"),
    ("valor_hora", "NUMERIC(12,2)", "", "Valor por hora diurna (COP)", ">= 0", "CONF"),
    ("valor_hora_nocturna", "NUMERIC(12,2)", "", "Valor por hora nocturna (COP)", ">= 0", "CONF"),
    ("km_base", "NUMERIC(6,2)", "", "Km incluidos en el valor del pedido", ">= 0", "CONF"),
    ("valor_km_adicional", "NUMERIC(12,2)", "", "Valor por km adicional (COP)", ">= 0", "CONF"),
    ("minutos_espera", "SMALLINT", "", "Minutos de espera incluidos", ">= 0", "CONF"),
    ("valor_quincena", "NUMERIC(14,2)", "", "Valor fijo por quincena (alistadores)", ">= 0", "CONF"),
    ("horas_garantizadas_quincena", "NUMERIC(6,2)", "", "Horas pactadas por usuario y quincena", "Ej. 96", "CONF"),
    ("vigente_desde", "DATE", "", "Inicio de vigencia (SCD2)", "", "INT"),
    ("vigente_hasta", "DATE", "", "Fin de vigencia; 9999-12-31 si vigente", "No se solapan", "INT"),
])

tabla("meta_lote", "Metadatos",
      "El registro de cada entrega de datos (un Excel, un JSON o una llamada a una API): de dónde vino, con qué contrato y si se cargó bien.",
      "1 fila = 1 lote recibido", "Generada por el ETL al recibir cada lote", "Gobierno de datos", [
    ("lote_id", "INTEGER", "PK", "Llave del lote", "", "INT"),
    ("tipo_fuente", "VARCHAR(10)", "", "Formato del lote", "EXCEL | JSON | API | CSV", "INT"),
    ("sistema_origen", "VARCHAR(30)", "", "Sistema que envía el lote", "DRIVE_EXCEL | APP_WUALA", "INT"),
    ("contrato", "VARCHAR(60)", "", "Contrato de datos que debe cumplir el lote", "pedidos_wuala", "INT"),
    ("contrato_version", "VARCHAR(10)", "", "Versión del contrato", "1.0.0", "INT"),
    ("ubicacion", "VARCHAR(400)", "", "Ruta del archivo o endpoint de la API", "G:\\Unidades compartidas\\…", "INT"),
    ("carpeta", "VARCHAR(120)", "", "Carpeta de origen (solo Excel)", "PAGO QUINCENAL", "INT"),
    ("sha256", "CHAR(64)", "NK", "Huella del contenido", "Detecta cambios y duplicados", "INT"),
    ("periodo_desde", "DATE", "", "Primer día que cubren los datos del lote", "", "INT"),
    ("periodo_hasta", "DATE", "", "Último día que cubren los datos del lote", ">= periodo_desde", "INT"),
    ("recibido_en", "TIMESTAMP", "", "Momento en que llegó o se modificó el lote", "", "INT"),
    ("version_regla", "VARCHAR(20)", "", "Versión según la regla de precedencia", "PAGO | CORRECCION | FORMULAS", "INT"),
    ("filas_recibidas", "INTEGER", "", "Registros que traía el lote", ">= 0", "INT"),
    ("filas_cargadas", "INTEGER", "", "Registros que entraron al modelo", "<= filas_recibidas", "INT"),
    ("filas_rechazadas", "INTEGER", "", "Registros enviados a cuarentena", ">= 0", "INT"),
    ("cargado_en", "TIMESTAMP", "", "Momento de carga", "", "INT"),
    ("estado_carga", "VARCHAR(15)", "", "Resultado", "PENDIENTE | EXTRAIDO | OK | OMITIDO | RECHAZADO | REEMPLAZADO", "INT"),
])

tabla("map_codigo_fuente", "Metadatos",
      "El traductor de códigos: cada sistema llama distinto a la misma tienda, cliente o persona, y esta tabla dice que todos son el mismo.",
      "1 fila = 1 código externo de un sistema, por periodo de vigencia", "Mantenida por el dueño del dato; el ETL propone códigos nuevos sin mapear", "Gobierno de datos", [
    ("mapeo_id", "INTEGER", "PK", "Llave del mapeo", "", "INT"),
    ("entidad", "VARCHAR(20)", "NK", "Dimensión a la que apunta el código", "PDV | CLIENTE | ASOCIADO | SERVICIO | PROGRAMA", "INT"),
    ("sistema_origen", "VARCHAR(30)", "NK", "Sistema dueño del código externo", "APP_WUALA | ALLOCATOR | CRUZ_VERDE_API", "INT"),
    ("codigo_externo", "VARCHAR(80)", "NK", "Código tal como lo envía el sistema", "'STO 130 GUADALUPE' o '130'", "INT"),
    ("id_interno", "INTEGER", "", "Llave de la dimensión a la que equivale", "pdv_id, cliente_id…", "INT"),
    ("nombre_externo", "VARCHAR(120)", "", "Nombre que usa el sistema de origen", "", "INT"),
    ("vigente_desde", "DATE", "NK", "Inicio de la equivalencia", "", "INT"),
    ("vigente_hasta", "DATE", "", "Fin de la equivalencia", "9999-12-31 si sigue vigente", "INT"),
    ("estado", "VARCHAR(12)", "", "Estado del mapeo", "PROPUESTO | APROBADO", "INT"),
    ("aprobado_por", "VARCHAR(60)", "", "Rol que aprobó la equivalencia", "Responsable de datos", "INT"),
])

tabla("fact_pedido", "Hecho",
      "Cada pedido entregado (o intentado): cuándo, dónde, quién lo llevó, cuánto tardó y cuánto se cobró.",
      "1 fila = 1 pedido (codigo_pedido)", "Sheet1 / Info / Detallado de Facturadores y Pedidos x Demanda; App.Wuala; Easy Track",
      "Operaciones", [
    ("pedido_id", "BIGINT", "PK", "Llave sustituta", "", "INT"),
    ("codigo_pedido", "VARCHAR(40)", "NK", "Código del pedido en Wuala", "WUALA134550 | 6201536", "INT"),
    ("fecha_id", "INTEGER", "FK>dim_fecha", "Día de creación del pedido", "", "INT"),
    ("cliente_id", "INTEGER", "FK>dim_cliente", "Cliente", "", "INT"),
    ("pdv_id", "INTEGER", "FK>dim_pdv", "Tienda que despacha", "", "INT"),
    ("programa_id", "SMALLINT", "FK>dim_programa", "Programa", "", "INT"),
    ("servicio_id", "SMALLINT", "FK>dim_servicio", "Servicio de entrega", "MOTO | CARRO", "INT"),
    ("asociado_id", "INTEGER", "FK>dim_asociado", "Domiciliario que entregó", "Rol: motorizado", "INT"),
    ("asociado_alistador_id", "INTEGER", "FK>dim_asociado", "Alistador que preparó", "Rol: alistador; puede ser nulo", "INT"),
    ("tarifa_id", "INTEGER", "FK>dim_tarifa", "Tarifa vigente aplicada", "", "INT"),
    ("fuente", "VARCHAR(20)", "", "Sistema de origen", "APP_WUALA | EASY_TRACK | DEMANDA", "INT"),
    ("ts_creacion_cliente", "TIMESTAMP", "", "Creación en el sistema del cliente", "", "INT"),
    ("ts_creacion_wuala", "TIMESTAMP", "", "Creación en Wuala", "", "INT"),
    ("ts_inicio_picking", "TIMESTAMP", "", "Inicio de alistamiento", "", "INT"),
    ("ts_fin_picking", "TIMESTAMP", "", "Fin de alistamiento", ">= inicio", "INT"),
    ("ts_inicio_tracking", "TIMESTAMP", "", "Salida a ruta", "", "INT"),
    ("ts_fin_tracking", "TIMESTAMP", "", "Entrega", ">= inicio", "INT"),
    ("ts_promesa", "TIMESTAMP", "", "Hora prometida al cliente final", "", "INT"),
    ("minutos_totales", "NUMERIC(8,2)", "", "Minutos de creación a entrega", "0 a 1440", "INT"),
    ("franja_programada", "VARCHAR(15)", "", "Franja de entrega", "11:00 - 11:59", "INT"),
    ("canal", "VARCHAR(30)", "", "Canal de venta", "", "INT"),
    ("tipo_orden", "VARCHAR(40)", "", "Tipo de orden", "Integracion Babel | Wuala Web Mensajeria", "INT"),
    ("metodo_pago", "VARCHAR(20)", "", "Método de pago del cliente final", "EFECTIVO | DATAFONO …", "INT"),
    ("km_recorridos", "NUMERIC(8,2)", "", "Km del recorrido", ">= 0", "INT"),
    ("km_adicionales", "NUMERIC(8,2)", "", "Km sobre el km base de la tarifa", ">= 0", "INT"),
    ("cant_items", "INTEGER", "", "Ítems del pedido", ">= 0", "INT"),
    ("peso_kg", "NUMERIC(8,2)", "", "Peso del pedido", ">= 0", "INT"),
    ("es_cancelado", "BOOLEAN", "", "Pedido cancelado", "", "INT"),
    ("es_transferido", "BOOLEAN", "", "Pedido transferido a otro asociado", "", "INT"),
    ("es_alta_demanda", "BOOLEAN", "", "Cobrado con recargo de alta demanda", "", "INT"),
    ("valor_factura_cliente", "NUMERIC(14,2)", "", "Valor de la compra del cliente final (por confirmar)", ">= 0", "CONF"),
    ("valor_garantia", "NUMERIC(12,2)", "", "Garantía cobrada por pedido", ">= 0", "CONF"),
    ("valor_pedido", "NUMERIC(12,2)", "", "Valor base del pedido", ">= 0", "CONF"),
    ("valor_alta_demanda", "NUMERIC(12,2)", "", "Recargo de alta demanda", ">= 0", "CONF"),
    ("valor_a_cobrar", "NUMERIC(12,2)", "", "Total a cobrar al cliente por el pedido", "= base + alta demanda", "CONF"),
] + META)

tabla("fact_turno", "Hecho",
      "Cada turno de trabajo: a qué hora debía empezar y terminar la persona, a qué hora lo hizo de verdad, y cuánto vale ese tiempo.",
      "1 fila = 1 turno del Allocator (id_disponibilidad)", "Hojas Allocator de Facturadores, Informes Explat y Allocator, Revisión de horas",
      "Operaciones", [
    ("turno_id", "BIGINT", "PK", "Llave sustituta", "", "INT"),
    ("id_disponibilidad", "BIGINT", "NK", "Id del turno en Allocator", "648727", "INT"),
    ("fecha_id", "INTEGER", "FK>dim_fecha", "Día del turno", "", "INT"),
    ("cliente_id", "INTEGER", "FK>dim_cliente", "Cliente", "", "INT"),
    ("pdv_id", "INTEGER", "FK>dim_pdv", "Tienda", "", "INT"),
    ("programa_id", "SMALLINT", "FK>dim_programa", "Programa", "", "INT"),
    ("servicio_id", "SMALLINT", "FK>dim_servicio", "Servicio", "", "INT"),
    ("asociado_id", "INTEGER", "FK>dim_asociado", "Persona del turno", "", "INT"),
    ("tarifa_id", "INTEGER", "FK>dim_tarifa", "Tarifa vigente", "", "INT"),
    ("tipo_disponibilidad", "VARCHAR(15)", "", "Tipo", "PROGRAMADA | APOYO", "INT"),
    ("estado", "VARCHAR(30)", "", "Estado del turno", "TERMINADO_SIN_NOVEDAD | EN_ESPERA_ACEPTACION …", "INT"),
    ("ts_inicio_programado", "TIMESTAMP", "", "Inicio programado", "", "INT"),
    ("ts_fin_programado", "TIMESTAMP", "", "Fin programado", "> inicio", "INT"),
    ("ts_inicio_real", "TIMESTAMP", "", "Inicio real", "", "INT"),
    ("ts_fin_real", "TIMESTAMP", "", "Fin real", "", "INT"),
    ("horas_programadas", "NUMERIC(6,2)", "", "Horas programadas", "0 a 24", "INT"),
    ("horas_ejecutadas", "NUMERIC(6,2)", "", "Horas ejecutadas válidas", "0 a 24", "INT"),
    ("horas_diurnas", "NUMERIC(6,2)", "", "Horas en jornada diurna", "diurnas + nocturnas = ejecutadas", "INT"),
    ("horas_nocturnas", "NUMERIC(6,2)", "", "Horas en jornada nocturna", "", "INT"),
    ("horas_de_mas", "NUMERIC(6,2)", "", "Tiempo ejecutado por encima de lo programado", ">= 0", "INT"),
    ("valor_hora_aplicado", "NUMERIC(12,2)", "", "Valor hora usado", "Desde dim_tarifa", "CONF"),
    ("valor_total_horas", "NUMERIC(14,2)", "", "Valor de las horas del turno", ">= 0", "CONF"),
] + META)

tabla("fact_liquidacion", "Hecho",
      "Lo que se le pagó a cada persona, por día y por tienda.",
      "1 fila = 1 asociado × 1 día × 1 PDV × 1 programa", "Carpetas PAGO* de Liquidaciones y hojas ALISTADORES/MOTOS/CARROS de los facturadores",
      "Nómina / Liquidaciones", [
    ("liquidacion_id", "BIGINT", "PK", "Llave sustituta", "", "INT"),
    ("fecha_id", "INTEGER", "FK>dim_fecha", "Día liquidado", "", "INT"),
    ("cliente_id", "INTEGER", "FK>dim_cliente", "Cliente", "", "INT"),
    ("pdv_id", "INTEGER", "FK>dim_pdv", "Tienda", "", "INT"),
    ("programa_id", "SMALLINT", "FK>dim_programa", "Programa", "", "INT"),
    ("servicio_id", "SMALLINT", "FK>dim_servicio", "Servicio", "", "INT"),
    ("asociado_id", "INTEGER", "FK>dim_asociado", "Persona pagada", "", "INT"),
    ("tarifa_id", "INTEGER", "FK>dim_tarifa", "Tarifa vigente", "", "INT"),
    ("periodo_pago", "VARCHAR(20)", "", "Semana o quincena de pago", "'2026-S24' | '2026-06-Q1'", "INT"),
    ("horas", "NUMERIC(6,2)", "", "Horas liquidadas", "0 a 24", "INT"),
    ("cant_pedidos", "INTEGER", "", "Pedidos liquidados", ">= 0", "INT"),
    ("km_adicionales", "NUMERIC(8,2)", "", "Km adicionales pagados", ">= 0", "INT"),
    ("valor_horas", "NUMERIC(14,2)", "", "Valor por horas", ">= 0", "CONF"),
    ("valor_pedidos", "NUMERIC(14,2)", "", "Valor por pedidos (producción)", ">= 0", "CONF"),
    ("valor_km_adicional", "NUMERIC(14,2)", "", "Valor por km adicionales", ">= 0", "CONF"),
    ("valor_especiales", "NUMERIC(14,2)", "", "Pedidos especiales y adicionales", ">= 0", "CONF"),
    ("valor_descuentos", "NUMERIC(14,2)", "", "Descuentos (p. ej. droguería)", "<= 0", "CONF"),
    ("definicion", "VARCHAR(15)", "", "Regla aplicada", "GARANTIZADO | PRODUCCION", "INT"),
    ("valor_pagado", "NUMERIC(14,2)", "", "Valor final pagado del día", "Cuadra con 'Total a pagar' ±1 COP", "CONF"),
] + META)

tabla("fact_facturacion", "Hecho",
      "Lo que se le cobró a cada cliente, por tienda, periodo y concepto (pedidos, horas, mensualidad…).",
      "1 fila = 1 cliente × 1 PDV × 1 periodo × 1 concepto", "Hojas A FACTURAR, Consolidado, 'Facturación <mes>' y Tabla de Pedidos x Demanda",
      "Facturación", [
    ("facturacion_id", "BIGINT", "PK", "Llave sustituta", "", "INT"),
    ("fecha_id", "INTEGER", "FK>dim_fecha", "Primer día del periodo facturado", "", "INT"),
    ("cliente_id", "INTEGER", "FK>dim_cliente", "Cliente", "", "INT"),
    ("pdv_id", "INTEGER", "FK>dim_pdv", "Tienda", "", "INT"),
    ("programa_id", "SMALLINT", "FK>dim_programa", "Programa", "", "INT"),
    ("servicio_id", "SMALLINT", "FK>dim_servicio", "Servicio (si aplica)", "Puede ser 'NO APLICA'", "INT"),
    ("tarifa_id", "INTEGER", "FK>dim_tarifa", "Tarifa vigente", "", "INT"),
    ("periodo_inicio", "DATE", "", "Inicio del periodo facturado", "", "INT"),
    ("periodo_fin", "DATE", "", "Fin del periodo facturado", ">= inicio", "INT"),
    ("concepto", "VARCHAR(30)", "", "Concepto de cobro", "PEDIDOS | HORAS | MENSUALIDAD | ALTA_DEMANDA | BONIFICACION | AIU | ADMIN | VEHICULO_APOYO", "INT"),
    ("unidad", "VARCHAR(10)", "", "Unidad de la cantidad", "PEDIDO | HORA | DIA | MES", "INT"),
    ("cantidad", "NUMERIC(12,2)", "", "Cantidad facturada", ">= 0", "INT"),
    ("valor_unitario", "NUMERIC(12,2)", "", "Precio unitario", ">= 0", "CONF"),
    ("valor", "NUMERIC(14,2)", "", "Valor facturado del concepto", "Cuadra con 'Total a cobrar' ±1 COP", "CONF"),
    ("dias_ejecutados", "SMALLINT", "", "Días del periodo con operación", "0 a 31", "INT"),
    ("dias_festivos", "SMALLINT", "", "Festivos del periodo", "0 a 31", "INT"),
] + META)

tabla("dim_proveedor", "Dimensión",
      "Las empresas que prestan el servicio de entrega en las tiendas (Wuala y otros operadores).",
      "1 fila = 1 proveedor", "Matriz 'TIENDAS POR PROVEEDOR.xlsx' (columna Proveedor servicio usuario)",
      "Operaciones", [
    ("proveedor_id", "INTEGER", "PK", "Llave sustituta del proveedor", "Autonumérica", "INT"),
    ("proveedor", "VARCHAR(40)", "NK", "Nombre normalizado del proveedor", "WUALA | ENTREGAS LOGISTICAS | SERGEM", "INT"),
])

tabla("pdv_proveedor", "Dimensión",
      "Qué proveedores atienden cada tienda y desde cuándo. Una tienda puede tener varios a la vez.",
      "1 fila = 1 tienda × 1 proveedor × 1 vigencia", "Matriz 'TIENDAS POR PROVEEDOR.xlsx' (scripts/maintenance/cargar_proveedores.py)",
      "Operaciones", [
    ("pdv_proveedor_id", "INTEGER", "PK", "Llave sustituta de la asignación", "Autonumérica", "INT"),
    ("codigo_pdv", "VARCHAR(10)", "NK", "Código de la tienda (el mismo de dim_pdv; sobrevive a sus versiones)", "'432' para SAO 432", "INT"),
    ("proveedor_id", "INTEGER", "NK", "Proveedor que atiende la tienda (apunta a dim_proveedor)", "Lo garantiza la carga", "INT"),
    ("vigente_desde", "DATE", "NK", "Fecha desde la que la matriz dice que el proveedor atiende la tienda", "Fecha de carga de la matriz", "INT"),
    ("vigente_hasta", "DATE", "", "Último día de la asignación; vacío si sigue vigente", "Se cierra cuando una matriz nueva ya no la trae", "INT"),
    ("fuente", "VARCHAR(80)", "", "Archivo de la matriz que creó la asignación", "TIENDAS POR PROVEEDOR.xlsx", "INT"),
    ("cargado_en", "TIMESTAMP", "", "Momento de la carga", "Hora de Bogotá", "INT"),
])

ORDEN_TOP = ["dim_cliente", "dim_programa", "dim_fecha", "dim_pdv"]
ORDEN_FACT = ["fact_pedido", "fact_turno", "fact_liquidacion", "fact_facturacion"]
ORDEN_BOT = ["dim_servicio", "dim_asociado", "dim_tarifa", "meta_lote"]
ORDEN_AUX = ["map_codigo_fuente", "dim_proveedor", "pdv_proveedor"]
