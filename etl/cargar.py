"""Crea la base si falta y carga los CSV en SQL Server.

Uso:  python -m etl.cargar
Se puede repetir: el resultado es el mismo y no hay duplicados.
"""

import csv
import os
import re
import time
from pathlib import Path

import pyodbc

from etl.generar import FECHA_CORTE, SALIDA

RAIZ = Path(__file__).resolve().parent.parent
TABLAS = {
    "stg.Feriado": (RAIZ / "datos" / "feriados.csv", ("fecha", "nombre")),
    "stg.Proceso": (SALIDA / "procesos.csv", None),
    "stg.Etapa": (SALIDA / "etapas.csv", None),
    "stg.Responsable": (SALIDA / "responsables.csv", None),
    "stg.Caso": (SALIDA / "casos.csv", None),
    "stg.CasoEtapa": (SALIDA / "casos_etapas.csv", None),
}


def configuracion() -> dict[str, str]:
    """Lee .env; una variable de entorno con el mismo nombre tiene prioridad."""
    valores = {}
    ruta = RAIZ / ".env"
    if ruta.exists():
        for linea in ruta.read_text(encoding="utf-8").splitlines():
            if "=" in linea and not linea.lstrip().startswith("#"):
                clave, valor = linea.split("=", 1)
                valores[clave.strip()] = valor.strip()
    valores.update({k: v for k, v in os.environ.items() if k.startswith("SQL_")})
    for clave in ("SQL_SA_PASSWORD", "SQL_LECTURA_PASSWORD"):
        if not valores.get(clave):
            raise SystemExit(f"Falta {clave}. Copia .env.example como .env y complétalo.")
    return valores


def conectar(base: str, usuario: str = "sa", autocommit: bool = False) -> pyodbc.Connection:
    cfg = configuracion()
    clave = cfg["SQL_SA_PASSWORD" if usuario == "sa" else "SQL_LECTURA_PASSWORD"].replace("}", "}}")
    return pyodbc.connect(
        # TrustServerCertificate: el contenedor local usa un certificado autofirmado.
        f"Driver={{ODBC Driver 18 for SQL Server}};Server=127.0.0.1,{cfg.get('SQL_PUERTO', '1434')};"
        f"Database={base};UID={usuario};PWD={{{clave}}};Encrypt=yes;TrustServerCertificate=yes",
        autocommit=autocommit, timeout=10,
    )


def nombre_base() -> str:
    base = configuracion().get("SQL_BASE", "PanelSla")
    if not re.fullmatch(r"\w+", base):
        raise SystemExit("SQL_BASE solo puede tener letras, números y guion bajo.")
    return base


def preparar_base(base: str) -> None:
    with conectar("master", autocommit=True) as con:
        con.execute(f"IF DB_ID('{base}') IS NULL CREATE DATABASE [{base}]")
    with conectar(base, autocommit=True) as con:
        for archivo in sorted((RAIZ / "sql").glob("0*.sql")):
            # GO no es SQL: es el separador de lotes de sqlcmd.
            for lote in re.split(r"(?mi)^\s*GO\s*$", archivo.read_text(encoding="utf-8")):
                if lote.strip():
                    con.execute(lote)
        # CREATE LOGIN no admite parámetros; por eso se duplica la comilla.
        clave = configuracion()["SQL_LECTURA_PASSWORD"].replace("'", "''")
        accion = "ALTER" if con.execute("SELECT SUSER_ID('panel_lectura')").fetchval() else "CREATE"
        con.execute(f"{accion} LOGIN panel_lectura WITH PASSWORD = '{clave}'")
        con.execute("IF USER_ID('panel_lectura') IS NULL CREATE USER panel_lectura FOR LOGIN panel_lectura")
        con.execute("GRANT SELECT ON SCHEMA::bi TO panel_lectura")


def leer_csv(ruta: Path, columnas=None) -> list[tuple]:
    if not ruta.exists():
        raise SystemExit(f"No existe {ruta}. Ejecuta antes: python -m etl.generar")
    with open(ruta, encoding="utf-8", newline="") as archivo:
        return [
            tuple((fila[c] or None) for c in (columnas or fila.keys()))
            for fila in csv.DictReader(archivo)
        ]


def cargar(base: str) -> dict[str, int]:
    con = conectar(base)
    try:
        cursor = con.cursor()
        cursor.fast_executemany = True
        for tabla, (ruta, columnas) in TABLAS.items():
            filas = leer_csv(ruta, columnas)
            cursor.execute(f"TRUNCATE TABLE {tabla}")
            cursor.executemany(f"INSERT {tabla} VALUES ({','.join('?' * len(filas[0]))})", filas)
        cursor.execute("EXEC dw.CargarModelo @FechaCorte = ?", FECHA_CORTE)
        cursor.execute("EXEC dw.EvaluarRiesgo")
        con.commit()
        return {
            t: cursor.execute(f"SELECT COUNT(*) FROM dw.{t}").fetchval()
            for t in ("Hechos_Caso", "Hechos_Etapa", "Dim_Fecha", "Dim_Proceso", "Dim_Etapa", "Dim_Responsable")
        }
    except BaseException:
        con.rollback()
        raise
    finally:
        con.close()


if __name__ == "__main__":
    inicio = time.perf_counter()
    base = nombre_base()
    preparar_base(base)
    for tabla, filas in cargar(base).items():
        print(f"{tabla:<18}{filas:>7}")
    print(f"Carga terminada en {time.perf_counter() - inicio:.1f} s")
