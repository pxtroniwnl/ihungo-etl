"""Línea de comandos del ETL.

  ihungo-etl iniciar-base            crea esquemas, modelo, gobierno, permisos y calendario (una vez)
  ihungo-etl correr                  corrida incremental: solo archivos nuevos o cambiados
  ihungo-etl correr --completo       vuelve a leer todo
  ihungo-etl estado                  resumen de la base: lotes, filas, calidad, incidentes
  ihungo-etl recibir-json ARCHIVO    valida un lote JSON contra su contrato y lo carga
"""
import argparse
import datetime as dt
import hashlib
import json
import sys
import time
from pathlib import Path

from . import calendario, config, db, extractor, inventario

PASOS_BASE = ("00", "01", "02", "03", "04", "05", "06", "07")
PASOS_TRANSFORMACION = ("30", "31", "32", "33", "34", "40", "50", "70", "80", "90")
DIR_CONTRATOS = config.RAIZ_REPO / "pipelines" / "production" / "contracts"


def log(msg=""):
    print(msg, flush=True)


def contratos() -> dict:
    """Contratos JSON disponibles: nombre -> (ruta, esquema)."""
    out = {}
    for p in sorted(DIR_CONTRATOS.glob("*.json")):
        esquema = json.loads(p.read_text(encoding="utf-8"))
        out[esquema["x-contrato"]["nombre"]] = (p, esquema)
    return out


def asegurar_tablas_raw(con, cfg):
    with con.cursor() as cur:
        for t in sorted({f.tabla_raw for f in cfg.familias} | {f"raw.json_{n}" for n in contratos()}):
            extractor.asegurar_tabla(cur, t)
    con.commit()


# ------------------------------------------------------------------ iniciar-base
def cmd_iniciar_base(args, cfg):
    con = db.conectar()
    ya = con.execute("SELECT to_regclass('dw.fact_pedido') IS NOT NULL").fetchone()[0]
    if ya and not args.forzar:
        log("La base ya está creada. Usa --forzar para borrar TODO y crearla de nuevo.")
        return 0
    if ya:
        log("Borrando esquemas existentes (--forzar)...")
        con.execute("DROP SCHEMA IF EXISTS mart, stg, cuarentena, raw, gobierno, control, dw, util CASCADE")
        con.commit()
    for ruta in db.archivos_sql(PASOS_BASE):
        log(f"  {ruta.name}")
        db.ejecutar_archivo(con, ruta)
    with con.cursor() as cur:
        with cur.copy("""COPY dw.dim_fecha (fecha_id, fecha, anio, mes, dia_semana, semana_operativa, quincena_corte,
                         quincena_inicio, quincena_fin, tipo_dia, es_festivo) FROM STDIN""") as cp:
            n = 0
            for fila in calendario.filas():
                cp.write_row(fila)
                n += 1
    log(f"  calendario: {n} días")
    con.commit()
    asegurar_tablas_raw(con, cfg)
    # Vistas de consumo (quedan vacías hasta la primera corrida)
    for ruta in db.archivos_sql(("90",)):
        db.ejecutar_archivo(con, ruta)
    con.commit()
    log("Base lista.")
    return 0


# ------------------------------------------------------------------ correr
def transformar(con, cfg, corrida_id):
    params = {
        "corrida_id": corrida_id,
        "max_pct_cuarentena": cfg.calidad["max_pct_cuarentena_lote"],
        "tolerancia_cop": cfg.calidad["tolerancia_conciliacion_cop"],
        "tolerancia_pct": cfg.calidad["tolerancia_conciliacion_pct"],
    }
    for ruta in db.archivos_sql(PASOS_TRANSFORMACION):
        t = time.time()
        db.ejecutar_archivo(con, ruta, params)
        log(f"  {ruta.name} ({time.time() - t:.1f} s)")
    con.execute("SELECT gobierno.ejecutar_reglas(%s)", (corrida_id,))
    con.commit()


