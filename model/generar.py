"""Genera la página del modelo (diagrama ER, gobernanza, diccionario) y el DDL desde esquema.py."""
import html, sys, pathlib
sys.path.insert(0, str(pathlib.Path(__file__).parent))
from esquema import T, ORDEN_TOP, ORDEN_FACT, ORDEN_BOT, ORDEN_AUX
from descripciones import D, FK, LINAJE

def larga(t, n, desc):
    return D.get((t, n)) or FK.get(n) or LINAJE.get(n) or desc

E = lambda s: html.escape(str(s), quote=True)
OUT = pathlib.Path(__file__).parent

# ---------------------------------------------------------------- diagrama ER
W, RH, HH = 340, 17, 30          # ancho caja, alto fila, alto encabezado
XS = [20, 400, 780, 1160]        # columnas
MAXF = 20                         # filas visibles en hechos

def filas_visibles(t):
    cols = T[t]["cols"]
    if T[t]["tipo"] != "Hecho":
        return cols, 0
    clave = [c for c in cols if c[2] in ("PK", "NK") or c[2].startswith("FK")]
    resto = [c for c in cols if c not in clave and c[0] not in ("hoja_origen", "fila_origen", "cargado_en", "sistema_origen", "id_origen", "actualizado_en")]
    vis = clave + resto[: max(0, MAXF - len(clave))]
    return vis, len(cols) - len(vis)

def alto(t):
    vis, oc = filas_visibles(t)
    return HH + RH * (len(vis) + (1 if oc else 0)) + 8

def caja(t, x, y):
    vis, oc = filas_visibles(t)
    h = alto(t)
    tipo = T[t]["tipo"]
    cls = {"Hecho": "f", "Dimensión": "d", "Metadatos": "m"}[tipo]
    o = [f'<g class="ent {cls}"><rect class="box" x="{x}" y="{y}" width="{W}" height="{h}" rx="3"/>',
         f'<rect class="hd" x="{x}" y="{y}" width="{W}" height="{HH}" rx="3"/><rect class="hd" x="{x}" y="{y+HH-4}" width="{W}" height="4"/>',
         f'<text class="tn" x="{x+10}" y="{y+20}">{E(t)}</text><text class="tt" x="{x+W-10}" y="{y+20}" text-anchor="end">{E(tipo.upper())}</text>']
    yy = y + HH + 4
    for i, (n, ty, k, *_r) in enumerate(vis):
        cy = yy + i * RH
        if k == "PK" or (i and vis[i-1][2] == "PK"):
            pass
        badge = "PK" if k == "PK" else ("FK" if k.startswith("FK") else ("UK" if k == "NK" else ""))
        if badge:
            o.append(f'<text class="bd {badge.lower()}" x="{x+10}" y="{cy+12}">{badge}</text>')
        o.append(f'<text class="cn{" pk" if badge=="PK" else ""}" x="{x+36}" y="{cy+12}">{E(n)}</text>')
        o.append(f'<text class="ty" x="{x+W-10}" y="{cy+12}" text-anchor="end">{E(ty.lower())}</text>')
        if k == "PK":
            o.append(f'<line class="sep" x1="{x}" y1="{cy+RH+1}" x2="{x+W}" y2="{cy+RH+1}"/>')
    if oc:
        cy = yy + len(vis) * RH
        o.append(f'<text class="more" x="{x+36}" y="{cy+12}">+ {oc} columnas más (ver diccionario)</text>')
    o.append('</g>')
    return "".join(o), h

def crow(x, y, up):
    """Pata de gallo (muchos) en el borde de la entidad, apuntando hacia adentro."""
    d = 1 if up else -1          # up: la línea llega desde arriba
    tip = y - 12 * d
    return (f'<path class="rel" d="M{x},{tip} L{x-7},{y} M{x},{tip} L{x},{y} M{x},{tip} L{x+7},{y}"/>'
            f'<line class="rel" x1="{x-6}" y1="{tip-4*d}" x2="{x+6}" y2="{tip-4*d}"/>')

def bar(x, y, down):
    d = 1 if down else -1
    return (f'<line class="rel" x1="{x-7}" y1="{y+6*d}" x2="{x+7}" y2="{y+6*d}"/>'
            f'<line class="rel" x1="{x-7}" y1="{y+10*d}" x2="{x+7}" y2="{y+10*d}"/>')

def usa(fact, dim):
    return any(c[2] == f"FK>{dim}" for c in T[fact]["cols"])

