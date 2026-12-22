"""Genera la documentación que sale del código, para que nunca se desactualice:

  docs/04_modelo_datos.md        diagrama entidad-relación (Mermaid) y resumen de tablas
  docs/05_diccionario_datos.md   las 208 columnas: tipo, llave, clasificación, descripción, regla
  docs/06b_catalogo_gobierno.md  dominios, dueños, glosario, reglas de calidad, roles y matriz de acceso

Fuente única: modelo/esquema.py, modelo/descripciones.py y gobierno/generar.py.
Uso: python docs/generar_docs.py   (correrlo cada vez que cambie el modelo o la gobernanza)
"""
import pathlib
import sys

RAIZ = pathlib.Path(__file__).resolve().parent.parent
sys.path.insert(0, str(RAIZ / "model"))
sys.path.insert(0, str(RAIZ / "governance"))
from esquema import T, ORDEN_TOP, ORDEN_FACT, ORDEN_BOT, ORDEN_AUX  # noqa: E402
from descripciones import D, FK, LINAJE  # noqa: E402
import generar as gob  # noqa: E402

DOCS = RAIZ / "docs"
ORDEN = ORDEN_TOP + ORDEN_FACT + ORDEN_BOT + ORDEN_AUX
CLS = {"INT": "Interna", "CONF": "Confidencial", "PII": "Personal (restringida)"}
AVISO = "<!-- Archivo GENERADO por docs/generar_docs.py. No editar a mano: cambia modelo/ o gobierno/ y vuelve a generar. -->\n"


def larga(t, n, d):
    return D.get((t, n)) or FK.get(n) or LINAJE.get(n) or d


def md(s):
    return str(s or "").replace("|", "\\|").replace("\n", " ")


def tipo_mermaid(tipo):
    return tipo.split("(")[0].lower().replace(" ", "_")


# ------------------------------------------------------------------ 04 modelo
def modelo():
    o = [AVISO, "# 4. Modelo de datos (estrella v2.2)", "",
         "El modelo sigue el estilo Kimball: **hechos** (lo que pasó, con cifras) rodeados de **dimensiones** "
         "(quién, dónde, cuándo, qué). Todas las tablas viven en el esquema `dw`. Cada hecho guarda además su "
         "linaje (`lote_id`, `sistema_origen`, `id_origen`, `hoja_origen`, `fila_origen`, `cargado_en`, `actualizado_en`).", "",
         "La versión interactiva, con el diagrama dibujado a mano y el diccionario navegable, está en "
         "[`modelo_estrella.html`](modelo_estrella.html) (descárgala y ábrela en el navegador).", "",
         "## Diagrama entidad-relación", "",
         "Se muestran solo las llaves y algunas columnas clave para que el diagrama sea legible. "
         "Todas las columnas están en el [diccionario](05_diccionario_datos.md).", "", "```mermaid", "erDiagram"]
    for t in ORDEN:
        cols = T[t]["cols"]
        sel = [c for c in cols if c[2] and not c[2].startswith("FK>meta_lote")][:14]
        o.append(f"  {t} {{")
        for c in sel:
            k = "PK" if c[2] == "PK" else "FK" if c[2].startswith("FK") else "UK" if c[2] == "NK" else ""
            o.append(f"    {tipo_mermaid(c[1])} {c[0]} {k}".rstrip())
        o.append("  }")
    for t in ORDEN:
        for c in T[t]["cols"]:
            if c[2].startswith("FK>"):
                dim = c[2][3:]
                card = "|o--o{" if c[0] == "asociado_alistador_id" else "||--o{"
                o.append(f'  {dim} {card} {t} : "{c[0]}"')
    o += ["```", "", "## Tablas", "", "| Tabla | Tipo | Una fila es | Para qué sirve | Dueño |", "|---|---|---|---|---|"]
    for t in ORDEN:
        v = T[t]
        o.append(f"| [`dw.{t}`](05_diccionario_datos.md#dw{t}) | {v['tipo']} | {md(v['grano'])} | {md(v['eli5'])} | {md(v['dueno'])} |")
    o += ["", "## Reglas del modelo", "",
          "- **Miembro desconocido (-1).** Cada dimensión tiene una fila `-1`. Si un hecho no logra resolver su tienda, cliente o "
          "asociado, apunta a `-1` en vez de perderse; las reglas INT-01 e INT-02 cuentan cuántos quedaron así.",
          "- **Llaves naturales.** `fact_pedido.codigo_pedido` y `fact_turno.id_disponibilidad` son únicas: un pedido o turno "
          "existe una sola vez aunque llegue en diez archivos. `fact_liquidacion` no tiene llave natural; se deduplica por "
          "(asociado, día, tienda, servicio).",
          "- **Historia de tiendas (SCD tipo 2).** Si cambia el nombre, zona, ciudad, regional o centro de costos de una tienda, "
          "se cierra la versión vigente (`vigente_hasta`) y se abre otra. Los hechos apuntan a la versión vigente en su fecha.",
          "- **Tarifas con vigencia.** `dim_tarifa` guarda cada tarifa con `vigente_desde` / `vigente_hasta`; VIG-01 impide solapes.",
          "- **Seudonimización.** La cédula nunca está en los hechos: se convierte en `cedula_hash` (HMAC-SHA256 con sal secreta) "
          "y en `asociado_id`. La cédula en claro solo vive en `dim_asociado.cedula`, visible solo para el rol `datos_personales`.",
          "- **Calendario.** `dim_fecha` cubre 2023-2027, con festivos de Colombia (Ley Emiliani) y la quincena de corte de "
          "Olímpica (Q1 = 26 del mes anterior al 10; Q2 = 11 al 25).", ""]
    return "\n".join(o)


