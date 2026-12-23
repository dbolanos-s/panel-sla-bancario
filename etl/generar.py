"""Genera casos ficticios con una semilla fija.

Simula la operación evento por evento: llega un caso, se asigna a un
responsable y recorre cinco etapas. Cuantos más casos abiertos tiene el
responsable al empezar una etapa, más tarda. Al llegar a la fecha de corte
la simulación se detiene y lo que no terminó queda abierto.

Uso:  python -m etl.generar
"""

import csv
import heapq
import math
import random
from datetime import date, datetime, timedelta
from pathlib import Path

from etl.calendario import Calendario

SEMILLA = 2027
PRIMER_DIA = date(2026, 1, 5)
FECHA_CORTE = datetime(2026, 12, 22, 10, 0)
SALIDA = Path(__file__).resolve().parent.parent / "datos" / "generados"

# id, nombre, SLA en horas hábiles, peso en la demanda
PROCESOS = [
    ("P01", "Apertura de cuenta", 16, 0.34),
    ("P02", "Servicio de cobro", 40, 0.16),
    ("P03", "Actualización de firmas", 24, 0.22),
    ("P04", "Certificado bancario", 8, 0.18),
    ("P05", "Reclamo de tarjeta", 80, 0.10),
]
ETAPAS = [
    ("E1", "Recepción", 1),
    ("E2", "Validación documental", 2),
    ("E3", "Aprobación", 3),
    ("E4", "Ejecución", 4),
    ("E5", "Notificación", 5),
]
# Parte del SLA que consume cada etapa en un caso típico (suma < 1).
REPARTO = {
    "P01": (0.05, 0.27, 0.16, 0.09, 0.03),
    "P02": (0.04, 0.17, 0.28, 0.12, 0.03),
    "P03": (0.05, 0.30, 0.14, 0.09, 0.03),
    "P04": (0.08, 0.16, 0.16, 0.18, 0.05),
    "P05": (0.03, 0.22, 0.26, 0.10, 0.02),
}
# Nombres inventados. El peso hace que la carga no sea pareja.
RESPONSABLES = [
    ("R01", "Ana Cedeño", "Equipo Norte", 1.0),
    ("R02", "Bruno Macías", "Equipo Norte", 1.5),
    ("R03", "Carla Yagual", "Equipo Norte", 0.8),
    ("R04", "Diego Quimí", "Equipo Centro", 1.1),
    ("R05", "Elena Tomalá", "Equipo Centro", 0.9),
    ("R06", "Fabián Reyes", "Equipo Centro", 1.3),
    ("R07", "Gina Pilay", "Equipo Sur", 0.8),
    ("R08", "Hugo Lindao", "Equipo Sur", 1.0),
]
CASOS_POR_DIA = 12
DEMANDA_MES = {1: 0.85, 3: 1.1, 6: 1.05, 11: 1.15, 12: 1.25}
CARGA_NORMAL = 4
DISPERSION = 0.5


def _elegir(azar: random.Random, opciones):
    return azar.choices(opciones, weights=[o[-1] for o in opciones])[0]


def _llegadas(azar: random.Random, cal: Calendario):
    """Instantes de ingreso. Uno de cada diez llega fuera de horario."""
    for dia in cal.dias_habiles:
        if not PRIMER_DIA <= dia <= FECHA_CORTE.date():
            continue
        esperados = CASOS_POR_DIA * DEMANDA_MES.get(dia.month, 1.0)
        for _ in range(max(0, round(azar.gauss(esperados, 2.5)))):
            if azar.random() < 0.10:
                minuto = azar.randrange(16 * 60 + 31, 23 * 60)
            else:
                minuto = 8 * 60 + 30 + azar.randrange(480)
            yield datetime.combine(dia, datetime.min.time()) + timedelta(minutes=minuto)


def simular(semilla: int = SEMILLA):
    azar = random.Random(semilla)
    cal = Calendario()
    corte = cal.posicion(FECHA_CORTE)

    casos = []
    for numero, ingreso in enumerate(sorted(_llegadas(azar, cal)), start=1):
        if ingreso > FECHA_CORTE:
            break
        proceso = _elegir(azar, PROCESOS)
        casos.append({
            "caso_id": f"CASO-{numero:05d}",
            "proceso_id": proceso[0],
            "responsable_id": _elegir(azar, RESPONSABLES)[0],
            "fecha_ingreso": ingreso,
            "fecha_limite": cal.sumar_horas(ingreso, proceso[2]),
            "fecha_cierre": None,
        })

    sla = {p[0]: p[2] * 60 for p in PROCESOS}
    abiertos = {r[0]: 0 for r in RESPONSABLES}
    etapas = []
    # Evento = (posición hábil, desempate, índice del caso, etapa que empieza)
    eventos = [(cal.posicion(c["fecha_ingreso"]), i, i, 0) for i, c in enumerate(casos)]
    heapq.heapify(eventos)
    secuencia = len(eventos)

    while eventos:
        posicion, _, i, n = heapq.heappop(eventos)
        if posicion > corte:
            break
        caso = casos[i]
        responsable = caso["responsable_id"]
        if n == len(ETAPAS):
            caso["fecha_cierre"] = cal.instante(posicion)
            abiertos[responsable] -= 1
            continue
        if n == 0:
            abiertos[responsable] += 1
        carga = min(max(math.sqrt(abiertos[responsable] / CARGA_NORMAL), 0.7), 1.8)
        tipico = REPARTO[caso["proceso_id"]][n] * sla[caso["proceso_id"]]
        minutos = max(5, round(tipico * carga * azar.lognormvariate(0, DISPERSION)))
        fin = posicion + minutos
        etapas.append({
            "caso_id": caso["caso_id"],
            "etapa_id": ETAPAS[n][0],
            "inicio": caso["fecha_ingreso"] if n == 0 else cal.instante(posicion),
            "fin": cal.instante(fin) if fin <= corte else None,
        })
        heapq.heappush(eventos, (fin, secuencia, i, n + 1))
        secuencia += 1

    etapas.sort(key=lambda e: (e["caso_id"], e["etapa_id"]))
    return casos, etapas


def _escribir(ruta: Path, columnas, filas):
    with open(ruta, "w", encoding="utf-8", newline="") as archivo:
        salida = csv.writer(archivo, lineterminator="\n")
        salida.writerow(columnas)
        for fila in filas:
            salida.writerow([
                v.isoformat(sep=" ") if isinstance(v, datetime) else ("" if v is None else v)
                for v in fila
            ])


def guardar(destino: Path = SALIDA, semilla: int = SEMILLA) -> tuple[int, int]:
    destino.mkdir(parents=True, exist_ok=True)
    casos, etapas = simular(semilla)
    _escribir(destino / "procesos.csv", ("proceso_id", "nombre", "sla_horas"), [p[:3] for p in PROCESOS])
    _escribir(destino / "etapas.csv", ("etapa_id", "nombre", "orden"), ETAPAS)
    _escribir(destino / "responsables.csv", ("responsable_id", "nombre", "equipo"), [r[:3] for r in RESPONSABLES])
    _escribir(destino / "casos.csv", tuple(casos[0]), [c.values() for c in casos])
    _escribir(destino / "casos_etapas.csv", tuple(etapas[0]), [e.values() for e in etapas])
    return len(casos), len(etapas)


if __name__ == "__main__":
    n_casos, n_etapas = guardar()
    print(f"Casos: {n_casos}, Etapas: {n_etapas}, Carpeta: {SALIDA}")