def diagrama():
    parts = []
    top_h = max(alto(t) for t in ORDEN_TOP)
    y1 = 20
    lane_top = y1 + top_h + 18
    y2 = lane_top + 4 * 18 + 22
    fact_h = max(alto(t) for t in ORDEN_FACT)
    lane_bot = y2 + fact_h + 22
    y3 = lane_bot + 4 * 18 + 22
    bot_h = max(alto(t) for t in ORDEN_BOT)
    y4 = y3 + bot_h + 40
    aux_h = max(alto(t) for t in ORDEN_AUX)
    H = y4 + aux_h + 20
    rels = []
    for k, d in enumerate(ORDEN_TOP):
        cx = XS[k] + W // 2
        ly = lane_top + 18 * k
        dh = alto(d)
        ax_list = [XS[j] + 50 + k * 80 for j, f in enumerate(ORDEN_FACT) if usa(f, d)]
        rels.append(f'<path class="rel" d="M{cx},{y1+dh} V{ly} H{min(ax_list+[cx])} M{cx},{ly} H{max(ax_list+[cx])}"/>')
        rels.append(f'<line class="rel" x1="{cx}" y1="{y1+dh}" x2="{cx}" y2="{ly}"/>')
        rels.append(bar(cx, y1 + dh, True))
        for ax in ax_list:
            rels.append(f'<line class="rel" x1="{ax}" y1="{ly}" x2="{ax}" y2="{y2}"/>')
            rels.append(crow(ax, y2, True))
            rels.append(f'<circle class="dot" cx="{ax}" cy="{ly}" r="2.5"/>')
    for k, d in enumerate(ORDEN_BOT):
        cx = XS[k] + W // 2
        ly = lane_bot + 18 * k
        pairs = [(XS[j] + 50 + k * 80, y2 + alto(f)) for j, f in enumerate(ORDEN_FACT) if usa(f, d)]
        xs = [p[0] for p in pairs] + [cx]
        rels.append(f'<line class="rel" x1="{min(xs)}" y1="{ly}" x2="{max(xs)}" y2="{ly}"/>')
        rels.append(f'<line class="rel" x1="{cx}" y1="{ly}" x2="{cx}" y2="{y3}"/>')
        rels.append(bar(cx, y3, False))
        for ax, fy in pairs:
            rels.append(f'<line class="rel" x1="{ax}" y1="{fy}" x2="{ax}" y2="{ly}"/>')
            rels.append(crow(ax, fy, False))
            rels.append(f'<circle class="dot" cx="{ax}" cy="{ly}" r="2.5"/>')
    parts += rels
    for k, t in enumerate(ORDEN_TOP):
        parts.append(caja(t, XS[k], y1)[0])
    for k, t in enumerate(ORDEN_FACT):
        parts.append(caja(t, XS[k], y2)[0])
    for k, t in enumerate(ORDEN_BOT):
        parts.append(caja(t, XS[k], y3)[0])
    parts.append(f'<text class="more" x="{XS[0]}" y="{y4-12}">Tabla de soporte sin relación física: traduce códigos externos a las llaves de las dimensiones (la usa el ETL en el paso 5).</text>')
    for k, t in enumerate(ORDEN_AUX):
        parts.append(caja(t, XS[k], y4)[0])
    return (f'<svg viewBox="0 0 1520 {H}" role="img" aria-label="Diagrama entidad-relación del modelo: '
            f'cuatro tablas de hechos (pedido, turno, liquidación y facturación) relacionadas uno a muchos con '
            f'siete dimensiones y la tabla de lotes de carga, más la tabla de equivalencias de códigos por sistema de origen.">' + "".join(parts) + '</svg>')