def cmd_correr(args, cfg):
    con = db.conectar()
    modo = "SIMULAR" if args.simular else "COMPLETO" if args.completo else "INCREMENTAL"
    asegurar_tablas_raw(con, cfg)

    log("Paso 1. Inventario de carpetas (no se abre ningún Excel)...")
    candidatos, excluidos = inventario.recorrer(cfg)
    if args.familia:
        candidatos = [a for a in candidatos if any(f.id == args.familia for f in a.familias)]
        for a in candidatos:
            a.familias = [f for f in a.familias if f.id == args.familia]
    log(f"  {len(candidatos)} archivos candidatos, {len(excluidos)} excluidos por regla")
    if args.simular:
        for a in candidatos[: args.limite or None]:
            log(f"  [{a.version:>10}] {','.join(f.id for f in a.familias):<30} {a.rel_norm}")
        return 0

    corrida_id = con.execute("""INSERT INTO control.corrida (modo, version_etl, version_modelo)
                                VALUES (%s,%s,%s) RETURNING corrida_id""",
                             (modo, cfg.version_etl, cfg.version_modelo)).fetchone()[0]
    con.commit()
    log(f"Corrida {corrida_id} ({modo})")
    try:
        por_extraer = inventario.registrar(con, cfg, corrida_id, candidatos, completo=args.completo, log=log)
        if args.limite:
            por_extraer = por_extraer[: args.limite]
        log(f"Paso 2. Extracción a raw: {len(por_extraer)} archivos nuevos o cambiados")
        filas = 0
        for i, (lote_id, a) in enumerate(por_extraer, 1):
            log(f"  [{i}/{len(por_extraer)}] lote {lote_id}: {a.rel_norm}")
            filas += extractor.extraer_lote(con, cfg, corrida_id, lote_id, a, log=log)
        log(f"  {filas:,} filas copiadas a raw".replace(",", "."))

        log("Pasos 3 a 9. Transformación en PostgreSQL...")
        transformar(con, cfg, corrida_id)
        estado = cerrar_corrida(con, corrida_id, len(por_extraer))
        log(f"Corrida {corrida_id} terminada: {estado}")
        resumen(con, corrida_id)
        return 0
    except Exception:
        con.rollback()
        con.execute("UPDATE control.corrida SET fin = now(), estado = 'FALLIDA' WHERE corrida_id = %s", (corrida_id,))
        con.commit()
        raise


def cerrar_corrida(con, corrida_id, leidos):
    con.execute("""
      UPDATE control.corrida c SET fin = now(), lotes_leidos = %(n)s,
        lotes_cargados = (SELECT count(*) FROM dw.meta_lote WHERE estado_carga = 'OK'),
        lotes_rechazados = (SELECT count(*) FROM dw.meta_lote WHERE estado_carga = 'RECHAZADO'),
        estado = CASE WHEN EXISTS (SELECT 1 FROM gobierno.resultado_calidad r JOIN gobierno.regla_calidad g USING (regla_id)
                                   WHERE r.corrida_id = %(c)s AND r.resultado = 'FALLA' AND g.severidad = 'BLOQUEO')
                      THEN 'CON_DIFERENCIAS' ELSE 'OK' END
      WHERE corrida_id = %(c)s""", {"n": leidos, "c": corrida_id})
    con.commit()
    return con.execute("SELECT estado FROM control.corrida WHERE corrida_id = %s", (corrida_id,)).fetchone()[0]


