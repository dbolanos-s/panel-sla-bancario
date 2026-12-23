import pytest

from etl.cargar import conectar, nombre_base


@pytest.fixture(scope="session")
def sql():
    """Ejecuta una consulta como administrador (necesario para leer stg)."""
    con = conectar(nombre_base())
    yield lambda consulta, *valores: con.execute(consulta, *valores).fetchall()
    con.close()
