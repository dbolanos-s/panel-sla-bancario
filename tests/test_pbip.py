"""Revisa los archivos del informe sin abrir Power BI."""

import json
import re
from pathlib import Path

import pytest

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
