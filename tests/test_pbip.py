"""Revisa los archivos del informe sin abrir Power BI."""

import base64
import json
import re
import zlib
from pathlib import Path

import pytest

from etl.demo import _json, columnas

POWERBI = Path(__file__).resolve().parent.parent / "powerbi"
MODELO = POWERBI / "PanelSla.SemanticModel" / "definition"
PAGINAS = POWERBI / "PanelSla.Report" / "definition" / "pages"


def campos_del_modelo() -> set[str]:
    campos = set()
    for archivo in (MODELO / "tables").glob("*.tmdl"):
        for tipo, con_comillas, simple in re.findall(
            r"^\t(column|measure) (?:'([^']+)'|(\w+))", archivo.read_text(encoding="utf-8"), re.M
        ):
            campos.add(f"{archivo.stem}.{con_comillas or simple}")
    return campos


def buscar(nodo, clave):
    if isinstance(nodo, dict):
        if clave in nodo:
            yield nodo[clave]
        for hijo in nodo.values():
            yield from buscar(hijo, clave)
    elif isinstance(nodo, list):
        for hijo in nodo:
            yield from buscar(hijo, clave)


def test_tres_paginas():
    nombres = [json.loads(p.read_text(encoding="utf-8"))["displayName"] for p in PAGINAS.glob("*/page.json")]
    assert sorted(nombres) == ["Análisis por etapa", "Casos en riesgo", "Resumen"]


@pytest.mark.parametrize("ruta", sorted(PAGINAS.glob("*/visuals/*/visual.json")), ids=lambda r: f"{r.parts[-4]}/{r.parts[-2]}")
def test_cada_visual_usa_campos_que_existen(ruta):
    visual = json.loads(ruta.read_text(encoding="utf-8"))
    existentes = campos_del_modelo()
    for tipo in ("Column", "Measure"):
        for campo in buscar(visual, tipo):
            assert f"{campo['Expression']['SourceRef']['Entity']}.{campo['Property']}" in existentes


def test_no_hay_claves_ni_datos_en_el_repositorio():
    for ruta in POWERBI.rglob("*"):
        if ruta.is_file() and ".pbi" not in ruta.parts:
            assert ruta.suffix != ".abf"
            assert not re.search(r"password\s*=|pwd\s*=", ruta.read_text(encoding="utf-8"), re.I)


# ---------------------------------------------------------------- Demostración sin servidor

DEMO = POWERBI / "demo"


def _archivos(raiz: Path) -> dict[str, str]:
    return {
        r.relative_to(raiz).as_posix(): r.read_text(encoding="utf-8")
        for carpeta in ("PanelSla.Report", "PanelSla.SemanticModel")
        for r in (raiz / carpeta).rglob("*") if r.is_file() and ".pbi" not in r.parts
    }


def test_la_demo_solo_cambia_el_origen_de_los_datos():
    original, demo = _archivos(POWERBI), _archivos(DEMO)
    assert original.keys() - demo.keys() == {"PanelSla.SemanticModel/definition/expressions.tmdl"}
    for ruta, texto in demo.items():
        assert texto.split("\t\tsource =")[0] == original[ruta].split("\t\tsource =")[0], ruta
        assert "Sql.Database" not in texto


def test_la_demo_trae_los_mismos_datos_que_la_base(sql):
    for archivo in (DEMO / "PanelSla.SemanticModel" / "definition" / "tables").glob("*.tmdl"):
        if archivo.stem == "Medidas":
            continue
        texto = re.search(r'Binary\.FromText\("([^"]+)"', archivo.read_text(encoding="utf-8")).group(1)
        filas = json.loads(zlib.decompress(base64.b64decode(texto), -15))
        campos = [c for c, _ in columnas(archivo.read_text(encoding="utf-8"))]
        # UltimaCarga cambia cada vez que se repite la carga
        comparar = [i for i, c in enumerate(campos) if c != "UltimaCarga"]
        esperado = sql(f"SELECT {', '.join(campos)} FROM bi.{archivo.stem}")
        assert sorted(repr([f[i] for i in comparar]) for f in filas) == sorted(
            repr([_json(f[i]) for i in comparar]) for f in esperado)
