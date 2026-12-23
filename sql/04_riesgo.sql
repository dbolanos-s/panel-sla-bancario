-- Regla de riesgo proyectado. Recibe la fecha de corte y usa SOLO lo que se
-- sabía en ese momento, así se puede probar en el pasado sin hacer trampa.
-- Los pasos intermedios se guardan en variables de tabla: escritos como una sola
-- consulta, SQL Server recalculaba las medianas muchas veces y era mucho más lento.
IF OBJECTPROPERTY(OBJECT_ID('dw.fn_RiesgoCaso'), 'IsInlineFunction') = 1 DROP FUNCTION dw.fn_RiesgoCaso;
GO
CREATE OR ALTER FUNCTION dw.fn_RiesgoCaso (@Corte datetime2(0))
RETURNS @Riesgo TABLE (
    CasoId varchar(20) PRIMARY KEY, ProcesoKey int, ResponsableKey int, EtapaKey int,
    FechaIngreso datetime2(0), FechaLimite datetime2(0), SlaHoras int,
    HorasEnEtapa decimal(9,2), HorasRestantes decimal(9,2), HorasEstimadas decimal(9,2),
    CargaResponsable int, FactorCarga decimal(4,2), HolguraHoras decimal(9,2), NivelRiesgo varchar(10))
AS
BEGIN
    DECLARE @Ahora int = (SELECT Posicion FROM dw.fn_MinutoHabil(@Corte));
    DECLARE @Abiertos TABLE (
        CasoId varchar(20) PRIMARY KEY, ProcesoKey int, ResponsableKey int, EtapaKey int, Orden int, SlaHoras int,
        FechaIngreso datetime2(0), FechaLimite datetime2(0), MinRestantes int, MinEnEtapa int);
    DECLARE @Medianas TABLE (ProcesoKey int, EtapaKey int, Mediana float, PRIMARY KEY (ProcesoKey, EtapaKey));
    DECLARE @Actual TABLE (CasoId varchar(20) PRIMARY KEY, Mediana float);

    -- 1. Casos abiertos en el corte y la etapa en la que estaban
    INSERT @Abiertos
    SELECT c.CasoId, c.ProcesoKey, c.ResponsableKey, he.EtapaKey, e.Orden, p.SlaHoras,
           c.FechaIngreso, c.FechaLimite, lim.Posicion - @Ahora, @Ahora - ini.Posicion
    FROM dw.Hechos_Caso c
    JOIN dw.Hechos_Etapa he ON he.CasoId = c.CasoId AND he.Inicio <= @Corte AND (he.Fin IS NULL OR he.Fin > @Corte)
    JOIN dw.Dim_Etapa e ON e.EtapaKey = he.EtapaKey
    JOIN dw.Dim_Proceso p ON p.ProcesoKey = c.ProcesoKey
    CROSS APPLY dw.fn_MinutoHabil(c.FechaLimite) lim
    CROSS APPLY dw.fn_MinutoHabil(he.Inicio) ini
    WHERE c.FechaIngreso <= @Corte AND (c.FechaCierre IS NULL OR c.FechaCierre > @Corte);

    -- 2. Mediana histórica por proceso y etapa: solo etapas terminadas hasta el corte
    INSERT @Medianas
    SELECT DISTINCT ProcesoKey, EtapaKey,
           PERCENTILE_CONT(0.5) WITHIN GROUP (ORDER BY MinutosHabiles) OVER (PARTITION BY ProcesoKey, EtapaKey)
    FROM dw.Hechos_Etapa WHERE Fin <= @Corte;

    -- 3. Etapa actual: mediana de las que duraron al menos lo que esta ya lleva
    INSERT @Actual
    SELECT DISTINCT ab.CasoId,
           PERCENTILE_CONT(0.5) WITHIN GROUP (ORDER BY h.MinutosHabiles) OVER (PARTITION BY ab.CasoId)
    FROM @Abiertos ab
    JOIN dw.Hechos_Etapa h ON h.ProcesoKey = ab.ProcesoKey AND h.EtapaKey = ab.EtapaKey
                          AND h.Fin <= @Corte AND h.MinutosHabiles >= ab.MinEnEtapa;

    -- 4. Etapas que faltan después de la actual
    WITH Siguientes AS (
        SELECT ab.CasoId, SUM(m.Mediana) AS Minutos
        FROM @Abiertos ab
        JOIN @Medianas m ON m.ProcesoKey = ab.ProcesoKey
        JOIN dw.Dim_Etapa s ON s.EtapaKey = m.EtapaKey AND s.Orden > ab.Orden
        GROUP BY ab.CasoId
    ),
    -- 5. Carga del responsable frente al promedio, entre 0,8 y 1,5
    Carga AS (
        SELECT ResponsableKey, COUNT(*) AS Casos,
               CAST(LEAST(GREATEST(COUNT(*) / AVG(COUNT(*) * 1.0) OVER (), 0.8), 1.5) AS decimal(4,2)) AS Factor
        FROM @Abiertos GROUP BY ResponsableKey
    ),
    Horas AS (
        SELECT ab.*, ca.Casos, ca.Factor,
               CAST(ab.MinRestantes / 60.0 AS decimal(9,2)) AS HorasRestantes,
               -- Si ninguna etapa pasada duró tanto como la actual, se usa la mediana completa
               CAST((COALESCE(act.Mediana - ab.MinEnEtapa, med.Mediana, 0) + COALESCE(sig.Minutos, 0))
                    * ca.Factor / 60.0 AS decimal(9,2)) AS HorasEstimadas
        FROM @Abiertos ab
        JOIN Carga ca ON ca.ResponsableKey = ab.ResponsableKey
        LEFT JOIN @Medianas med ON med.ProcesoKey = ab.ProcesoKey AND med.EtapaKey = ab.EtapaKey
        LEFT JOIN @Actual act ON act.CasoId = ab.CasoId
        LEFT JOIN Siguientes sig ON sig.CasoId = ab.CasoId
    )
    INSERT @Riesgo
    SELECT CasoId, ProcesoKey, ResponsableKey, EtapaKey, FechaIngreso, FechaLimite, SlaHoras,
           MinEnEtapa / 60.0, HorasRestantes, HorasEstimadas, Casos, Factor, HorasRestantes - HorasEstimadas,
           CASE WHEN FechaLimite < @Corte THEN 'Vencido'
                WHEN HorasRestantes < HorasEstimadas THEN 'Alto'
                WHEN HorasRestantes - HorasEstimadas < 0.2 * SlaHoras THEN 'Medio'
                ELSE 'Bajo' END
    FROM Horas;
    RETURN;
