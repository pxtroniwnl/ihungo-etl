"""Genera la gobernanza como código desde el modelo:
   catalogo.sql  -> dominios, catálogo de tablas y columnas, glosario, contratos, reglas de calidad, políticas
   permisos.sql  -> roles de PostgreSQL y GRANT por columna según la clasificación INT / CONF / PII
Uso: python3 -I generar.py  (se corre en cada versión del modelo; el ETL lo aplica en el paso 0)."""
import sys, json, pathlib
AQUI = pathlib.Path(__file__).parent
sys.path.insert(0, str(AQUI.parent / "model"))
from esquema import T
from descripciones import D, FK, LINAJE

VERSION_MODELO = "2.2"
q = lambda s: "NULL" if s is None or s == "" else "'" + str(s).replace("'", "''") + "'"
larga = lambda t, n, d: D.get((t, n)) or FK.get(n) or LINAJE.get(n) or d

DOMINIOS = [
    ("Facturación", "Lo que se cobra a cada cliente por PDV y periodo.", "Líder de facturación", "Analista de facturación", "Equipo de datos/TI"),
    ("Liquidación", "Lo que se paga a cada asociado por día, PDV y programa.", "Líder de nómina/liquidaciones", "Analista de liquidaciones", "Equipo de datos/TI"),
    ("Operación", "Pedidos, turnos, tiendas y servicios: lo que pasó en la calle.", "Líder de operaciones", "Coordinador de operaciones", "Equipo de datos/TI"),
    ("Comercial", "Tarifas negociadas y líneas de negocio.", "Líder comercial", "Analista de facturación", "Equipo de datos/TI"),
    ("Metadatos", "Calendario, lotes de carga y equivalencias de códigos.", "Responsable de datos", "Equipo de datos", "Equipo de datos/TI"),
]
DOMINIO_TABLA = {
    "fact_facturacion": "Facturación", "dim_cliente": "Facturación",
    "fact_liquidacion": "Liquidación", "dim_asociado": "Liquidación",
    "fact_pedido": "Operación", "fact_turno": "Operación", "dim_pdv": "Operación", "dim_servicio": "Operación",
    "dim_tarifa": "Comercial", "dim_programa": "Comercial",
    "dim_proveedor": "Operación", "pdv_proveedor": "Operación",
    "meta_lote": "Metadatos", "map_codigo_fuente": "Metadatos", "dim_fecha": "Metadatos",
}
GLOSARIO = [
    ("Pedido entregado", "Pedido con hora de fin de tracking y no cancelado.", "es_cancelado = false AND ts_fin_tracking IS NOT NULL", "mart.vw_kpi_pdv_quincena", "Operación"),
    ("Tiempo total de entrega", "Minutos desde que el cliente crea el pedido hasta que se entrega.", "avg(minutos_totales) de pedidos entregados", "mart.vw_kpi_pdv_quincena", "Operación"),
    ("Cumplimiento de promesa", "Porcentaje de pedidos entregados a la hora prometida o antes.", "count(ts_fin_tracking <= ts_promesa) / count(*)", "mart.vw_kpi_pdv_quincena", "Operación"),
    ("Productividad por hora", "Pedidos entregados por cada hora ejecutada en un PDV.", "pedidos entregados / sum(horas_ejecutadas)", "mart.vw_kpi_pdv_quincena", "Operación"),
    ("Cumplimiento de horas garantizadas", "Horas ejecutadas frente a las horas garantizadas por contrato en la quincena.", "sum(horas_ejecutadas) / horas_garantizadas_quincena", "mart.vw_kpi_pdv_quincena", "Comercial"),
    ("Valor cobrado", "Total facturado al cliente en el periodo, sin IVA.", "sum(fact_facturacion.valor)", "mart.vw_margen", "Facturación"),
    ("Valor pagado", "Total liquidado a los asociados en el periodo.", "sum(fact_liquidacion.valor_pagado)", "mart.vw_margen", "Liquidación"),
    ("Margen operativo", "Diferencia entre lo cobrado y lo pagado por PDV y periodo.", "valor cobrado - valor pagado", "mart.vw_margen", "Facturación"),
    ("Quincena de corte", "Periodo de facturación de Olímpica: del 26 al 10 y del 11 al 25.", "dim_fecha.quincena_corte", None, "Metadatos"),
]
# (id, dimensión, descripción, tabla, severidad, umbral %, sql_total, sql_fallidas, dominio)
REGLAS = [
    ("UNI-01", "Unicidad", "Un codigo_pedido aparece una sola vez", "fact_pedido", "BLOQUEO", 0,
     "SELECT count(*) FROM dw.fact_pedido", "SELECT count(*) - count(DISTINCT codigo_pedido) FROM dw.fact_pedido", "Operación"),
    ("UNI-02", "Unicidad", "Un id_disponibilidad aparece una sola vez", "fact_turno", "BLOQUEO", 0,
     "SELECT count(*) FROM dw.fact_turno", "SELECT count(*) - count(DISTINCT id_disponibilidad) FROM dw.fact_turno", "Operación"),
    ("INT-01", "Integridad", "Pedidos con PDV no reconocido (miembro -1)", "fact_pedido", "ALERTA", 1,
     "SELECT count(*) FROM dw.fact_pedido", "SELECT count(*) FROM dw.fact_pedido WHERE pdv_id = -1", "Operación"),
    ("INT-02", "Integridad", "Pagos con asociado no reconocido (miembro -1)", "fact_liquidacion", "ALERTA", 1,
     "SELECT count(*) FROM dw.fact_liquidacion", "SELECT count(*) FROM dw.fact_liquidacion WHERE asociado_id = -1", "Liquidación"),
    ("COM-01", "Completitud", "Pedidos por demanda entregados sin valor a cobrar", "fact_pedido", "CUARENTENA", 0.5,
     "SELECT count(*) FROM dw.fact_pedido WHERE NOT es_cancelado AND fuente = 'DEMANDA'",
     "SELECT count(*) FROM dw.fact_pedido WHERE NOT es_cancelado AND fuente = 'DEMANDA' AND valor_a_cobrar IS NULL", "Facturación"),
    ("VAL-01", "Validez", "Horas ejecutadas por turno entre 0 y 24", "fact_turno", "CUARENTENA", 0,
     "SELECT count(*) FROM dw.fact_turno", "SELECT count(*) FROM dw.fact_turno WHERE horas_ejecutadas NOT BETWEEN 0 AND 24", "Operación"),
    ("VAL-02", "Validez", "Valores pagados no negativos", "fact_liquidacion", "CUARENTENA", 0,
     "SELECT count(*) FROM dw.fact_liquidacion", "SELECT count(*) FROM dw.fact_liquidacion WHERE valor_pagado < 0", "Liquidación"),
    ("VAL-03", "Validez", "Valor total de horas del turno no negativo (los negativos del Excel se cargan vacíos)", "fact_turno", "ALERTA", 0,
     "SELECT count(*) FROM stg.turno", "SELECT count(*) FROM stg.turno s JOIN raw.allocator r USING (lote_id, hoja, fila) WHERE util.num(r.datos->>'valor_final_total_horas') < 0", "Operación"),
    ("COM-03", "Completitud", "Meses con más de 5.000 pedidos de la app y ningún cancelado (exportación sin marcar cancelaciones)", "fact_pedido", "ALERTA", 0,
     "SELECT count(*) FROM (SELECT DISTINCT d.anio, d.mes FROM dw.fact_pedido f JOIN dw.dim_fecha d USING (fecha_id) WHERE f.fuente = 'APP_WUALA') x",
     "SELECT count(*) FROM (SELECT d.anio, d.mes FROM dw.fact_pedido f JOIN dw.dim_fecha d USING (fecha_id) WHERE f.fuente = 'APP_WUALA' GROUP BY 1, 2 HAVING count(*) > 5000 AND count(*) FILTER (WHERE f.es_cancelado) = 0) x", "Operación"),
    ("CON-03", "Consistencia", "Periodo de facturación de más de 35 días (cruzar de mes es normal: corte 26-10 / 11-25 y semanas)", "fact_facturacion", "ALERTA", 0,
     "SELECT count(*) FROM dw.fact_facturacion", "SELECT count(*) FROM dw.fact_facturacion WHERE periodo_fin - periodo_inicio > 35", "Facturación"),
    ("CON-01", "Consistencia", "La entrega no ocurre antes de la salida a ruta", "fact_pedido", "CUARENTENA", 0,
     "SELECT count(*) FROM dw.fact_pedido WHERE ts_inicio_tracking IS NOT NULL AND ts_fin_tracking IS NOT NULL",
     "SELECT count(*) FROM dw.fact_pedido WHERE ts_fin_tracking < ts_inicio_tracking", "Operación"),
    ("CON-02", "Consistencia", "Horas diurnas + nocturnas = horas ejecutadas (±0,05)", "fact_turno", "ALERTA", 1,
     "SELECT count(*) FROM dw.fact_turno WHERE horas_ejecutadas IS NOT NULL AND coalesce(horas_diurnas,0) + coalesce(horas_nocturnas,0) > 0",
     "SELECT count(*) FROM dw.fact_turno WHERE coalesce(horas_diurnas,0) + coalesce(horas_nocturnas,0) > 0 AND abs(coalesce(horas_diurnas,0) + coalesce(horas_nocturnas,0) - horas_ejecutadas) > 0.05", "Operación"),
    ("VIG-01", "Vigencia", "Tarifas sin vigencias solapadas para la misma combinación", "dim_tarifa", "BLOQUEO", 0,
     "SELECT count(*) FROM dw.dim_tarifa",
     "SELECT count(*) FROM dw.dim_tarifa a JOIN dw.dim_tarifa b ON a.tarifa_id < b.tarifa_id AND a.cod_comercio = b.cod_comercio AND a.programa = b.programa AND a.servicio = b.servicio AND a.tipo_dia = b.tipo_dia AND a.jornada = b.jornada AND a.vigente_desde <= b.vigente_hasta AND b.vigente_desde <= a.vigente_hasta", "Comercial"),
    ("CNC-01", "Conciliación", "Periodos cuyo total cargado no cuadra con el Excel", "fact_liquidacion", "BLOQUEO", 0,
     "SELECT count(*) FROM control.conciliacion WHERE tabla = 'fact_liquidacion'",
     "SELECT count(*) FROM control.conciliacion WHERE tabla = 'fact_liquidacion' AND NOT dentro_umbral", "Liquidación"),
    ("CNC-02", "Conciliación", "Facturas cuyo total cargado no cuadra con su hoja de control (Total Factura, DETALLE, Consolidado)",
     "fact_facturacion", "ALERTA", 5,
     "SELECT count(*) FROM control.conciliacion WHERE tabla = 'fact_facturacion'",
     "SELECT count(*) FROM control.conciliacion WHERE tabla = 'fact_facturacion' AND NOT dentro_umbral", "Facturación"),
    ("INT-03", "Integridad", "Valor facturado sin tienda reconocida (Olímpica factura varios conceptos por distrito)",
     "fact_facturacion", "ALERTA", 40,
     "SELECT count(*) FROM dw.fact_facturacion", "SELECT count(*) FROM dw.fact_facturacion WHERE pdv_id = -1", "Facturación"),
    ("COM-02", "Completitud", "Meses 2024 en adelante de un cliente con liquidación pero sin facturación", "fact_facturacion", "ALERTA", 0,
     "SELECT count(*) FROM (SELECT DISTINCT left(d.quincena_corte, 7), l.cliente_id FROM dw.fact_liquidacion l JOIN dw.dim_fecha d USING (fecha_id) WHERE d.fecha >= '2024-01-01') x",
     "SELECT count(*) FROM (SELECT DISTINCT left(d.quincena_corte, 7) m, l.cliente_id FROM dw.fact_liquidacion l JOIN dw.dim_fecha d USING (fecha_id) WHERE d.fecha >= '2024-01-01') x WHERE NOT EXISTS (SELECT 1 FROM dw.fact_facturacion f JOIN dw.dim_fecha d2 USING (fecha_id) WHERE f.cliente_id = x.cliente_id AND left(d2.quincena_corte, 7) = x.m)", "Facturación"),
    ("INT-04", "Integridad", "Tiendas de la matriz de proveedores que no existen en dim_pdv", "pdv_proveedor", "ALERTA", 5,
     "SELECT count(*) FROM dw.pdv_proveedor WHERE vigente_hasta IS NULL",
     "SELECT count(*) FROM dw.pdv_proveedor x WHERE vigente_hasta IS NULL AND NOT EXISTS (SELECT 1 FROM dw.dim_pdv p WHERE p.codigo_pdv = x.codigo_pdv)", "Operación"),
    ("OPO-01", "Oportunidad", "Lotes recibidos más de 3 días después del cierre del periodo", "meta_lote", "ALERTA", 10,
     "SELECT count(*) FROM dw.meta_lote WHERE periodo_hasta IS NOT NULL",
     "SELECT count(*) FROM dw.meta_lote WHERE recibido_en > periodo_hasta + interval '3 days'", "Metadatos"),
    ("CTR-01", "Validez", "Lotes rechazados por no cumplir su contrato", "meta_lote", "ALERTA", 5,
     "SELECT count(*) FROM dw.meta_lote", "SELECT count(*) FROM dw.meta_lote WHERE estado_carga = 'RECHAZADO'", "Metadatos"),
]
POLITICAS = [
    ("lector", "Consulta general: operación y conteos, sin valores de dinero ni datos personales.", "INT", "Dueño del dominio", "Semestral"),
    ("analista", "Análisis y regresiones: todo menos datos personales.", "INT,CONF", "Dueño del dominio", "Semestral"),
    ("datos_personales", "Nómina y cumplimiento legal: incluye cédula y nombre.", "INT,CONF,PII", "Responsable de datos + dueño de Liquidación", "Trimestral"),
    ("etl_carga", "Usuario técnico del ETL: escribe en todas las capas.", "INT,CONF,PII", "Custodio técnico", "Anual"),
    ("gobierno_admin", "Mantiene catálogo, contratos, reglas, mapeos e incidentes.", "INT", "Responsable de datos", "Anual"),
]
ORDEN_CLS = {"INT": 0, "CONF": 1, "PII": 2}