def resumen(con, corrida_id=None):
    filas = con.execute("""
      SELECT 'dw.fact_pedido', count(*) FROM dw.fact_pedido UNION ALL
      SELECT 'dw.fact_turno', count(*) FROM dw.fact_turno UNION ALL
      SELECT 'dw.fact_liquidacion', count(*) FROM dw.fact_liquidacion UNION ALL
      SELECT 'dw.fact_facturacion', count(*) FROM dw.fact_facturacion UNION ALL
      SELECT 'dw.dim_pdv (vigentes)', count(*) FROM dw.dim_pdv WHERE vigente_hasta IS NULL UNION ALL
      SELECT 'dw.dim_asociado', count(*) - 1 FROM dw.dim_asociado UNION ALL
      SELECT 'cuarentena.fila', count(*) FROM cuarentena.fila""").fetchall()
    log("\nTablas:")
    for t, n in filas:
        log(f"  {t:<26} {n:>12,}".replace(",", "."))
    lotes = con.execute("SELECT estado_carga, count(*) FROM dw.meta_lote GROUP BY 1 ORDER BY 1").fetchall()
    log("Lotes: " + ", ".join(f"{e} {n}" for e, n in lotes))
    if corrida_id:
        reglas = con.execute("""SELECT r.regla_id, r.resultado, r.filas_fallidas, r.filas_evaluadas, g.descripcion
                                FROM gobierno.resultado_calidad r JOIN gobierno.regla_calidad g USING (regla_id)
                                WHERE r.corrida_id = %s ORDER BY r.resultado, r.regla_id""", (corrida_id,)).fetchall()
        log("Calidad:")
        for rid, res, f, e, d in reglas:
            log(f"  {rid:<7} {res:<5} {f:>9,} de {e:>10,}  {d}".replace(",", "."))
    inc = con.execute("SELECT count(*) FROM gobierno.incidente WHERE estado = 'ABIERTO'").fetchone()[0]
    log(f"Incidentes abiertos: {inc} (consulta gobierno.vw_incidentes_abiertos)")


def cmd_estado(args, cfg):
    con = db.conectar()
    ultima = con.execute("SELECT corrida_id, inicio, fin, modo, estado FROM control.corrida ORDER BY corrida_id DESC LIMIT 1").fetchone()
    if ultima:
        log(f"Última corrida: {ultima[0]} ({ultima[3]}) {ultima[1]:%Y-%m-%d %H:%M} -> {ultima[4]}")
    resumen(con, ultima[0] if ultima else None)
    return 0


# ------------------------------------------------------------------ recibir-json
def cmd_recibir_json(args, cfg):
    import jsonschema

    ruta = Path(args.archivo)
    contenido = ruta.read_bytes()
    lote_json = json.loads(contenido.decode("utf-8"))
    disponibles = contratos()
    nombre = args.contrato or (lote_json.get("lote", {}).get("contrato") if isinstance(lote_json, dict) else None)
    if nombre not in disponibles:
        raise SystemExit(f"Indica el contrato con --contrato. Disponibles: {', '.join(disponibles)}")
    _, esquema = disponibles[nombre]
    xc = esquema["x-contrato"]
    validador = jsonschema.Draft202012Validator(esquema, format_checker=jsonschema.FormatChecker())
    errores = sorted(validador.iter_errors(lote_json), key=lambda e: list(e.path))

    con = db.conectar()
    asegurar_tablas_raw(con, cfg)
    h = hashlib.sha256(contenido).hexdigest()
    if con.execute("SELECT 1 FROM dw.meta_lote WHERE sha256 = %s", (h,)).fetchone():
        log("Este lote ya fue recibido antes (misma huella). No se hace nada.")
        return 0
    lote = lote_json.get("lote", {}) if isinstance(lote_json, dict) else {}
    estado = "RECHAZADO" if errores else "EXTRAIDO"
    registros_clave = [k for k, v in esquema["properties"].items() if v.get("type") == "array"][0]
    registros = lote_json.get(registros_clave, []) if isinstance(lote_json, dict) else []
    with con.cursor() as cur:
        lote_id = cur.execute("""
          INSERT INTO dw.meta_lote (tipo_fuente, sistema_origen, contrato, contrato_version, ubicacion, carpeta, sha256,
                                    periodo_desde, periodo_hasta, recibido_en, version_regla, filas_recibidas, estado_carga)
          VALUES ('JSON', %s, %s, %s, %s, 'entrada_json', %s, %s, %s, now(), 'CONTRATO', %s, %s) RETURNING lote_id""",
          (xc["sistema_origen"], nombre, xc["version"], str(ruta.resolve())[:400], h,
           lote.get("periodo_desde"), lote.get("periodo_hasta"), len(registros), estado)).fetchone()[0]
        # El contrato puede fijar su prioridad (p. ej. 75 para no pisar los valores de cobro del Facturador)
        cur.execute("INSERT INTO control.lote_prioridad VALUES (%s, %s)", (lote_id, int(xc.get("prioridad", 95))))
        if errores:
            detalle = "; ".join(f"{'/'.join(map(str, e.path)) or '(raíz)'}: {e.message}" for e in errores[:5])
            cur.execute("""INSERT INTO gobierno.incidente (lote_id, tipo, severidad, descripcion, dominio)
                           VALUES (%s, 'CONTRATO', 'BLOQUEO', %s, 'Metadatos')""",
                        (lote_id, f"Lote {ruta.name} no cumple {nombre} v{xc['version']}: {detalle}"[:500]))
        else:
            tabla = f"raw.json_{nombre}"
            with cur.copy(f"COPY {tabla} (lote_id, hoja, fila, datos) FROM STDIN") as cp:
                for i, reg in enumerate(registros, 1):
                    cp.write_row((lote_id, registros_clave, i, json.dumps(reg, ensure_ascii=False)))
    con.commit()
    if errores:
        log(f"Lote RECHAZADO ({len(errores)} errores de contrato). Ver gobierno.vw_incidentes_abiertos.")
        for e in errores[:10]:
            log(f"  {'/'.join(map(str, e.path)) or '(raíz)'}: {e.message}")
        return 2
    log(f"Lote {lote_id} recibido: {len(registros)} registros en raw.json_{nombre}.")
    if args.transformar:
        corrida_id = con.execute("""INSERT INTO control.corrida (modo, version_etl, version_modelo)
                                    VALUES ('DESDE_RAW', %s, %s) RETURNING corrida_id""",
                                 (cfg.version_etl, cfg.version_modelo)).fetchone()[0]
        con.commit()
        transformar(con, cfg, corrida_id)
        log(f"Corrida {corrida_id} terminada: {cerrar_corrida(con, corrida_id, 1)}")
    else:
        log("Se integrará al modelo en la próxima corrida (o usa --transformar).")
    return 0


