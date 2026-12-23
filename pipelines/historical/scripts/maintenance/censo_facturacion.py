"""Censo de solo lectura de los archivos de facturación (HISTORICO FACTURACION, 2024 en adelante).

Para cada archivo y hoja guarda: nombre de hoja, fila de encabezado, columnas normalizadas (igual que el ETL),
cantidad de filas con dato y una muestra de las dos primeras columnas (para ver conceptos/periodos).
No modifica nada en el Drive ni en la base.

Uso:  .venv\\Scripts\\python.exe scripts\\maintenance\\censo_facturacion.py [salida.json]
"""
import datetime as dt
import json
import os
import re
import sys
import time
from pathlib import Path

RAIZ_PIPELINE = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(RAIZ_PIPELINE / "src"))
from ihungo_etl import config  # noqa: E402
from ihungo_etl.normalizar import nombres_unicos, texto  # noqa: E402
from python_calamine import CalamineWorkbook  # noqa: E402

VOCAB = {"pdv", "p_venta", "punto_de_venta", "total_a_cobrar", "a_cobrar", "total", "valor", "cantidad", "unidad", "concepto",
         "pedidos_facturados", "horas_facturadas", "total_valor_a_cobrar", "dias_ejecutados", "valor_mes", "zona", "ciudad",
         "quincena", "tarifa", "region", "negocio", "nombre", "pedidos", "horas", "valor_pedido", "valor_hora", "corte_semanal",
         "suma_de_valor_a_pagar", "pedidos_entregados", "nombre_tienda", "distrito_negocio", "transferencias", "total_x_pedido",
         "valor_unit", "valor_total", "cant_pedidos", "suma_de_valor"}
ANIOS = re.compile(r"[\\/](2024|2025|2026)[\\/]")
VIEJOS = re.compile(r"[\\/](2019|2020|2021|2022|2023)[\\/]")


def mejor_encabezado(filas):
    mejor = (-1, -1, -1, [])
    for i, f in enumerate(filas[:15]):
        cols = nombres_unicos(f)
        reales = [c for c in cols if not c.startswith("col_") and not re.fullmatch(r"[\d_]+", c)]
        p = (sum(c in VOCAB for c in cols), len(reales))
        if p > mejor[:2]:
            mejor = (*p, i, cols)
    return mejor[2], mejor[3]


def celda(v):
    if v is None or v == "":
        return None
    if isinstance(v, float) and v.is_integer():
        v = int(v)
    return str(v).strip()[:40]


def main():
    salida = Path(sys.argv[1]) if len(sys.argv) > 1 else RAIZ_PIPELINE / "logs" / "censo_facturacion.json"
    cfg = config.cargar()
    base = Path(cfg.raices["historico"])
    archivos = []
    for dirpath, _d, files in os.walk(base):
        for n in files:
            p = Path(dirpath) / n
            if p.suffix.lower() not in (".xlsx", ".xlsm", ".xls"):
                continue
            rel = str(p.relative_to(base))
            if VIEJOS.search("\\" + rel):
                continue
            mtime = dt.datetime.fromtimestamp(p.stat().st_mtime)
            if not ANIOS.search("\\" + rel) and mtime < dt.datetime(2024, 1, 1):
                continue
            archivos.append((p, rel, mtime))
    print(f"archivos: {len(archivos)}", flush=True)
    res, t0 = [], time.time()
    for n, (p, rel, mtime) in enumerate(archivos, 1):
        item = {"ruta": rel, "mtime": mtime.isoformat(timespec="seconds"), "tamano": p.stat().st_size,
                "excluido": cfg.excluido("/" + texto(rel.replace("\\", "/"))), "hojas": [], "error": None}
        try:
            wb = CalamineWorkbook.from_path(str(p))
            for h in wb.sheet_names:
                try:
                    datos = wb.get_sheet_by_name(h).to_python(skip_empty_area=False)
                except Exception as e:
                    item["hojas"].append({"hoja": h, "error": str(e)[:100]})
                    continue
                i, cols = mejor_encabezado(datos)
                cuerpo = [f for f in datos[i + 1:] if any(v not in (None, "") for v in f)] if i >= 0 else []
                muestra = [[celda(c) for c in f[:2]] for f in cuerpo[:12]]
                item["hojas"].append({"hoja": h, "hoja_norm": texto(h), "fila": i, "cols": cols[:60],
                                      "filas": len(cuerpo), "muestra": muestra})
        except Exception as e:
            item["error"] = f"{type(e).__name__}: {str(e)[:150]}"
        res.append(item)
        if n % 100 == 0 or n == len(archivos):
            salida.write_text(json.dumps(res, ensure_ascii=False), encoding="utf-8")
            print(f"{n}/{len(archivos)} ({time.time() - t0:.0f}s)", flush=True)
    print("FIN", flush=True)


if __name__ == "__main__":
    main()