END;
GO

-- Aplica la regla cada miércoles a las 10:00 y guarda lo que pasó después.
CREATE OR ALTER PROCEDURE dw.EvaluarRiesgo
AS
BEGIN
    SET NOCOUNT ON;
    SET XACT_ABORT ON;
    DECLARE @Final datetime2(0) = (SELECT FechaCorte FROM dw.Parametro);
    DECLARE @Corte datetime2(0) = '2026-03-04T10:00:00';   -- deja dos meses de historia previa

    BEGIN TRANSACTION;
    DELETE dw.EvaluacionRiesgo;
    WHILE @Corte < @Final
    BEGIN
        INSERT dw.EvaluacionRiesgo (FechaCorte, CasoId, AlertaRegla, Alerta24h, Alerta80, Incumplio, HorasRestantes)
        SELECT @Corte, r.CasoId,
               IIF(r.NivelRiesgo = 'Alto', 1, 0),
               IIF(r.FechaLimite <= DATEADD(HOUR, 24, @Corte), 1, 0),
               IIF(r.HorasRestantes <= 0.2 * r.SlaHoras, 1, 0),
               IIF(COALESCE(c.FechaCierre, @Final) > c.FechaLimite, 1, 0),
               r.HorasRestantes
        FROM dw.fn_RiesgoCaso(@Corte) r
        JOIN dw.Hechos_Caso c ON c.CasoId = r.CasoId
        WHERE r.NivelRiesgo <> 'Vencido'
          -- Se omite el caso cuyo desenlace todavía no se conoce
          AND (c.FechaCierre IS NOT NULL OR c.FechaLimite < @Final);
        SET @Corte = DATEADD(DAY, 7, @Corte);
    END;
    COMMIT;
END;
GO