# ------------------------------------------------------------------ main
def main(argv=None):
    config.cargar_env()
    p = argparse.ArgumentParser(prog="ihungo-etl", description="ETL de facturación y liquidación de ihungo")
    p.add_argument("--config", type=Path, help="carpeta con config.yaml y familias.yaml")
    sub = p.add_subparsers(dest="cmd", required=True)

    s = sub.add_parser("iniciar-base", help="crea la base (esquemas, modelo, gobierno, permisos, calendario)")
    s.add_argument("--forzar", action="store_true", help="BORRA todos los esquemas del ETL y los crea de nuevo")

    s = sub.add_parser("correr", help="ejecuta el ETL")
    s.add_argument("--completo", action="store_true", help="vuelve a leer todos los archivos aunque no hayan cambiado")
    s.add_argument("--familia", help="solo archivos de esta familia (ver config/familias.yaml)")
    s.add_argument("--limite", type=int, help="máximo de archivos a extraer (para pruebas)")
    s.add_argument("--simular", action="store_true", help="solo lista qué archivos leería, sin tocar la base")
    for raiz in ("liquidaciones", "historico", "facturacion"):
        s.add_argument(f"--raiz-{raiz}", help=f"reemplaza la carpeta '{raiz}' de config.yaml")

    sub.add_parser("estado", help="resumen de la base")

    s = sub.add_parser("recibir-json", help="valida y carga un lote JSON según su contrato")
    s.add_argument("archivo")
    s.add_argument("--contrato", help="nombre del contrato (p. ej. pedidos_wuala)")
    s.add_argument("--transformar", action="store_true", help="integra el lote al modelo de inmediato")

    args = p.parse_args(argv)
    override = {r: getattr(args, f"raiz_{r}", None) for r in ("liquidaciones", "historico", "facturacion")}
    cfg = config.cargar(args.config)
    if any(override.values()):
        # Con rutas explícitas solo se recorren esas carpetas
        cfg.raices = {k: v for k, v in override.items() if v}
    comandos = {"iniciar-base": cmd_iniciar_base, "correr": cmd_correr, "estado": cmd_estado,
                "recibir-json": cmd_recibir_json}
    return comandos[args.cmd](args, cfg)


if __name__ == "__main__":
    sys.exit(main())
