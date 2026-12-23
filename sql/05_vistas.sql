------------------------------------------------------------ Modelo para Power BI
CREATE OR ALTER VIEW bi.Dim_Fecha AS
SELECT FechaKey, Fecha, Anio, Mes, NombreMes, AnioMes, DiaSemana, NombreFeriado, EsHabil FROM dw.Dim_Fecha;
GO
CREATE OR ALTER VIEW bi.Dim_Proceso AS SELECT ProcesoKey, Nombre AS Proceso, SlaHoras FROM dw.Dim_Proceso;
GO
CREATE OR ALTER VIEW bi.Dim_Etapa AS SELECT EtapaKey, Nombre AS Etapa, Orden FROM dw.Dim_Etapa;
GO
CREATE OR ALTER VIEW bi.Dim_Responsable AS SELECT ResponsableKey, Nombre AS Responsable, Equipo FROM dw.Dim_Responsable;
GO
CREATE OR ALTER VIEW bi.Parametro AS SELECT FechaCorte, UltimaCarga FROM dw.Parametro;
GO
-- Riesgo a la fecha de corte, con el motivo en palabras
CREATE OR ALTER VIEW bi.RiesgoCaso AS
SELECT r.CasoId, r.ProcesoKey, p.Nombre AS Proceso, r.ResponsableKey, re.Nombre AS Responsable,
       r.EtapaKey, e.Nombre AS EtapaActual, r.FechaIngreso, r.FechaLimite, r.SlaHoras,
       r.HorasEnEtapa, r.HorasRestantes, r.HorasEstimadas, r.HolguraHoras,
       r.CargaResponsable, r.FactorCarga, r.NivelRiesgo,
       CASE r.NivelRiesgo WHEN 'Vencido' THEN 1 WHEN 'Alto' THEN 2 WHEN 'Medio' THEN 3 ELSE 4 END AS OrdenRiesgo,
       CAST(IIF(r.FechaLimite >= pa.FechaCorte AND r.FechaLimite <= DATEADD(HOUR, 24, pa.FechaCorte), 1, 0) AS bit) AS VenceEn24h,
       CASE WHEN r.NivelRiesgo = 'Vencido'
            THEN CONCAT(N'Venció hace ', FORMAT(-r.HorasRestantes, 'N1', 'es-EC'), N' h hábiles y sigue en ', e.Nombre, N'.')
            ELSE CONCAT(N'Quedan ', FORMAT(r.HorasRestantes, 'N1', 'es-EC'), N' h hábiles y el trabajo pendiente suele tomar ',
                        FORMAT(r.HorasEstimadas, 'N1', 'es-EC'), N' h. Está en ', e.Nombre,
                        N'; responsable con ', r.CargaResponsable, IIF(r.CargaResponsable = 1, N' caso.', N' casos.'))
       END AS Motivo
FROM bi.Parametro pa
CROSS APPLY dw.fn_RiesgoCaso(pa.FechaCorte) r
JOIN dw.Dim_Proceso p ON p.ProcesoKey = r.ProcesoKey
JOIN dw.Dim_Responsable re ON re.ResponsableKey = r.ResponsableKey
JOIN dw.Dim_Etapa e ON e.EtapaKey = r.EtapaKey;
GO
CREATE OR ALTER VIEW bi.Hechos_Caso AS
SELECT CasoId, ProcesoKey, ResponsableKey, FechaIngresoKey, FechaLimiteKey, FechaCierreKey,
       FechaIngreso, FechaLimite, FechaCierre, Estado, CumpleSla,
       CAST(MinutosHabiles / 60.0 AS decimal(9,2)) AS HorasHabiles
FROM dw.Hechos_Caso;
GO
CREATE OR ALTER VIEW bi.Hechos_Etapa AS
SELECT CasoId, EtapaKey, ProcesoKey, ResponsableKey, FechaFinKey, Inicio, Fin,
       CAST(MinutosHabiles / 60.0 AS decimal(9,4)) AS HorasHabiles
FROM dw.Hechos_Etapa;
GO

------------------------------------------------------------ KPI (los usa la API)
-- 1. Cumplimiento = cerrados en plazo / cerrados en el mes
CREATE OR ALTER VIEW bi.KpiCumplimiento AS
SELECT f.AnioMes, p.Nombre AS Proceso, p.SlaHoras,
       COUNT(*) AS Cerrados, SUM(c.CumpleSla) AS EnPlazo,
       CAST(SUM(c.CumpleSla) * 1.0 / COUNT(*) AS decimal(6,4)) AS Cumplimiento
