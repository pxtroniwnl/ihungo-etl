"""Datos de prueba 100 % sintéticos: ninguna prueba usa archivos reales ni cédulas reales."""
import datetime as dt
import os

import pytest

from ihungo_etl import config


@pytest.fixture(scope="session")
def cfg():
    return config.cargar()


@pytest.fixture
def xlsx_quincenal(tmp_path):
    from openpyxl import Workbook
    wb = Workbook()
    ws = wb.active
    ws.title = "Info - QUINCENAL"
    ws.append(["REPORTE DE PAGO"])                     # título arriba del encabezado
    ws.append([])
    ws.append(["REGIONAL", "Cod. Centro Costos", "Comercio", "P. VENTA", "Ciudad", "CEDULA ASOCOIADO",
               "Nombre Asociados", "Fecha Inicio", "Fecha Inicio", "Tipo de día", "Q1/Q2", "Servicios",
               "Valor Horas", "Cant Horas", "Valor Pedidos", "Cant Pedidos", "Especiales", "Definición", "Valor a Pagar"])
    ws.append(["COSTA", 501, "OLIMPICA", "STO 022 PRUEBA", "CIUDAD X", 1000000001.0, "PERSONA UNO",
               dt.datetime(2026, 5, 27), dt.datetime(2026, 5, 27), "ORDINARIO", "Q1", "MOTO",
               65000.5, dt.time(7, 5), 20000, 4, 0, "GARANTIZADO", 65000.5])
    ws.append([None] * 19)                              # fila vacía en el medio
    ws.append(["COSTA", 501, "OLIMPICA", "STO 022 PRUEBA", "CIUDAD X", "1.000.000.002", "PERSONA DOS",
               "28/05/2026", "28/05/2026", "DOMINICAL", "Q1", "CARRO", 70000, "7:30:00", 0, 0, 0, "GARANTIZADO", 70000])
    ws.append(["", "", "", "", "", None, "", None, None, "", "", "", 0, 0, 0, 0, 0, "", 0])   # plantilla sin llave
    ruta = tmp_path / "pago_prueba.xlsx"
    wb.save(ruta)
    return ruta


@pytest.fixture(scope="session")
def con():
    """Conexión a una base de PRUEBA (IHUNGO_TEST_DB_URL) ya iniciada con `ihungo-etl iniciar-base`."""
    url = os.environ.get("IHUNGO_TEST_DB_URL")
    if not url:
        pytest.skip("Define IHUNGO_TEST_DB_URL para las pruebas contra PostgreSQL")
    os.environ.setdefault("IHUNGO_SAL_CEDULA", "sal-de-prueba-1234567890")
    from ihungo_etl import db
    c = db.conectar(url)
    yield c
    c.close()
