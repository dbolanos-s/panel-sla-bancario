"""Cada medida DAX contra una consulta SQL independiente.

Necesita el informe abierto y actualizado en Power BI Desktop: consulta su motor
local, igual que DAX Studio. Si no lo encuentra, estas pruebas se OMITEN (no
cuentan como aprobadas).
"""

import json
import subprocess
from collections import defaultdict
from pathlib import Path
from statistics import mean, median

import pytest

import independiente as control
from test_kpis import percentil

CARPETA = Path(__file__).parent / "dax"
ESPACIOS = [
    Path.home() / "Microsoft" / "Power BI Desktop Store App" / "AnalysisServicesWorkspaces",
    Path.home() / "AppData" / "Local" / "Microsoft" / "Power BI Desktop" / "AnalysisServicesWorkspaces",
]


def ejecutar(puerto: str, consulta: str):
    r = subprocess.run(["dotnet", "run", "consultar.cs", "--", puerto], input=consulta.encode(), cwd=CARPETA, capture_output=True)
    if r.returncode:
        raise RuntimeError(r.stderr.decode(errors="replace")[-800:])
    return json.loads(r.stdout.decode("utf-8-sig"))


@pytest.fixture(scope="module")
def dax():
    for archivo in (a for e in ESPACIOS for a in e.glob("*/Data/msmdsrv.port.txt")):
        puerto = archivo.read_text(encoding="utf-16-le").strip("\ufeff\r\n ")
        try:
            if ejecutar(puerto, 'EVALUATE ROW("n", COUNTROWS(Hechos_Etapa), "m", [Cumplimiento SLA])')[0][0]:
                return lambda consulta: ejecutar(puerto, consulta)
        except (RuntimeError, IndexError):
            continue
    pytest.skip("No hay un informe PanelSla abierto y actualizado en Power BI Desktop")


def test_cumplimiento_por_proceso_y_mes(dax, sql):
    filas = dax("""EVALUATE FILTER(SUMMARIZECOLUMNS(Dim_Fecha[AnioMes], Dim_Proceso[Proceso],
        "c", [Casos cerrados], "e", [Cerrados en plazo], "k", [Cumplimiento SLA]), [c] > 0)""")
    esperado = {(m, p): (c, e) for m, p, c, e in sql(control.CUMPLIMIENTO)}
    assert {(m, p): (c, e or 0) for m, p, c, e, _ in filas} == esperado
    for mes, proceso, _, _, k in filas:
        cerrados, en_plazo = esperado[mes, proceso]
        assert (k or 0) == pytest.approx(en_plazo / cerrados)


def test_totales_y_abiertos(dax, sql):
    fila = dax("""EVALUATE ROW("a", [Cumplimiento SLA], "b", [Casos cerrados], "c", [Casos abiertos],
        "d", [Abiertos vencidos], "e", [Vencen en 24 h], "f", [Riesgo alto], "g", [Casos por riesgo], "h", [Horas pendientes])""")[0]
    filas = sql(control.CUMPLIMIENTO)
    cerrados, en_plazo = sum(f[2] for f in filas), sum(f[3] for f in filas)
    abiertos = sum(f[1] for f in sql(control.CARGA))
    alto, horas = sql("SELECT COUNT(CASE WHEN NivelRiesgo = 'Alto' THEN 1 END), SUM(HorasEstimadas) FROM bi.RiesgoCaso")[0]
    assert fila[0] == pytest.approx(en_plazo / cerrados)
    assert fila[1:7] == [cerrados, abiertos, len(sql(control.VENCIDOS)), len(sql(control.VENCEN_24H)), alto, abiertos]
    assert fila[7] == pytest.approx(float(horas))


