from datetime import date, datetime

import pytest

from etl.calendario import Calendario
from etl.generar import FECHA_CORTE, simular

CAL = Calendario()


@pytest.mark.parametrize("ingreso, horas, limite", [
    # mismo día
    (datetime(2026, 3, 10, 9, 0), 4, datetime(2026, 3, 10, 13, 0)),
    # termina justo al cierre: vence hoy, no mañana
    (datetime(2026, 3, 10, 8, 30), 8, datetime(2026, 3, 10, 16, 30)),
    # cruza el fin de semana
    (datetime(2026, 3, 13, 15, 30), 2, datetime(2026, 3, 16, 9, 30)),
    # llega de noche: empieza a contar al día siguiente
    (datetime(2026, 3, 10, 22, 0), 1, datetime(2026, 3, 11, 9, 30)),
    # Carnaval: viernes 13 -> miércoles 18 de febrero
    (datetime(2026, 2, 13, 16, 0), 1, datetime(2026, 2, 18, 9, 0)),
    # Pichincha se descansa el lunes 25 de mayo
    (datetime(2026, 5, 22, 16, 0), 1, datetime(2026, 5, 26, 9, 0)),
    # Navidad y Año Nuevo
    (datetime(2026, 12, 24, 16, 0), 1, datetime(2026, 12, 28, 9, 0)),
])
def test_fecha_limite(ingreso, horas, limite):
    assert CAL.sumar_horas(ingreso, horas) == limite


def test_feriado_no_suma_minutos():
    assert CAL.minutos_entre(datetime(2026, 11, 2, 0, 0), datetime(2026, 11, 3, 23, 59)) == 0


def test_el_24_de_mayo_de_2026_es_domingo_y_el_25_feriado():
    assert not CAL.es_habil(date(2026, 5, 24)) and not CAL.es_habil(date(2026, 5, 25))


def test_la_misma_semilla_da_los_mismos_datos():
    primera = simular()
    assert primera == simular()
    assert primera != simular(semilla=1)


def test_los_datos_simulados_son_coherentes():
    casos, etapas = simular()
    por_caso = {}
    for e in etapas:
        por_caso.setdefault(e["caso_id"], []).append(e)
    for caso in casos:
        suyas = por_caso[caso["caso_id"]]
        assert suyas[0]["inicio"] == caso["fecha_ingreso"]
        # Cada etapa empieza cuando termina la anterior y solo la última puede seguir abierta.
        assert all(a["fin"] == b["inicio"] for a, b in zip(suyas, suyas[1:]))
        assert suyas[-1]["fin"] == caso["fecha_cierre"]
        assert caso["fecha_ingreso"] <= FECHA_CORTE
