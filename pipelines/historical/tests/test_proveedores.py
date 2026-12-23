"""Matriz de tiendas por proveedor y formatos del pago quincenal 2024, con hojas sintéticas (sin datos reales)."""
import importlib.util
from pathlib import Path

import openpyxl
import pytest

from ihungo_etl import lector_excel

RAIZ = Path(__file__).resolve().parent.parent


def _cargador():
    spec = importlib.util.spec_from_file_location("cargar_proveedores", RAIZ / "scripts" / "maintenance" / "cargar_proveedores.py")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


@pytest.fixture
def matriz(tmp_path):
    wb = openpyxl.Workbook()
    h = wb.active
    h.title = "Hoja1"
    h.append(["Comercio", "Ciudad", "P_venta", "Proveedor servicio usuario"])
    h.append(["OLIMPICA", "BOGOTA", "SAO 432 PORTAL DE LA 80", "ENTREGAS LOGISTICAS"])
    h.append(["OLIMPICA", "BOGOTA", "SAO 432 PORTAL DE LA 80", "SERGEM"])
    h.append(["OLIMPICA", "Total BOGOTA", None, None])
    h.append(["ETICOS", "BARRANQUILLA", "ECONOMIA 10197", "WUALA"])
    h.append(["Olimpica Flash", "BARRANQUILLA", "013 - Flash", "WUALA"])
    ruta = tmp_path / "matriz.xlsx"
    wb.save(ruta)
    return ruta


def test_matriz_descarta_totales_y_guarda_varios_proveedores(matriz):
    filas = _cargador().leer_matriz(matriz)
    assert len(filas) == 4
    assert [f["proveedor"] for f in filas if f["p_venta"].startswith("SAO 432")] == ["ENTREGAS LOGISTICAS", "SERGEM"]


def test_cliente_de_la_matriz():
    c = _cargador().cliente
    assert c("Olimpica Flash") == "OLIMPICA" and c("ETICOS") == "ETICOS"


@pytest.fixture
def pago_2024(tmp_path):
    """Pago quincenal 2024: hojas con los nombres y columnas alternos que trae el Drive."""
    wb = openpyxl.Workbook()
    d = wb.active
    d.title = "DETALLADO - DOMIC"
    d.append(["Identificacion", "Nombre completo", "Ciudad Tienda", "Fecha", "Garantizado motorizado olimpica",
              "Suma de Total pedidos olimpica", "Garantizado carro olimpica", "Garantizado/Produccion", "Valor a pagar"])
    d.append(["111", "PERSONA A", "CALI", None, None, None, None, "GARANTIZADO", 500000])
    d.append(["111", None, "CALI", "2024-11-01", 50000, 30000, 0, None, 50000])
    a = wb.create_sheet("DETALLADO OLIMP - ALIST")
    a.append(["Comercio", "Ciudad Tienda", "Identificacion", "Nombre completo", "Fecha", "Garantizado alistador"])
    a.append(["OLIMPICA", "CALI", "222", "PERSONA B", "2024-11-02", 46000])
    wb.create_sheet("TOTAL GENERAL").append(["Servicio", "Identificacion", "Nombre completo", "Valor a pagar"])
    ruta = tmp_path / "pago.xlsx"
    wb.save(ruta)
    return ruta


def test_formatos_pago_2024(cfg, pago_2024):
    fams = [f for f in cfg.familias if f.id.startswith("liq_2024_")]
    hojas = {h.nombre: h.familia.tabla_raw for h in lector_excel.detectar(lector_excel.abrir(pago_2024), fams, 15)}
    assert hojas == {"DETALLADO - DOMIC": "raw.liq_quincenal_2024_domi",
                     "DETALLADO OLIMP - ALIST": "raw.liq_quincenal_2024_alis"}   # el TOTAL GENERAL es control, no se lee


def test_rutas_pago_2024(cfg):
    fams = {f.id: f for f in cfg.familias}
    base = "/liquidacion 2024/pago quincenal/"
    assert fams["liq_2024_domi_fecha"].aplica_a_ruta("liquidaciones", base + "20 - noviembre/pago domiciliarios q1 nov.xlsx")
    assert not fams["liq_2024_domi_fecha"].aplica_a_ruta("liquidaciones", base + "novedades/pago novedades q2 nov.xlsx")
    assert not fams["liq_2024_domi_fecha"].aplica_a_ruta("liquidaciones", "/liquidacion 2025/pago quincenal/x.xlsx")
    assert fams["liq_2024_total_liquidador"].aplica_a_ruta(
        "liquidaciones", base + "1 - enero q1 26 dic al 10 ene/liquidador q1 26 dic al 10 ene.xlsx")