def test_el_filtro_de_mes_no_borra_los_abiertos(dax, sql):
    fila = dax("""EVALUATE CALCULATETABLE(ROW("a", [Casos abiertos], "b", [Abiertos vencidos], "c", [Vencen en 24 h]),
        Dim_Fecha[AnioMes] = "2026-03")""")[0]
    assert fila == [sum(f[1] for f in sql(control.CARGA)), len(sql(control.VENCIDOS)), len(sql(control.VENCEN_24H))]


def test_ingresados_por_mes(dax, sql):
    filas = dax('EVALUATE FILTER(SUMMARIZECOLUMNS(Dim_Fecha[AnioMes], "n", [Casos ingresados]), [n] > 0)')
    esperado = sql("SELECT LEFT(CONVERT(varchar(10), FechaIngreso, 23), 7), COUNT(*) FROM stg.Caso GROUP BY LEFT(CONVERT(varchar(10), FechaIngreso, 23), 7)")
    assert dict(map(tuple, filas)) == dict(map(tuple, esperado))


def test_mes_anterior(dax, sql):
    filas = dax("""EVALUATE CALCULATETABLE(ROW("a", [Cumplimiento mes anterior], "v", [Variación mensual (pp)]), Dim_Fecha[AnioMes] = "2026-04")""")
    totales = defaultdict(lambda: [0, 0])
    for mes, _, c, e in sql(control.CUMPLIMIENTO):
        totales[mes][0] += c
        totales[mes][1] += e
    marzo, abril = (totales[m][1] / totales[m][0] for m in ("2026-03", "2026-04"))
    assert filas[0] == pytest.approx([marzo, (abril - marzo) * 100])


def test_tiempo_por_etapa(dax, sql):
    por_par, por_etapa = defaultdict(list), defaultdict(list)
    for proceso, etapa, _, minutos in sql(control.ETAPAS):
        por_par[proceso, etapa].append(minutos)
        por_etapa[etapa].append(minutos)
    filas = dax("""EVALUATE SUMMARIZECOLUMNS(Dim_Proceso[Proceso], Dim_Etapa[Etapa],
        "a", [Horas promedio], "b", [Horas mediana], "c", [Horas P90], "d", [Etapas terminadas])""")
    assert len(filas) == len(por_par)
    for proceso, etapa, *valores in filas:
        m = por_par[proceso, etapa]
        assert valores == pytest.approx([mean(m) / 60, median(m) / 60, percentil(m, 0.9) / 60, len(m)])

    peor = max(por_etapa, key=lambda e: mean(por_etapa[e]))
    assert dax('EVALUATE ROW("e", [Etapa que más demora])') == [[peor]]
    total = sum(sum(m) for m in por_etapa.values())
    for etapa, parte in dax('EVALUATE SUMMARIZECOLUMNS(Dim_Etapa[Etapa], "p", [Parte del tiempo])'):
        assert parte == pytest.approx(sum(por_etapa[etapa]) / total)


def test_carga_por_responsable(dax, sql):
    filas = dax("""EVALUATE SUMMARIZECOLUMNS(Dim_Responsable[Responsable], "a", [Casos abiertos], "v", [Abiertos vencidos], "f", [Carga frente al promedio])""")
    esperado = {r: (a, v) for r, a, v in sql(control.CARGA)}
    assert {r: (a, v) for r, a, v, _ in filas} == esperado
    promedio = mean(a for a, _ in esperado.values())
    for responsable, *_, factor in filas:
        assert (factor or 0) == pytest.approx(esperado[responsable][0] / promedio)


def test_calidad_de_la_alerta(dax, sql):
    filas = dax('EVALUATE SUMMARIZECOLUMNS(EvaluacionRiesgo[Alerta], "p", [Precisión], "c", [Cobertura])')
    esperado = {a: (float(p), float(c)) for a, p, c in sql("SELECT Alerta, PrecisionAlerta, Cobertura FROM bi.EvaluacionRiesgo")}
    assert len(filas) == len(esperado) == 3
    for alerta, precision, cobertura in filas:
        assert (precision, cobertura) == pytest.approx(esperado[alerta], abs=1e-4)
