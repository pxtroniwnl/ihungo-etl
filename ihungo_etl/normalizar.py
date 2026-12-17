"""Normalización de textos: nombres de columna, de hoja y rutas."""
import re
import unicodedata

def sin_tildes(s: str) -> str:
    return "".join(c for c in unicodedata.normalize("NFKD", s) if not unicodedata.combining(c))

def texto(s) -> str:
    """Minúsculas, sin tildes y con espacios simples. Para comparar rutas y hojas."""
    return re.sub(r"\s+", " ", sin_tildes(str(s)).lower()).strip()

def columna(s) -> str:
    """Nombre de columna canónico: 'Cédula Asociado ' -> 'cedula_asociado'; '$ Valor Horas.' -> 'valor_horas'."""
    s = sin_tildes(str(s)).lower()
    s = s.replace("#", " num ").replace("%", " pct ")
    s = re.sub(r"[^a-z0-9]+", "_", s).strip("_")
    return s

def nombres_unicos(nombres):
    """Columnas vacías -> col_N; repetidas -> nombre_2, nombre_3 (p. ej. 'fin tracking' aparece dos veces)."""
    vistos, salida = {}, []
    for i, n in enumerate(nombres, 1):
        base = columna(n) if n not in (None, "") else ""
        base = base or f"col_{i}"
        k = vistos.get(base, 0) + 1
        vistos[base] = k
        salida.append(base if k == 1 else f"{base}_{k}")
    return salida
