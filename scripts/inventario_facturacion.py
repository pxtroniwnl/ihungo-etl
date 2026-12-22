"""Inventario de archivos OMITIDO candidatos a facturación: agrupa por tipo y lee hojas/encabezados de una muestra.
Solo lectura. No imprime filas de datos, solo encabezados."""
import json, os, re, sys, time, unicodedata
from collections import defaultdict
from pathlib import Path

import psycopg
from python_calamine import CalamineWorkbook

REPO = Path(sys.argv[1])
SALIDA = Path(sys.argv[2])
for l in open(REPO / ".env", encoding="utf-8"):
    m = re.match(r"\s*([A-Za-z_]\w*)\s*=\s*(.*)", l)
    if m: os.environ.setdefault(m[1], m[2].strip().strip('"').strip("'"))

RAIZ = "REPORTE FACTURACION WUALA\\"
MESES = r"enero|febrero|marzo|abril|mayo|junio|julio|agosto|septiembre|setiembre|octubre|noviembre|diciembre|ene|feb|mar|abr|may|jun|jul|ago|sep|sept|oct|nov|dic"
CLAVES = re.compile(r"factur|a facturar|para enviar al cliente|para mostrar al cliente|consolidado|salvator|hot punto|\bhot\b|kokoriko|"
                    r"servicios adicionales|transferencias|garantizados|especiales|veh.culos de apoyo|flash|easy track|cobro|tarifario|\btabla\b|"
                    r"etico|cruz verde|hoja1", re.I)

def sin_tildes(s):
    return "".join(c for c in unicodedata.normalize("NFD", s) if unicodedata.category(c) != "Mn")

def patron(nombre):
    p = re.sub(r"\.(xlsx|xlsm|xlsb|xls|csv)$", "", nombre, flags=re.I)
    p = sin_tildes(p.lower())
    p = re.sub(rf"\b({MESES})\b", "<mes>", p)
    p = re.sub(r"\d+", "#", p)
    p = re.sub(r"[\s_\-()]+", " ", p).strip()
    return p

def candidato(ubic):
    rel = ubic.split(RAIZ, 1)[-1]
    partes = rel.split("\\")
    if partes[0].startswith("03 - Factur"):
        return True
    resto = "\\".join(partes[1:])  # quita la carpeta raíz de primer nivel (HISTORICO FACTURACION, 02 - Liquidaciones)
    return bool(CLAVES.search(sin_tildes(resto)))

def encabezado(filas):
    """Fila con más celdas de texto (no numéricas) entre las primeras 20."""
    mejor, idx = [], -1
    for i, f in enumerate(filas[:20]):
        txt = [str(c).strip() for c in f if isinstance(c, str) and c.strip() and not re.fullmatch(r"[\d.,$ %-]+", c.strip())]
        if len(txt) > len(mejor):
            mejor, idx = txt, i
    return idx, mejor

con = psycopg.connect(os.environ["DATABASE_URL"])
filas = con.execute("SELECT lote_id, ubicacion FROM dw.meta_lote WHERE estado_carga = 'OMITIDO'").fetchall()
grupos = defaultdict(list)
for lote, ubic in filas:
    if candidato(ubic):
        rel = ubic.split(RAIZ, 1)[-1]
        carpeta_cliente = "\\".join(rel.split("\\")[:2])
        grupos[(carpeta_cliente, patron(Path(ubic).name))].append(ubic)

print(f"Omitidos: {len(filas)}; candidatos a facturación: {sum(len(v) for v in grupos.values())} en {len(grupos)} tipos", flush=True)
orden = sorted(grupos.items(), key=lambda kv: -len(kv[1]))
res = []
for n, ((carpeta, pat), rutas) in enumerate(orden, 1):
    tam = []
    for r in rutas:
        try: tam.append((os.path.getsize(r), r))
        except OSError: pass
    item = {"carpeta": carpeta, "patron": pat, "archivos": len(rutas), "ejemplo": None, "hojas": [], "error": None}
    if tam:
        tam.sort()
        t, r = tam[0]
        item["ejemplo"] = r.split(RAIZ, 1)[-1]
        item["tamano_mb"] = round(t / 1e6, 1)
        if t > 40e6:
            item["error"] = "muestra > 40 MB, no se abrió"
        else:
            t0 = time.time()
            try:
                wb = CalamineWorkbook.from_path(r)
                for h in wb.sheet_names[:12]:
                    try:
                        datos = wb.get_sheet_by_name(h).to_python(skip_empty_area=True, nrows=25)
                    except TypeError:
                        datos = wb.get_sheet_by_name(h).to_python(skip_empty_area=True)[:25]
                    i, enc = encabezado(datos)
                    item["hojas"].append({"hoja": h, "fila_encabezado": i, "columnas": [c[:40] for c in enc[:40]]})
            except Exception as e:
                item["error"] = f"{type(e).__name__}: {str(e)[:150]}"
            item["seg"] = round(time.time() - t0, 1)
    res.append(item)
    print(f"[{n}/{len(orden)}] {len(rutas):4d} | {carpeta} | {pat} | {item.get('tamano_mb')} MB | {item['error'] or len(item['hojas'])} hojas", flush=True)
    SALIDA.write_text(json.dumps(res, ensure_ascii=False, indent=1), encoding="utf-8")
print("FIN", flush=True)
