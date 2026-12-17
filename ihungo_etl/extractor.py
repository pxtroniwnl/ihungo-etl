"""Paso 2: copia cada hoja reconocida a su tabla raw, tal cual, como JSON (jsonb).

raw.<familia>(lote_id, hoja, fila, datos jsonb). Cada fila conserva su archivo (lote), hoja y número de fila.
"""
import json

from . import lector_excel


def asegurar_tabla(cur, tabla):
    esquema, nombre = tabla.split(".")
    cur.execute(f"""CREATE TABLE IF NOT EXISTS {esquema}.{nombre} (
                      lote_id INTEGER NOT NULL REFERENCES dw.meta_lote ON DELETE CASCADE,
                      hoja    VARCHAR(120) NOT NULL,
                      fila    INTEGER NOT NULL,
                      datos   JSONB NOT NULL,
                      PRIMARY KEY (lote_id, hoja, fila))""")


def extraer_lote(con, cfg, corrida_id, lote_id, archivo, log=print):
    """Lee el archivo y carga sus hojas. Devuelve número de filas. Marca el lote EXTRAIDO, OMITIDO o RECHAZADO."""
    total = 0
    try:
        wb = lector_excel.abrir(archivo.ruta)
        hojas = lector_excel.detectar(wb, archivo.familias, cfg.lectura["filas_busqueda_encabezado"])
        with con.cursor() as cur:
            for h in hojas:
                tabla = h.familia.tabla_raw
                asegurar_tabla(cur, tabla)
                cur.execute(f"DELETE FROM {tabla} WHERE lote_id = %s AND hoja = %s", (lote_id, h.nombre))
                n = 0
                with cur.copy(f"COPY {tabla} (lote_id, hoja, fila, datos) FROM STDIN") as cp:
                    for nfila, reg in lector_excel.filas(wb, h, cfg.lectura["max_filas_vacias_seguidas"]):
                        cp.write_row((lote_id, h.nombre[:120], nfila, json.dumps(reg, ensure_ascii=False)))
                        n += 1
                cur.execute("""INSERT INTO gobierno.linaje (corrida_id, lote_id, tabla_raw, tabla_destino, filas_insertadas)
                               VALUES (%s,%s,%s,%s,%s)""", (corrida_id, lote_id, tabla, ",".join(h.familia.destino), n))
                total += n
                extra = f" ({h.filas_plantilla} filas de plantilla sin llave omitidas)" if h.filas_plantilla else ""
                log(f"    {h.nombre!r} -> {tabla}: {n} filas{extra}")
            estado = "EXTRAIDO" if hojas else "OMITIDO"
            cur.execute("UPDATE dw.meta_lote SET filas_recibidas = %s, estado_carga = %s WHERE lote_id = %s",
                        (total, estado, lote_id))
        con.commit()
    except Exception as e:  # un archivo dañado no detiene la corrida
        con.rollback()
        with con.cursor() as cur:
            cur.execute("UPDATE dw.meta_lote SET estado_carga = 'RECHAZADO' WHERE lote_id = %s", (lote_id,))
            cur.execute("""INSERT INTO gobierno.incidente (corrida_id, lote_id, tipo, severidad, descripcion, dominio)
                           VALUES (%s,%s,'CONTRATO','ALERTA',%s,'Metadatos')""",
                        (corrida_id, lote_id, f"No se pudo leer {archivo.rel_norm}: {str(e)[:300]}"))
        con.commit()
        log(f"    ERROR leyendo: {e}")
    return total
