"""Lectura de Excel en modo solo lectura (python-calamine).

Nunca escribe en el archivo de origen: calamine solo sabe leer.
Convierte cada celda a un texto canónico para guardarlo en raw sin perder información:
  fecha -> 'AAAA-MM-DD', fecha y hora -> 'AAAA-MM-DD HH:MM:SS', hora -> 'HH:MM:SS',
  duración -> 'H:MM:SS' (horas pueden pasar de 24), número -> '123' o '123.45', booleano -> 'true'/'false'.
"""
import datetime as dt
from dataclasses import dataclass

from python_calamine import CalamineWorkbook

from .normalizar import nombres_unicos


def a_texto(v):
    if v is None or v == "":
        return None
    if isinstance(v, bool):
        return "true" if v else "false"
    if isinstance(v, dt.datetime):
        return v.strftime("%Y-%m-%d %H:%M:%S")
    if isinstance(v, dt.date):
        return v.strftime("%Y-%m-%d")
    if isinstance(v, dt.time):
        return v.strftime("%H:%M:%S")
    if isinstance(v, dt.timedelta):
        s = int(round(v.total_seconds()))
        signo = "-" if s < 0 else ""
        s = abs(s)
        return f"{signo}{s // 3600}:{s % 3600 // 60:02d}:{s % 60:02d}"
    if isinstance(v, float):
        if v != v:  # NaN
            return None
        return str(int(v)) if v.is_integer() and abs(v) < 1e15 else repr(v)
    s = str(v).strip()
    return s or None


@dataclass
class HojaDetectada:
    nombre: str
    familia: object
    fila_encabezado: int          # índice 0
    columnas: list
    filas_plantilla: int = 0      # filas sin llave que se saltaron


def detectar(wb: CalamineWorkbook, familias, filas_busqueda=15):
    """Para cada hoja, encuentra la primera familia cuya hoja y columnas requeridas coinciden."""
    salida = []
    for nombre in wb.sheet_names:
        candidatas = [f for f in familias if f.aplica_a_hoja(nombre)]
        if not candidatas:
            continue
        try:
            # skip_empty_area=False igual que en filas(): si no, en hojas que no empiezan en A1 el índice
            # del encabezado y las columnas quedan corridos respecto a los datos y no se lee ninguna fila.
            cabeza = wb.get_sheet_by_name(nombre).to_python(skip_empty_area=False, nrows=filas_busqueda)
        except Exception:
            continue
        libres = [f for f in candidatas if not f.requeridas]
        if libres:  # familia sin encabezado fijo: la hoja entera se guarda por posición (c1, c2, ...)
            salida.append(HojaDetectada(nombre, libres[0], -1, []))
            continue
        hecho = False
        for i, fila in enumerate(cabeza):
            cols = nombres_unicos(fila)
            conjunto = set(cols)
            for f in candidatas:
                if all(r in conjunto for r in f.requeridas):
                    salida.append(HojaDetectada(nombre, f, i, cols))
                    hecho = True
                    break
            if hecho:
                break
    return salida


def filas(wb: CalamineWorkbook, hoja: HojaDetectada, max_vacias=50):
    """Genera (numero_fila_excel, dict columna->texto) desde la fila siguiente al encabezado.
    Salta filas vacías y se detiene tras `max_vacias` vacías seguidas.
    También salta las filas de plantilla: las que no traen la llave de la familia (su primera columna
    requerida), típicas de hojas con fórmulas arrastradas hacia abajo que solo muestran ceros o textos fijos.
    Esas filas se cuentan en `hoja.filas_plantilla`."""
    datos = wb.get_sheet_by_name(hoja.nombre).to_python(skip_empty_area=False)
    vacias = 0
    libre = not hoja.familia.requeridas
    ncols = len(hoja.columnas)
    for idx in range(hoja.fila_encabezado + 1, len(datos)):
        fila = datos[idx]
        reg = {}
        if libre:
            for j, v in enumerate(fila):
                t = a_texto(v)
                if t is not None:
                    reg[f"c{j + 1}"] = t
            if reg:
                vacias = 0
                yield idx + 1, reg
            else:
                vacias += 1
                if vacias >= max_vacias:
                    break
            continue
        for j in range(min(ncols, len(fila))):
            t = a_texto(fila[j])
            if t is not None:
                reg[hoja.columnas[j]] = t
        if not reg:
            vacias += 1
            if vacias >= max_vacias:
                break
            continue
        vacias = 0
        llave = hoja.familia.requeridas[0]
        if not str(reg.get(llave, "")).strip():
            hoja.filas_plantilla += 1
            continue
        yield idx + 1, reg   # número de fila tal como se ve en Excel


def abrir(ruta):
    return CalamineWorkbook.from_path(str(ruta))
