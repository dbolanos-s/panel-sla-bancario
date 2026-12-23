"""Crea la demostración de Power BI con los datos ficticios incluidos.

Copia el modelo y el informe de powerbi/ y reemplaza la conexión a SQL Server
por los datos de las vistas bi, comprimidos dentro de cada tabla. Así se abre
sin servidor ni claves. Medidas, relaciones y páginas quedan iguales.

Uso:  python -m etl.demo     (necesita la base cargada; quien abre la demo, no)
"""

import base64
import json
import re
import shutil
import zlib
from datetime import date
from decimal import Decimal
from pathlib import Path

from etl.cargar import RAIZ, conectar, nombre_base

ORIGEN = RAIZ / "powerbi"
DESTINO = ORIGEN / "demo"
TIPOS = {"int64": "Int64.Type", "string": "type text", "dateTime": "type datetime",
         "double": "type number", "boolean": "type logical"}
SANGRIA = "\t\t\t\t"


def columnas(tmdl: str) -> list[tuple[str, str]]:
    return re.findall(r"^\tcolumn (\w+)\n\t\tdataType: (\w+)", tmdl, re.M)


def _json(valor):
    if isinstance(valor, Decimal):
        return float(valor)
    return valor.isoformat() if isinstance(valor, date) else valor


def incrustar(tmdl: str, filas: list[list]) -> str:
    """Cambia el origen de la partición. Es el formato que usa «Introducir datos» en Power BI."""
    compresor = zlib.compressobj(9, zlib.DEFLATED, -15)
    comprimido = compresor.compress(json.dumps(filas, ensure_ascii=False).encode()) + compresor.flush()
    texto = base64.b64encode(comprimido).decode()
    nombres = ", ".join(f'"{c}"' for c, _ in columnas(tmdl))
    tipos = ", ".join(f'{{"{c}", {TIPOS[t]}}}' for c, t in columnas(tmdl))
    m = [
        "let",
        f'    Filas = Table.FromRows(Json.Document(Binary.Decompress(Binary.FromText("{texto}", BinaryEncoding.Base64), Compression.Deflate)), {{{nombres}}}),',
        f'    Tipos = Table.TransformColumnTypes(Filas, {{{tipos}}}, "en-US")',
        "in",
        "    Tipos",
    ]
    return tmdl[: tmdl.index("\t\tsource =")] + "\t\tsource =\n" + "".join(f"{SANGRIA}{linea}\n" for linea in m)


def crear() -> None:
    shutil.rmtree(DESTINO, ignore_errors=True)
    for carpeta in ("PanelSla.Report", "PanelSla.SemanticModel"):
        shutil.copytree(ORIGEN / carpeta, DESTINO / carpeta, ignore=shutil.ignore_patterns(".pbi"))
    shutil.copy(ORIGEN / "PanelSla.pbip", DESTINO / "PanelSlaDemo.pbip")
    definicion = DESTINO / "PanelSla.SemanticModel" / "definition"
    (definicion / "expressions.tmdl").unlink()  # servidor y base: aquí no hacen falta

    con = conectar(nombre_base(), "panel_lectura")
    for archivo in sorted((definicion / "tables").glob("*.tmdl")):
        if archivo.stem == "Medidas":
            continue
        tmdl = archivo.read_text(encoding="utf-8")
        campos = ", ".join(c for c, _ in columnas(tmdl))
        # Ordenar por todo hace que repetir el proceso dé el mismo archivo.
        orden = ", ".join(str(i + 1) for i in range(len(columnas(tmdl))))
        filas = con.execute(f"SELECT {campos} FROM bi.{archivo.stem} ORDER BY {orden}").fetchall()
        archivo.write_text(incrustar(tmdl, [[_json(v) for v in f] for f in filas]), encoding="utf-8", newline="\n")
        print(f"{archivo.stem:<18}{len(filas):>7}")
    con.close()


if __name__ == "__main__":
    crear()
    print(f"Demostración creada en {DESTINO}")
