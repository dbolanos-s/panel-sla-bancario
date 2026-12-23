"""Consultas de control. No usan el modelo (dw) ni las vistas (bi).

Parten de los datos crudos (stg) y calculan las horas hábiles de otra forma:
suman, día por día, los minutos que se cruzan con 08:30-16:30. El modelo resta
posiciones acumuladas. Si los dos caminos dan lo mismo, el error tendría que
estar repetido en ambos.
"""

CORTE = "(SELECT FechaCorte FROM dw.Parametro)"

CUMPLIMIENTO = """
SELECT LEFT(CONVERT(varchar(10), c.FechaCierre, 23), 7) AS Mes, p.Nombre, COUNT(*),
       COUNT(CASE WHEN c.FechaCierre <= c.FechaLimite THEN 1 END)
FROM stg.Caso c JOIN stg.Proceso p ON p.ProcesoId = c.ProcesoId
WHERE c.FechaCierre IS NOT NULL
GROUP BY LEFT(CONVERT(varchar(10), c.FechaCierre, 23), 7), p.Nombre
"""

VENCEN_24H = f"""
SELECT CasoId FROM stg.Caso
WHERE FechaCierre IS NULL AND FechaLimite BETWEEN {CORTE} AND DATEADD(DAY, 1, {CORTE})
"""

VENCIDOS = f"SELECT CasoId FROM stg.Caso WHERE FechaCierre IS NULL AND FechaLimite < {CORTE}"

CARGA = f"""
SELECT r.Nombre,
       (SELECT COUNT(*) FROM stg.Caso c WHERE c.ResponsableId = r.ResponsableId AND c.FechaCierre IS NULL),
       (SELECT COUNT(*) FROM stg.Caso c WHERE c.ResponsableId = r.ResponsableId AND c.FechaCierre IS NULL
                                          AND c.FechaLimite < {CORTE})
FROM stg.Responsable r
"""

# Minutos hábiles de cada etapa terminada, sumando día por día.
ETAPAS = """
SELECT p.Nombre, e.Nombre, ce.CasoId, COALESCE(SUM(
         CASE WHEN DATEPART(WEEKDAY, DATEADD(DAY, @@DATEFIRST - 1, d.Dia)) <= 5 AND f.Fecha IS NULL AND x.Hasta > x.Desde
              THEN DATEDIFF(MINUTE, x.Desde, x.Hasta) ELSE 0 END), 0) AS Minutos
FROM stg.CasoEtapa ce
JOIN stg.Caso c ON c.CasoId = ce.CasoId
JOIN stg.Proceso p ON p.ProcesoId = c.ProcesoId
JOIN stg.Etapa e ON e.EtapaId = ce.EtapaId
CROSS APPLY GENERATE_SERIES(0, DATEDIFF(DAY, ce.Inicio, ce.Fin)) s
CROSS APPLY (SELECT DATEADD(DAY, s.value, CAST(CAST(ce.Inicio AS date) AS datetime2(0))) AS Dia) d
CROSS APPLY (SELECT GREATEST(ce.Inicio, DATEADD(MINUTE, 510, d.Dia)) AS Desde,
                    LEAST(ce.Fin, DATEADD(MINUTE, 990, d.Dia)) AS Hasta) x
LEFT JOIN stg.Feriado f ON f.Fecha = CAST(d.Dia AS date)
WHERE ce.Fin IS NOT NULL
GROUP BY p.Nombre, e.Nombre, ce.CasoId
"""