# ------------------------------------------------------------------ 05 diccionario
def diccionario():
    o = [AVISO, "# 5. Diccionario de datos", "",
         f"{len(T)} tablas y {sum(len(v['cols']) for v in T.values())} columnas del esquema `dw`. "
         "La misma información está dentro de la base: `SELECT * FROM gobierno.vw_diccionario;`", "",
         "**Llave:** PK = llave primaria · FK → tabla = llave foránea · NK = llave natural (única) · "
         "**Clasificación:** Interna (todos los roles), Confidencial (dinero: analista en adelante), "
         "Personal (cédula y nombre: solo `datos_personales`).", "", "## Índice", ""]
    for t in ORDEN:
        o.append(f"- [`dw.{t}`](#dw{t}) — {md(T[t]['eli5'])}")
    for t in ORDEN:
        v = T[t]
        dom = gob.DOMINIO_TABLA.get(t, "")
        o += ["", f"## dw.{t}", "", f"> {md(v['eli5'])}", "",
              f"- **Tipo:** {v['tipo']} · **Grano:** {md(v['grano'])}",
              f"- **De dónde sale:** {md(v['origen'])}",
              f"- **Dominio:** {dom} · **Dueño:** {md(v['dueno'])}", "",
              "| # | Columna | Tipo | Llave | Clasif. | Descripción | Regla / ejemplo |", "|---|---|---|---|---|---|---|"]
        for i, c in enumerate(v["cols"], 1):
            llave = c[2].replace("FK>", "FK → ") if c[2] else ""
            o.append(f"| {i} | `{c[0]}` | {c[1]} | {llave} | {CLS[c[5]]} | {md(larga(t, c[0], c[3]))} | {md(c[4])} |")
    return "\n".join(o) + "\n"


# ------------------------------------------------------------------ 06b catálogo de gobierno
def catalogo_gobierno():
    o = [AVISO, "# 6b. Catálogo de gobierno (generado)", "",
         "Todo lo de esta página se carga en el esquema `gobierno` al crear la base (`sql/04_catalogo.sql` y "
         "`sql/05_permisos.sql`). Cambiarlo es cambiar `gobierno/generar.py` y regenerar.", "",
         "## Dominios y responsables", "", "| Dominio | Qué cubre | Dueño | Administrador | Custodio técnico | Tablas |",
         "|---|---|---|---|---|---|"]
    for dom, desc, dueno, admin, cust in gob.DOMINIOS:
        tablas = ", ".join(f"`{t}`" for t, d in gob.DOMINIO_TABLA.items() if d == dom)
        o.append(f"| {dom} | {md(desc)} | {dueno} | {admin} | {cust} | {tablas} |")
    o += ["", "> Los dueños están escritos como cargos. Falta poner los nombres reales (decisión pendiente).", "",
          "## Glosario de negocio (definiciones oficiales de indicadores)", "",
          "| Término | Definición | Cálculo | Dónde se consulta | Dominio |", "|---|---|---|---|---|"]
    for term, defi, calc, vista, dom in gob.GLOSARIO:
        o.append(f"| **{term}** | {md(defi)} | `{md(calc)}` | {f'`{vista}`' if vista else ''} | {dom} |")
    o += ["", "## Reglas de calidad", "",
          "Se ejecutan al final de cada corrida con `gobierno.ejecutar_reglas(corrida)`. El resultado queda en "
          "`gobierno.resultado_calidad` (historial) y cada regla que falla abre un incidente en `gobierno.incidente`.", "",
          "- **BLOQUEO:** si falla, la corrida termina `CON_DIFERENCIAS` y no se debe publicar el dato sin revisar.",
          "- **CUARENTENA:** el problema está en filas concretas; se revisan y corrigen en la fuente.",
          "- **ALERTA:** se informa; no detiene nada.", "",
          "| Id | Dimensión | Qué verifica | Tabla | Severidad | Umbral % | Filas fallidas = | Dominio |", "|---|---|---|---|---|---|---|---|"]
    for rid, dim, desc, tabla, sev, umbral, _tot, fall, dom in gob.REGLAS:
        o.append(f"| {rid} | {dim} | {md(desc)} | `{tabla}` | {sev} | {umbral} | `{md(fall)}` | {dom} |")
    o += ["", "## Roles y políticas de acceso", "",
          "| Rol | Para quién | Ve clasificación | Aprueba | Revisión |", "|---|---|---|---|---|"]
    for rol, desc, ve, aprueba, rev in gob.POLITICAS:
        o.append(f"| `{rol}` | {md(desc)} | {ve} | {aprueba} | {rev} |")
    o += ["", "## Matriz de acceso por columna", "",
          "Columnas que **no** son internas. Todo lo que no aparece aquí es visible para los tres roles de consulta.", "",
          "| Tabla | Columna | Clasificación | lector | analista | datos_personales |", "|---|---|---|---|---|---|"]
    for t in ORDEN:
        for c in T[t]["cols"]:
            if c[5] != "INT":
                o.append(f"| `{t}` | `{c[0]}` | {CLS[c[5]]} | no | {'sí' if c[5] == 'CONF' else 'no'} | sí |")
    return "\n".join(o) + "\n"


if __name__ == "__main__":
    (DOCS / "04_modelo_datos.md").write_text(modelo(), encoding="utf-8")
    (DOCS / "05_diccionario_datos.md").write_text(diccionario(), encoding="utf-8")
    (DOCS / "06b_catalogo_gobierno.md").write_text(catalogo_gobierno(), encoding="utf-8")
    print("ok: 04_modelo_datos.md, 05_diccionario_datos.md, 06b_catalogo_gobierno.md")
