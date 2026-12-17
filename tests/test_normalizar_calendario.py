import datetime as dt

from ihungo_etl import calendario
from ihungo_etl.normalizar import columna, nombres_unicos, texto


def test_columna_canonica():
    assert columna("CEDULA ASOCOIADO") == "cedula_asocoiado"
    assert columna("Fecha  Inicio ") == "fecha_inicio"
    assert columna("Tipo de día") == "tipo_de_dia"
    assert columna("# Pedidos") == "num_pedidos"
    assert columna("% Cumplimiento") == "pct_cumplimiento"


def test_nombres_unicos_repetidos_y_vacios():
    assert nombres_unicos(["Fecha Inicio", "Fecha Inicio", None, "X"]) == ["fecha_inicio", "fecha_inicio_2", "col_3", "x"]


def test_texto_sin_tildes():
    assert texto("  FACTURACIÓN   Éticos ") == "facturacion eticos"


def test_festivos_colombia_2025():
    f = calendario.festivos(2025)
    assert dt.date(2025, 1, 6) in f        # Reyes, trasladado a lunes
    assert dt.date(2025, 4, 17) in f       # Jueves Santo
    assert dt.date(2025, 4, 18) in f       # Viernes Santo
    assert dt.date(2025, 7, 20) in f       # fijo
    assert dt.date(2025, 12, 8) in f
    assert dt.date(2025, 3, 19) not in f   # San José se corre al lunes 24
    assert dt.date(2025, 3, 24) in f


def test_quincena_corte_olimpica():
    assert calendario.quincena(dt.date(2025, 11, 26))[0] == "2025-12 Q1"   # 26 nov abre la Q1 de diciembre
    assert calendario.quincena(dt.date(2025, 12, 10))[0] == "2025-12 Q1"
    assert calendario.quincena(dt.date(2025, 12, 11))[0] == "2025-12 Q2"
    assert calendario.quincena(dt.date(2025, 12, 25))[0] == "2025-12 Q2"
    assert calendario.quincena(dt.date(2025, 12, 26))[0] == "2026-01 Q1"


def test_calendario_completo_sin_huecos():
    filas = list(calendario.filas(dt.date(2024, 1, 1), dt.date(2024, 12, 31)))
    assert len(filas) == 366
    assert filas[0][0] == 20240101