FROM dw.Hechos_Caso c
JOIN dw.Dim_Fecha f ON f.FechaKey = c.FechaCierreKey
JOIN dw.Dim_Proceso p ON p.ProcesoKey = c.ProcesoKey
GROUP BY f.AnioMes, p.Nombre, p.SlaHoras;
GO
-- 3. Tiempo por etapa y proceso (etapas terminadas)
CREATE OR ALTER VIEW bi.KpiEtapa AS
SELECT DISTINCT p.Nombre AS Proceso, e.Nombre AS Etapa, e.Orden,
       COUNT(*) OVER g AS Terminadas,
       CAST(AVG(h.MinutosHabiles / 60.0) OVER g AS decimal(9,2)) AS PromedioHoras,
       CAST(PERCENTILE_CONT(0.5) WITHIN GROUP (ORDER BY h.MinutosHabiles) OVER (PARTITION BY p.Nombre, e.Nombre) / 60.0 AS decimal(9,2)) AS MedianaHoras,
       CAST(PERCENTILE_CONT(0.9) WITHIN GROUP (ORDER BY h.MinutosHabiles) OVER (PARTITION BY p.Nombre, e.Nombre) / 60.0 AS decimal(9,2)) AS P90Horas,
       CAST(AVG(h.MinutosHabiles / 60.0) OVER g / p.SlaHoras AS decimal(6,4)) AS ParteDelSla
FROM dw.Hechos_Etapa h
JOIN dw.Dim_Etapa e ON e.EtapaKey = h.EtapaKey
JOIN dw.Dim_Proceso p ON p.ProcesoKey = h.ProcesoKey
WHERE h.Fin IS NOT NULL
WINDOW g AS (PARTITION BY p.Nombre, e.Nombre);
GO
-- 4. Carga por responsable (incluye a quien no tiene casos abiertos)
CREATE OR ALTER VIEW bi.KpiCarga AS
SELECT re.Nombre AS Responsable, re.Equipo,
       COUNT(r.CasoId) AS Abiertos,
       COUNT(CASE WHEN r.NivelRiesgo = 'Vencido' THEN 1 END) AS Vencidos,
       COUNT(CASE WHEN r.NivelRiesgo = 'Alto' THEN 1 END) AS RiesgoAlto,
       COALESCE(SUM(r.HorasEstimadas), 0) AS HorasPendientes
FROM dw.Dim_Responsable re
LEFT JOIN bi.RiesgoCaso r ON r.ResponsableKey = re.ResponsableKey
GROUP BY re.Nombre, re.Equipo;
GO
-- Calidad de la alerta: regla propuesta frente a dos alertas comunes
CREATE OR ALTER VIEW bi.EvaluacionRiesgo AS
SELECT v.Orden, v.Alerta,
       COUNT(*) AS Observaciones,
       SUM(IIF(v.Aviso = 1 AND e.Incumplio = 1, 1, 0)) AS Aciertos,
       SUM(IIF(v.Aviso = 1 AND e.Incumplio = 0, 1, 0)) AS FalsasAlarmas,
       SUM(IIF(v.Aviso = 0 AND e.Incumplio = 1, 1, 0)) AS NoAvisados,
       CAST(SUM(IIF(v.Aviso = 1 AND e.Incumplio = 1, 1.0, 0)) / NULLIF(SUM(IIF(v.Aviso = 1, 1, 0)), 0) AS decimal(6,4)) AS PrecisionAlerta,
       CAST(SUM(IIF(v.Aviso = 1 AND e.Incumplio = 1, 1.0, 0)) / NULLIF(SUM(IIF(e.Incumplio = 1, 1, 0)), 0) AS decimal(6,4)) AS Cobertura,
       CAST(AVG(IIF(v.Aviso = 1 AND e.Incumplio = 1, e.HorasRestantes, NULL)) AS decimal(9,2)) AS HorasAnticipacion
FROM dw.EvaluacionRiesgo e
CROSS APPLY (VALUES (1, N'Riesgo proyectado (Alto)', e.AlertaRegla),
                    (2, N'Vence en 24 h', e.Alerta24h),
                    (3, N'80 % del SLA consumido', e.Alerta80)) v (Orden, Alerta, Aviso)
GROUP BY v.Orden, v.Alerta;
GO
-- Totales para tarjetas y para la API
CREATE OR ALTER VIEW bi.Resumen AS
SELECT pa.FechaCorte, pa.UltimaCarga,
       (SELECT COUNT(*) FROM dw.Hechos_Caso WHERE Estado = 'Cerrado') AS Cerrados,
       (SELECT CAST(AVG(CumpleSla * 1.0) AS decimal(6,4)) FROM dw.Hechos_Caso WHERE Estado = 'Cerrado') AS Cumplimiento,
       r.Abiertos, r.Vencidos, r.VencenEn24h, r.RiesgoAlto
FROM bi.Parametro pa
CROSS JOIN (SELECT COUNT(*) AS Abiertos, SUM(IIF(NivelRiesgo = 'Vencido', 1, 0)) AS Vencidos,
                   SUM(CAST(VenceEn24h AS int)) AS VencenEn24h, SUM(IIF(NivelRiesgo = 'Alto', 1, 0)) AS RiesgoAlto
            FROM bi.RiesgoCaso) r;
GO
