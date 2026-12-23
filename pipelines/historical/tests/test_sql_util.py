"""Funciones de limpieza en PostgreSQL. Requiere IHUNGO_TEST_DB_URL."""
import pytest

CASOS = [
    ("util.num(%s)", "1.234.567,89", 1234567.89),
    ("util.num(%s)", "1,234,567.89", 1234567.89),
    ("util.num(%s)", "$ 65.000", 65000),
    ("util.num(%s)", "65000.5", 65000.5),
    ("util.fecha(%s)::text", "2026-05-27 00:00:00", "2026-05-27"),
    ("util.fecha(%s)::text", "28/05/2026", "2026-05-28"),
    ("util.fecha(%s)::text", "45000", "2023-03-15"),
    ("util.horas(%s)", "7:30:00", 7.5),
    ("util.horas(%s)", "1 day, 2:00:00", 26),
    ("util.cedula(%s)", "1.000.000.002", "1000000002"),
    ("util.codigo_pdv(%s)", "STO 022 CENTRO", "22"),
    ("util.clave_pdv('CRUZVERDE', %s)", "122 - CV NORTE", "CV-122"),
    ("util.servicio(%s)", "Domiciliario carro", "CARRO"),
    ("util.cliente(%s, '')", "Farmacias Éticos", "ETICOS"),
    ("util.clave_pdv('OLIMPICA', %s)", "TIENDA NOT FOOD", "NOTFOOD"),
    ("util.clave_pdv('OLIMPICA', %s)", "EXPODRINKS", "EXPODRINKS"),
    # Allocator de todas las tiendas dentro de la carpeta de Salvator's: la tienda Olímpica sigue siendo Olímpica
    ("util.cliente(NULL, 'HISTORICO\\4 - SALVATORS\\FACTURADOR.xlsx', %s)", "001 SAO 053 PORTAL DEL PRADO", "OLIMPICA"),
    ("util.cliente(NULL, 'INFORMES 2024\\INFORME.xlsx', %s)", "SALVATOR'S PDV 38", "SALVATORS"),
    ("util.cliente(NULL, 'HISTORICO\\4 - SALVATORS\\FACTURADOR.xlsx', %s)", "Delivery 84", "SALVATORS"),
]


@pytest.mark.parametrize("expr,entrada,esperado", CASOS)
def test_funciones_util(con, expr, entrada, esperado):
    valor = con.execute(f"SELECT {expr}", (entrada,)).fetchone()[0]
    if isinstance(esperado, float) or isinstance(esperado, int):
        assert float(valor) == pytest.approx(esperado)
    else:
        assert valor == esperado


def test_seudonimo_estable_y_no_reversible(con):
    a = con.execute("SELECT util.hash_cedula('1.000.000.002'), util.hash_cedula('1000000002.0')").fetchone()
    assert a[0] == a[1] and len(a[0]) == 64 and "1000000002" not in a[0]
