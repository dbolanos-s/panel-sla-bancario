from datetime import datetime

import pyodbc
import pytest

from etl.calendario import Calendario
from etl.cargar import cargar, conectar, nombre_base
from etl.generar import FECHA_CORTE

HUELLA = """
SELECT (SELECT CHECKSUM_AGG(CHECKSUM(*)) FROM dw.Hechos_Caso),  (SELECT COUNT(*) FROM dw.Hechos_Caso),
       (SELECT CHECKSUM_AGG(CHECKSUM(*)) FROM dw.Hechos_Etapa), (SELECT COUNT(*) FROM dw.Hechos_Etapa),
       (SELECT CHECKSUM_AGG(CHECKSUM(*)) FROM dw.Dim_Fecha),    (SELECT COUNT(*) FROM dw.Dim_Responsable)
"""


def test_repetir_la_carga_no_cambia_nada(sql):
    antes = sql(HUELLA)
    cargar(nombre_base())
    assert sql(HUELLA) == antes


def test_la_carga_corrige_borra_e_inserta_y_una_falla_no_deja_restos(sql):
    """Altera stg dentro de una transacción que al final se deshace."""
    con = conectar(nombre_base())
    try:
        total = con.execute("SELECT COUNT(*) FROM dw.Hechos_Caso").fetchval()
        con.execute("DELETE stg.CasoEtapa WHERE CasoId = 'CASO-00001'; DELETE stg.Caso WHERE CasoId = 'CASO-00001'")
        con.execute("UPDATE stg.Responsable SET Equipo = N'Equipo Prueba' WHERE ResponsableId = 'R01'")
        con.execute("EXEC dw.CargarModelo @FechaCorte = ?", FECHA_CORTE)
        assert con.execute("SELECT COUNT(*) FROM dw.Hechos_Caso").fetchval() == total - 1
        assert con.execute("SELECT Equipo FROM dw.Dim_Responsable WHERE ResponsableId = 'R01'").fetchval() == "Equipo Prueba"

        con.execute("INSERT stg.Caso SELECT TOP 1 * FROM stg.Caso")
        with pytest.raises(pyodbc.Error, match="casos repetidos"):
            con.execute("EXEC dw.CargarModelo @FechaCorte = ?", FECHA_CORTE)
    finally:
        con.rollback()
        con.close()


def test_python_y_sql_tienen_el_mismo_calendario(sql):
    cal = Calendario()
    for fecha, es_habil, previos in sql("SELECT Fecha, EsHabil, MinutosHabilesPrevios FROM dw.Dim_Fecha"):
        assert cal.es_habil(fecha) == es_habil
        assert cal.posicion(datetime(fecha.year, fecha.month, fecha.day)) == previos


@pytest.mark.parametrize("instante", [
    datetime(2026, 3, 10, 7, 0), datetime(2026, 3, 10, 8, 30), datetime(2026, 3, 10, 12, 17),
    datetime(2026, 3, 10, 16, 30), datetime(2026, 3, 10, 23, 59), datetime(2026, 2, 16, 12, 0),
])
def test_python_y_sql_cuentan_igual_los_minutos(sql, instante):
    assert sql("SELECT Posicion FROM dw.fn_MinutoHabil(?)", instante)[0][0] == Calendario().posicion(instante)


def test_la_fecha_limite_respeta_el_sla(sql):
    distintos = sql("""
        SELECT c.CasoId FROM dw.Hechos_Caso c JOIN dw.Dim_Proceso p ON p.ProcesoKey = c.ProcesoKey
        CROSS APPLY dw.fn_MinutoHabil(c.FechaIngreso) i CROSS APPLY dw.fn_MinutoHabil(c.FechaLimite) l
        WHERE l.Posicion - i.Posicion <> p.SlaHoras * 60""")
    assert distintos == []


def test_el_usuario_de_lectura_no_ve_el_modelo_ni_puede_escribir():
    con = conectar(nombre_base(), "panel_lectura")
    assert con.execute("SELECT COUNT(*) FROM bi.Resumen").fetchval() == 1
    for prohibida in ("SELECT TOP 1 * FROM dw.Hechos_Caso", "SELECT TOP 1 * FROM stg.Caso", "DELETE bi.Hechos_Caso"):
        with pytest.raises(pyodbc.Error, match="permission"):
            con.execute(prohibida)
    con.close()
