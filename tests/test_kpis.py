"""Cada KPI de las vistas bi contra una consulta independiente sobre los datos crudos."""

from collections import defaultdict
from statistics import mean, median

import pytest

import independiente as control
from etl.calendario import Calendario
from etl.generar import FECHA_CORTE


def percentil(valores, p):
    """Interpolación lineal, igual que PERCENTILE_CONT y PERCENTILE.INC."""
    orden = sorted(valores)
    posicion = (len(orden) - 1) * p
    base = int(posicion)
    siguiente = orden[min(base + 1, len(orden) - 1)]
    return orden[base] + (siguiente - orden[base]) * (posicion - base)


@pytest.fixture(scope="module")
def minutos(sql):
    grupos = defaultdict(list)
    for proceso, etapa, _, valor in sql(control.ETAPAS):
        grupos[proceso, etapa].append(valor)
    return grupos


def test_cumplimiento_por_proceso_y_mes(sql):
    panel = {(m, p): (c, e, float(k)) for m, p, c, e, k in
             sql("SELECT AnioMes, Proceso, Cerrados, EnPlazo, Cumplimiento FROM bi.KpiCumplimiento")}
    esperado = {(m, p): (c, e) for m, p, c, e in sql(control.CUMPLIMIENTO)}
    assert panel.keys() == esperado.keys()
    for clave, (cerrados, en_plazo) in esperado.items():
        assert panel[clave][:2] == (cerrados, en_plazo)
        assert panel[clave][2] == pytest.approx(en_plazo / cerrados, abs=1e-4)


def test_vencen_en_24_horas(sql):
    panel = {f[0] for f in sql("SELECT CasoId FROM bi.RiesgoCaso WHERE VenceEn24h = 1")}
    esperado = {f[0] for f in sql(control.VENCEN_24H)}
    assert panel == esperado and esperado


def test_vencidos_aparte(sql):
    panel = {f[0] for f in sql("SELECT CasoId FROM bi.RiesgoCaso WHERE NivelRiesgo = 'Vencido'")}
    esperado = {f[0] for f in sql(control.VENCIDOS)}
    assert panel == esperado and esperado
    # Ninguno está contado como cerrado
    assert not sql("SELECT 1 FROM bi.Hechos_Caso h JOIN bi.RiesgoCaso r ON r.CasoId = h.CasoId WHERE h.Estado = 'Cerrado'")


def test_tiempo_por_etapa(sql, minutos):
    filas = sql("SELECT Proceso, Etapa, Terminadas, PromedioHoras, MedianaHoras, P90Horas FROM bi.KpiEtapa")
    assert len(filas) == len(minutos) == 25
    for proceso, etapa, n, promedio, mediana, p90 in filas:
        valores = minutos[proceso, etapa]
        assert n == len(valores)
        assert float(promedio) == pytest.approx(mean(valores) / 60, abs=0.011)
        assert float(mediana) == pytest.approx(median(valores) / 60, abs=0.011)
        assert float(p90) == pytest.approx(percentil(valores, 0.9) / 60, abs=0.011)


def test_carga_por_responsable(sql):
    panel = {tuple(f) for f in sql("SELECT Responsable, Abiertos, Vencidos FROM bi.KpiCarga")}
    assert panel == {tuple(f) for f in sql(control.CARGA)}


def test_resumen(sql):
    r = sql("SELECT Cerrados, Cumplimiento, Abiertos, Vencidos, VencenEn24h FROM bi.Resumen")[0]
    filas = sql(control.CUMPLIMIENTO)
    cerrados, en_plazo = sum(f[2] for f in filas), sum(f[3] for f in filas)
    assert (r[0], r[3], r[4]) == (cerrados, len(sql(control.VENCIDOS)), len(sql(control.VENCEN_24H)))
    assert float(r[1]) == pytest.approx(en_plazo / cerrados, abs=1e-4)
    assert r[2] == sum(f[1] for f in sql(control.CARGA))


def test_regla_de_riesgo_reescrita_en_python(sql):
    """Vuelve a programar la regla desde stg, sin mirar la función SQL."""
    cal = Calendario()
    ahora = cal.posicion(FECHA_CORTE)
    orden = {e: o for e, o in sql("SELECT EtapaId, Orden FROM stg.Etapa")}
    sla = dict(sql("SELECT ProcesoId, SlaHoras FROM stg.Proceso"))
    historia, actuales = defaultdict(list), {}
    for caso, proceso, responsable, limite, etapa, inicio, fin in sql("""
            SELECT c.CasoId, c.ProcesoId, c.ResponsableId, c.FechaLimite, e.EtapaId, e.Inicio, e.Fin
            FROM stg.Caso c JOIN stg.CasoEtapa e ON e.CasoId = c.CasoId"""):
        if fin:
            historia[proceso, etapa].append(cal.minutos_entre(inicio, fin))
        else:
            actuales[caso] = (proceso, responsable, limite, etapa, ahora - cal.posicion(inicio))
    carga = defaultdict(int)
    for _, responsable, *_ in actuales.values():
        carga[responsable] += 1
    promedio = sum(carga.values()) / len(carga)

    esperado = {}
    for caso, (proceso, responsable, limite, etapa, lleva) in actuales.items():
        largas = [m for m in historia[proceso, etapa] if m >= lleva]
        pendiente = median(largas) - lleva if largas else median(historia[proceso, etapa])
        pendiente += sum(median(historia[proceso, e]) for e, o in orden.items() if o > orden[etapa])
        factor = round(min(max(carga[responsable] / promedio, 0.8), 1.5), 2)
        restantes = (cal.posicion(limite) - ahora) / 60
        holgura = restantes - pendiente * factor / 60
        nivel = ("Vencido" if limite < FECHA_CORTE else "Alto" if holgura < 0
                 else "Medio" if holgura < 0.2 * sla[proceso] else "Bajo")
        esperado[caso] = (nivel, holgura)

    panel = {c: (n, float(h)) for c, n, h in sql("SELECT CasoId, NivelRiesgo, HolguraHoras FROM bi.RiesgoCaso")}
    assert panel.keys() == esperado.keys()
    for caso, (nivel, holgura) in esperado.items():
        assert panel[caso][1] == pytest.approx(holgura, abs=0.02)
        assert panel[caso][0] == nivel


def test_la_evaluacion_no_mira_el_futuro(sql):
    """En un corte pasado, borrar lo que ocurrió después no debe cambiar la predicción."""
    from etl.cargar import conectar, nombre_base
    corte = "2026-06-17T10:00:00"
    consulta = f"SELECT CasoId, NivelRiesgo, HolguraHoras FROM dw.fn_RiesgoCaso(CAST('{corte}' AS datetime2(0))) ORDER BY CasoId"
    con = conectar(nombre_base())
    try:
        con_futuro = [tuple(f) for f in con.execute(consulta).fetchall()]
        con.execute(f"DELETE dw.Hechos_Etapa WHERE Inicio > '{corte}'")
        con.execute(f"UPDATE dw.Hechos_Etapa SET Fin = NULL, FechaFinKey = NULL, MinutosHabiles = NULL WHERE Fin > '{corte}'")
        con.execute(f"DELETE dw.Hechos_Caso WHERE FechaIngreso > '{corte}'")
        con.execute(f"UPDATE dw.Hechos_Caso SET FechaCierre = NULL, FechaCierreKey = NULL, MinutosHabiles = NULL WHERE FechaCierre > '{corte}'")
        assert [tuple(f) for f in con.execute(consulta).fetchall()] == con_futuro and con_futuro
    finally:
        con.rollback()
        con.close()