def catalogo():
    o = ["-- Generado por governance/generar.py desde esquema.py, descripciones.py y contracts/. No editar a mano.",
         "BEGIN;", "DELETE FROM gobierno.catalogo_columna; DELETE FROM gobierno.catalogo_tabla;"]
    for d in DOMINIOS:
        o.append(f"INSERT INTO gobierno.dominio (dominio, descripcion, dueno_rol, administrador_rol, custodio_rol) VALUES ({', '.join(map(q, d))})"
                 " ON CONFLICT (dominio) DO UPDATE SET descripcion = EXCLUDED.descripcion, dueno_rol = EXCLUDED.dueno_rol, administrador_rol = EXCLUDED.administrador_rol, custodio_rol = EXCLUDED.custodio_rol;")
    for t, v in T.items():
        cmax = max((c[5] for c in v["cols"]), key=ORDEN_CLS.get)
        o.append(f"INSERT INTO gobierno.catalogo_tabla VALUES ('dw', {q(t)}, {q(DOMINIO_TABLA[t])}, {q(v['tipo'])}, {q(v['grano'])}, {q(v['eli5'])}, {q(v['origen'])}, {q(cmax)}, {q(VERSION_MODELO)}, now());")
        for i, (n, ty, k, desc, regla, c) in enumerate(v["cols"], 1):
            o.append(f"INSERT INTO gobierno.catalogo_columna VALUES ('dw', {q(t)}, {q(n)}, {i}, {q(ty.lower())}, {q(k.replace('FK>', 'FK → ') if k else None)}, {q(larga(t, n, desc))}, {q(regla)}, {q(c)});")
    for g in GLOSARIO:
        o.append(f"INSERT INTO gobierno.glosario VALUES ({', '.join(map(q, g))}) ON CONFLICT (termino) DO UPDATE SET definicion = EXCLUDED.definicion, formula = EXCLUDED.formula, vista_oficial = EXCLUDED.vista_oficial, dominio = EXCLUDED.dominio;")
    for f in sorted((AQUI.parent / "pipelines" / "production" / "contracts").glob("*.json")):
        js = json.loads(f.read_text(encoding="utf-8")); x = js["x-contrato"]
        dom = DOMINIO_TABLA.get(x["destino"].split(".")[-1], "Metadatos")
        o.append(f"INSERT INTO gobierno.contrato (nombre, version, sistema_origen, dominio, frecuencia, llave_natural, destino, estado, esquema_json) VALUES "
                 f"({q(x['nombre'])}, {q(x['version'])}, {q(x['sistema_origen'])}, {q(dom)}, {q(x['frecuencia'])}, {q(', '.join(x['llave_natural']))}, {q(x['destino'])}, 'BORRADOR', {q(json.dumps(js, ensure_ascii=False))}::jsonb)"
                 " ON CONFLICT (nombre, version) DO UPDATE SET esquema_json = EXCLUDED.esquema_json;")
    for r in REGLAS:
        rid, dim, desc, tab, sev, um, st, sf, dom = r
        o.append(f"INSERT INTO gobierno.regla_calidad VALUES ({q(rid)}, {q(dim)}, {q(desc)}, {q(tab)}, {q(sev)}, {um}, {q(st)}, {q(sf)}, true, {q(dom)})"
                 " ON CONFLICT (regla_id) DO UPDATE SET descripcion = EXCLUDED.descripcion, severidad = EXCLUDED.severidad, umbral_pct = EXCLUDED.umbral_pct, sql_total = EXCLUDED.sql_total, sql_fallidas = EXCLUDED.sql_fallidas;")
    for p in POLITICAS:
        o.append(f"INSERT INTO gobierno.politica_acceso VALUES ({', '.join(map(q, p))}) ON CONFLICT (rol) DO UPDATE SET descripcion = EXCLUDED.descripcion, ve_clasificacion = EXCLUDED.ve_clasificacion;")
    o.append("COMMIT;")
    return "\n".join(o) + "\n"