# ---------------------------------------------------------------- DDL
def ddl():
    out = ["-- DDL generado desde esquema.py (PostgreSQL)", "CREATE SCHEMA IF NOT EXISTS dw;", "SET search_path = dw;", ""]
    orden = ORDEN_TOP + ORDEN_BOT + ORDEN_AUX + ORDEN_FACT
    for t in orden:
        lines, fks = [], []
        nks = [c[0] for c in T[t]["cols"] if c[2] == "NK"]
        comp = len(nks) > 1
        for n, ty, k, desc, *_ in T[t]["cols"]:
            ty2 = {"INTEGER": "INTEGER", "BIGINT": "BIGINT"}.get(ty, ty)
            if k == "PK":
                ty2 = ("BIGINT GENERATED ALWAYS AS IDENTITY" if ty == "BIGINT" else
                       "INTEGER GENERATED BY DEFAULT AS IDENTITY" if ty == "INTEGER" and t not in ("dim_fecha",) else ty)
                lines.append(f"  {n} {ty2} PRIMARY KEY")
            else:
                null = " NOT NULL" if (k.startswith("FK") and n not in ("asociado_alistador_id",)) or k == "NK" else ""
                lines.append(f"  {n} {ty2}{null}{' UNIQUE' if k == 'NK' and not comp else ''}")
            if k.startswith("FK"):
                ref = k[3:]
                pk = next(c[0] for c in T[ref]["cols"] if c[2] == "PK")
                fks.append(f"  FOREIGN KEY ({n}) REFERENCES {ref} ({pk})")
        uq = [f"  UNIQUE ({', '.join(nks)})"] if comp else []
        out.append(f"CREATE TABLE {t} (\n" + ",\n".join(lines + uq + fks) + "\n);")
        for n, ty, k, desc, *_ in T[t]["cols"]:
            out.append(f"COMMENT ON COLUMN {t}.{n} IS '{larga(t, n, desc).replace(chr(39), chr(39)*2)}';")
        out.append(f"COMMENT ON TABLE {t} IS '{T[t]['eli5'].replace(chr(39), chr(39)*2)}';\n")
    return "\n".join(out)

(OUT.parent / "sql" / "00_setup" / "01_dw.sql").write_text(ddl(), encoding="utf-8")

# ---------------------------------------------------------------- página
CLS = {"INT": "Interna", "CONF": "Confidencial", "PII": "Restringida (dato personal)"}

def dicc():
    o = []
    for t in ORDEN_FACT + ORDEN_TOP + ORDEN_BOT + ORDEN_AUX:
        d = T[t]
        pk = next(c[0] for c in d["cols"] if c[2] == "PK")
        nk = ", ".join(c[0] for c in d["cols"] if c[2] == "NK") or "—"
        o.append(f'<article class="ent-doc" id="t-{t}"><div class="ent-head"><h3><code>{t}</code></h3><span class="tag {d["tipo"][:4].lower()}">{d["tipo"]}</span></div>'
                 f'<p class="eli5"><b>En simple:</b> {E(d["eli5"])}</p>'
                 f'<dl class="meta"><div><dt>Granularidad</dt><dd>{E(d["grano"])}</dd></div><div><dt>Llave primaria</dt><dd><code>{pk}</code></dd></div>'
                 f'<div><dt>Llave natural (única)</dt><dd><code>{E(nk)}</code></dd></div><div><dt>Origen</dt><dd>{E(d["origen"])}</dd></div>'
                 f'<div><dt>Dueño del dato</dt><dd>{E(d["dueno"])}</dd></div><div><dt>Columnas</dt><dd>{len(d["cols"])}</dd></div></dl>'
                 '<div class="scroll"><table class="stack dict"><thead><tr><th>Columna</th><th>Tipo</th><th>Llave</th><th>Descripción</th><th>Regla / ejemplo</th><th>Clasificación</th></tr></thead><tbody>')
        for n, ty, k, desc, regla, c in d["cols"]:
            kk = "PK" if k == "PK" else ("UK" if k == "NK" else (f"FK → {k[3:]}" if k.startswith("FK") else ""))
            o.append(f'<tr><td><code>{n}</code></td><td><code>{E(ty.lower())}</code></td><td>{E(kk)}</td><td>{E(larga(t, n, desc))}</td><td>{E(regla)}</td><td><span class="cl {c.lower()}">{CLS[c]}</span></td></tr>')
        o.append('</tbody></table></div></article>')
    return "".join(o)

nav = "".join(f'<a href="#t-{t}">{t}</a>' for t in ORDEN_FACT + ORDEN_TOP + ORDEN_BOT + ORDEN_AUX)
plantilla = (OUT / "plantilla.html").read_text(encoding="utf-8")
pagina = (plantilla.replace("{{DIAGRAMA}}", diagrama()).replace("{{DICCIONARIO}}", dicc())
          .replace("{{NAVTABLAS}}", nav).replace("{{NTABLAS}}", str(len(T)))
          .replace("{{NCOLS}}", str(sum(len(v["cols"]) for v in T.values()))))
(OUT.parent / "docs" / "html" / "modelo_estrella.html").write_text(pagina, encoding="utf-8")
print("ok", len(pagina))
