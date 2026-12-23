"""Horas hábiles de Ecuador.

Idea central: cada instante se convierte en una «posición hábil», que es la
cantidad de minutos laborables transcurridos desde INICIO_CALENDARIO. Con eso:

* duración hábil entre dos fechas = resta de posiciones
* fecha límite = posición de ingreso + SLA, convertida otra vez en fecha
"""

import csv
from bisect import bisect_left
from datetime import date, datetime, time, timedelta
from pathlib import Path

APERTURA = time(8, 30)
CIERRE = time(16, 30)
MINUTOS_DIA = 480  # 8 horas

INICIO_CALENDARIO = date(2026, 1, 1)
FIN_CALENDARIO = date(2027, 12, 31)

RUTA_FERIADOS = Path(__file__).resolve().parent.parent / "datos" / "feriados.csv"


def leer_feriados(ruta: Path = RUTA_FERIADOS) -> dict[date, str]:
    with open(ruta, encoding="utf-8", newline="") as archivo:
        return {
            date.fromisoformat(fila["fecha"]): fila["nombre"]
            for fila in csv.DictReader(archivo)
        }


class Calendario:
    def __init__(self, feriados: dict[date, str] | None = None):
        self.feriados = leer_feriados() if feriados is None else feriados
        self.dias_habiles: list[date] = []
        dia = INICIO_CALENDARIO
        while dia <= FIN_CALENDARIO:
            if self.es_habil(dia):
                self.dias_habiles.append(dia)
            dia += timedelta(days=1)

    def es_habil(self, dia: date) -> bool:
        return dia.weekday() < 5 and dia not in self.feriados

    def posicion(self, instante: datetime) -> int:
        """Minutos hábiles acumulados hasta `instante`."""
        dia = instante.date()
        if not INICIO_CALENDARIO <= dia <= FIN_CALENDARIO:
            raise ValueError(f"{dia} está fuera del calendario")
        previos = bisect_left(self.dias_habiles, dia) * MINUTOS_DIA
        if not self.es_habil(dia):
            return previos
        apertura = datetime.combine(dia, APERTURA)
        minutos = int((instante - apertura).total_seconds() // 60)
        return previos + min(max(minutos, 0), MINUTOS_DIA)

    def instante(self, posicion: int) -> datetime:
        """Inversa de `posicion`.

        El final de una jornada se escribe como 16:30 de ese día y no como
        08:30 del siguiente, para que un plazo que vence al cierre venza hoy.
        """
        indice, minutos = divmod(posicion, MINUTOS_DIA)
        if minutos == 0 and indice > 0:
            indice, minutos = indice - 1, MINUTOS_DIA
        apertura = datetime.combine(self.dias_habiles[indice], APERTURA)
        return apertura + timedelta(minutes=minutos)

    def sumar_horas(self, desde: datetime, horas: int) -> datetime:
        return self.instante(self.posicion(desde) + horas * 60)

    def minutos_entre(self, desde: datetime, hasta: datetime) -> int:
        return self.posicion(hasta) - self.posicion(desde)
