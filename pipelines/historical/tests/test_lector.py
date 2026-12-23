from ihungo_etl import lector_excel


def test_detecta_hoja_y_encabezado(cfg, xlsx_quincenal):
    wb = lector_excel.abrir(xlsx_quincenal)
    fams = [f for f in cfg.familias if f.id == "liq_quincenal"]
    hojas = lector_excel.detectar(wb, fams, 15)
    assert len(hojas) == 1
    h = hojas[0]
    assert h.fila_encabezado == 2
    assert "fecha_inicio_2" in h.columnas          # columna repetida queda con sufijo


def test_filas_tipadas_y_plantilla_omitida(cfg, xlsx_quincenal):
    wb = lector_excel.abrir(xlsx_quincenal)
    fams = [f for f in cfg.familias if f.id == "liq_quincenal"]
    h = lector_excel.detectar(wb, fams, 15)[0]
    filas = list(lector_excel.filas(wb, h, 50))
    assert [n for n, _ in filas] == [4, 6]          # números de fila como en Excel
    r = filas[0][1]
    assert r["cedula_asocoiado"] == "1000000001"     # sin '.0'
    assert r["fecha_inicio_2"] == "2026-05-27"         # fecha sin hora
    assert r["cant_horas"] == "07:05:00"
    assert r["valor_a_pagar"] == "65000.5"
    assert h.filas_plantilla == 1


def test_familias_por_ruta(cfg):
    from ihungo_etl.inventario import recorrer  # noqa: F401  (importa sin tocar disco)
    assert cfg.excluido("/liquidacion 2025/usuarios activos.xlsx")
    assert cfg.excluido("/x/~$abierto.xlsx")
    assert cfg.precedencia_de("/facturacion 2026/x/validador.xlsx")[1] == "VALIDACION"
    assert cfg.precedencia_de("/liquidacion 2026/pago quincenal/x.xlsx")[1] == "PAGO"
