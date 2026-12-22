"""Formatos de facturación con hojas sintéticas (sin datos reales)."""
import openpyxl
import pytest

from ihungo_etl import lector_excel


@pytest.fixture
def xlsx_factura(tmp_path):
    """Factura de Olímpica: 'Total Factura' empieza en C4 (como las reales), detalle por negocio y una hoja libre."""
    wb = openpyxl.Workbook()
    tf = wb.active
    tf.title = "Total Factura"
    tf["C4"], tf["D4"], tf["E4"], tf["F4"], tf["G4"] = "Concepto", "Distrito/Negocio", "Cantidad", "Unidad", "Total"
    tf.append([])
    tf["C6"], tf["D6"], tf["E6"], tf["F6"], tf["G6"] = "Pedidos", "Costa", 10, 1000, 10000
    tf["C7"], tf["D7"], tf["E7"], tf["F7"], tf["G7"] = "Pedidos Telefónicos", "Centro", 2, 1000, 2000
    tf["G8"] = 12000                                       # total sin concepto: no es fila
    neg = wb.create_sheet("COSTA")
    neg.append(["REGION", "NEGOCIO", "NOMBRE", "PEDIDOS", "TARIFA", "TOTAL"])
    neg.append(["BAQ 1", "001", "SAO 053 Portal del Prado", 10, 1000, 10000])
    neg.append(["Total general", None, None, 10, None, 10000])
    lib = wb.create_sheet("MARKETPLACE")
    lib["B2"], lib["C2"] = "Validación productos Marketplace", 6284280
    lib["B3"], lib["C3"] = "PEDIDO", 4617468966
    ruta = tmp_path / "factura.xlsx"
    wb.save(ruta)
    return ruta


def _familias(cfg, *ids):
    return [f for f in cfg.familias if f.id in ids]


def test_hoja_que_no_empieza_en_a1(cfg, xlsx_factura):
    wb = lector_excel.abrir(xlsx_factura)
    hojas = lector_excel.detectar(wb, _familias(cfg, "fac_total_factura", "fac_negocio"), 15)
    tf = next(h for h in hojas if h.nombre == "Total Factura")
    filas = list(lector_excel.filas(wb, tf, 50))
    assert [n for n, _ in filas] == [6, 7]               # filas de Excel; la de total (sin concepto) no se copia
    assert filas[0][1]["concepto"] == "Pedidos" and filas[0][1]["total"] == "10000"


def test_detalle_por_negocio_sin_fila_total(cfg, xlsx_factura):
    wb = lector_excel.abrir(xlsx_factura)
    neg = next(h for h in lector_excel.detectar(wb, _familias(cfg, "fac_negocio"), 15) if h.nombre == "COSTA")
    filas = list(lector_excel.filas(wb, neg, 50))
    assert len(filas) == 1 and filas[0][1]["nombre"] == "SAO 053 Portal del Prado"


def test_familia_libre_guarda_por_posicion(cfg, xlsx_factura):
    wb = lector_excel.abrir(xlsx_factura)
    hojas = lector_excel.detectar(wb, _familias(cfg, "fac_libre"), 15)
    assert {h.nombre for h in hojas} == {"Total Factura", "COSTA", "MARKETPLACE"}
    mk = next(h for h in hojas if h.nombre == "MARKETPLACE")
    filas = list(lector_excel.filas(wb, mk, 50))
    assert filas[0] == (2, {"c2": "Validación productos Marketplace", "c3": "6284280"})


def test_rutas_de_facturacion(cfg):
    fam = _familias(cfg, "fac_total_factura")[0]
    assert fam.aplica_a_ruta("historico", "/1 - olimpica/2025/01 - enero/q1/01 ihungo_pedidos motorizados enero q1.xlsx")
    assert not fam.aplica_a_ruta("historico", "/1 - olimpica/2023/01 - enero/x.xlsx")          # años anteriores
    assert not fam.aplica_a_ruta("historico", "/1 - olimpica/2025/revisiones/x.xlsx")            # revisiones
    libre = _familias(cfg, "fac_libre")[0]
    assert libre.aplica_a_ruta("historico", "/1 - olimpica/2024/01 - enero/q2/facturas olimpica enero q2.xlsx")
    assert not libre.aplica_a_ruta("historico", "/1 - olimpica/2024/01 - enero/q2/pedidos x demanda.xlsx")
