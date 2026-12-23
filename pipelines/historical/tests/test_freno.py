"""El histórico recalcula dw completo: no debe correr si otro pipeline ya cargó lotes en la base."""
import pytest

from ihungo_etl import db


class ConFalsa:
    def __init__(self, ajenos):
        self.ajenos = ajenos

    def execute(self, _sql):
        return self

    def fetchone(self):
        return (self.ajenos,)


def test_pasa_si_solo_hay_lotes_excel():
    db.exigir_solo_historico(ConFalsa(0))


def test_frena_si_hay_lotes_de_otro_pipeline():
    with pytest.raises(SystemExit, match="FRENO"):
        db.exigir_solo_historico(ConFalsa(2))


def test_consulta_real_distingue_tipo_de_lote(con):
    db.exigir_solo_historico(con)
    try:
        con.execute("INSERT INTO dw.meta_lote (tipo_fuente, sistema_origen, ubicacion, sha256, estado_carga) "
                    "VALUES ('API', 'APP_WUALA', 'prueba-freno', repeat('f', 64), 'OK')")
        with pytest.raises(SystemExit, match="FRENO"):
            db.exigir_solo_historico(con)
    finally:
        con.rollback()