def permisos():
    o = ["-- Generado por governance/generar.py. Los permisos salen de la clasificación de cada columna en esquema.py.",
         "-- lector: INT · analista: INT + CONF · datos_personales: todo. Nadie distinto de etl_carga escribe en dw.", "BEGIN;"]
    for rol, *_ in POLITICAS:
        o.append(f"DO $$ BEGIN IF NOT EXISTS (SELECT FROM pg_roles WHERE rolname = '{rol}') THEN CREATE ROLE {rol} NOLOGIN; END IF; END $$;")
    o += ["REVOKE ALL ON ALL TABLES IN SCHEMA dw FROM PUBLIC;",
          "GRANT USAGE ON SCHEMA dw, gobierno TO lector, analista, datos_personales, gobierno_admin;",
          "GRANT USAGE, CREATE ON SCHEMA dw, gobierno, control TO etl_carga;",
          "GRANT ALL ON ALL TABLES IN SCHEMA dw, gobierno, control TO etl_carga;",
          "GRANT SELECT ON ALL TABLES IN SCHEMA gobierno TO lector, analista, datos_personales;",
          "GRANT SELECT, INSERT, UPDATE ON ALL TABLES IN SCHEMA gobierno TO gobierno_admin;",
          "GRANT SELECT, INSERT, UPDATE ON dw.map_codigo_fuente TO gobierno_admin;"]
    ve = {r: set(v.split(",")) for r, _, v, *_ in POLITICAS if r in ("lector", "analista", "datos_personales")}
    for t, v in T.items():
        for rol, cls in ve.items():
            cols = [c[0] for c in v["cols"] if c[5] in cls]
            if len(cols) == len(v["cols"]):
                o.append(f"GRANT SELECT ON dw.{t} TO {rol};")
            elif cols:
                o.append(f"GRANT SELECT ({', '.join(cols)}) ON dw.{t} TO {rol};")
    o.append("COMMIT;")
    return "\n".join(o) + "\n"

if __name__ == "__main__":
    (AQUI.parent / "sql" / "00_setup" / "04_catalogo.sql").write_text(catalogo(), encoding="utf-8")
    (AQUI.parent / "sql" / "00_setup" / "05_permisos.sql").write_text(permisos(), encoding="utf-8")
    print("ok", sum(len(v["cols"]) for v in T.values()), "columnas,", len(REGLAS), "reglas")
