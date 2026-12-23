-- Pasa de stg a dw. Cada ejecución deja el modelo igual a la última copia:
-- actualiza lo que cambió, inserta lo nuevo y elimina lo que ya no viene.
CREATE OR ALTER PROCEDURE dw.CargarModelo
    @FechaCorte datetime2(0)
AS
BEGIN
    SET NOCOUNT ON;
    SET XACT_ABORT ON;   -- ante cualquier error se deshace todo

    IF NOT EXISTS (SELECT 1 FROM stg.Caso)
        THROW 50001, 'stg.Caso está vacía: no se reemplaza el modelo con nada.', 1;
    IF EXISTS (SELECT CasoId FROM stg.Caso GROUP BY CasoId HAVING COUNT(*) > 1)
        THROW 50002, 'Hay casos repetidos en stg.Caso.', 1;
    IF EXISTS (SELECT 1 FROM stg.Caso c
               LEFT JOIN stg.Proceso p ON p.ProcesoId = c.ProcesoId
               LEFT JOIN stg.Responsable r ON r.ResponsableId = c.ResponsableId
               WHERE p.ProcesoId IS NULL OR r.ResponsableId IS NULL)
        THROW 50003, 'Hay casos con proceso o responsable desconocido.', 1;
    IF EXISTS (SELECT 1 FROM stg.CasoEtapa ce
               LEFT JOIN stg.Caso c ON c.CasoId = ce.CasoId
               LEFT JOIN stg.Etapa e ON e.EtapaId = ce.EtapaId
               WHERE c.CasoId IS NULL OR e.EtapaId IS NULL)
        THROW 50004, 'Hay etapas con caso o etapa desconocidos.', 1;

    BEGIN TRANSACTION;

    -- 1. Calendario 2026-2027
    WITH Dias AS (
        SELECT DATEADD(DAY, value, CAST('2026-01-01' AS date)) AS Fecha
        FROM GENERATE_SERIES(0, DATEDIFF(DAY, '2026-01-01', '2027-12-31'))
    ), Marcados AS (
        SELECT d.Fecha, f.Nombre AS NombreFeriado,
               (DATEDIFF(DAY, '1900-01-01', d.Fecha) % 7) + 1 AS DiaSemana   -- 01-01-1900 fue lunes
        FROM Dias d LEFT JOIN stg.Feriado f ON f.Fecha = d.Fecha
    ), Habiles AS (
        SELECT *, CASE WHEN DiaSemana <= 5 AND NombreFeriado IS NULL THEN 1 ELSE 0 END AS EsHabil
        FROM Marcados
    )
    SELECT YEAR(Fecha) * 10000 + MONTH(Fecha) * 100 + DAY(Fecha) AS FechaKey, Fecha,
           YEAR(Fecha) AS Anio, MONTH(Fecha) AS Mes,
           CHOOSE(MONTH(Fecha), N'enero', N'febrero', N'marzo', N'abril', N'mayo', N'junio', N'julio',
                  N'agosto', N'septiembre', N'octubre', N'noviembre', N'diciembre') AS NombreMes,
           CONVERT(char(7), Fecha, 126) AS AnioMes, DiaSemana, NombreFeriado, EsHabil,
           480 * COALESCE(SUM(EsHabil) OVER (ORDER BY Fecha ROWS BETWEEN UNBOUNDED PRECEDING AND 1 PRECEDING), 0)
               AS MinutosHabilesPrevios
    INTO #Fecha FROM Habiles;

    UPDATE d SET NombreFeriado = o.NombreFeriado, EsHabil = o.EsHabil, MinutosHabilesPrevios = o.MinutosHabilesPrevios
    FROM dw.Dim_Fecha d JOIN #Fecha o ON o.FechaKey = d.FechaKey;
    INSERT dw.Dim_Fecha (FechaKey, Fecha, Anio, Mes, NombreMes, AnioMes, DiaSemana, NombreFeriado, EsHabil, MinutosHabilesPrevios)
    SELECT FechaKey, Fecha, Anio, Mes, NombreMes, AnioMes, DiaSemana, NombreFeriado, EsHabil, MinutosHabilesPrevios
    FROM #Fecha o WHERE NOT EXISTS (SELECT 1 FROM dw.Dim_Fecha d WHERE d.FechaKey = o.FechaKey);

    -- 2. Dimensiones (tipo 1: se guarda solo el valor actual)
    UPDATE d SET Nombre = o.Nombre, SlaHoras = o.SlaHoras
    FROM dw.Dim_Proceso d JOIN stg.Proceso o ON o.ProcesoId = d.ProcesoId;
    INSERT dw.Dim_Proceso (ProcesoId, Nombre, SlaHoras)
    SELECT ProcesoId, Nombre, SlaHoras FROM stg.Proceso o
    WHERE NOT EXISTS (SELECT 1 FROM dw.Dim_Proceso d WHERE d.ProcesoId = o.ProcesoId);

    UPDATE d SET Nombre = o.Nombre, Orden = o.Orden
    FROM dw.Dim_Etapa d JOIN stg.Etapa o ON o.EtapaId = d.EtapaId;
    INSERT dw.Dim_Etapa (EtapaId, Nombre, Orden)
    SELECT EtapaId, Nombre, Orden FROM stg.Etapa o
    WHERE NOT EXISTS (SELECT 1 FROM dw.Dim_Etapa d WHERE d.EtapaId = o.EtapaId);

    UPDATE d SET Nombre = o.Nombre, Equipo = o.Equipo
    FROM dw.Dim_Responsable d JOIN stg.Responsable o ON o.ResponsableId = d.ResponsableId;
    INSERT dw.Dim_Responsable (ResponsableId, Nombre, Equipo)
    SELECT ResponsableId, Nombre, Equipo FROM stg.Responsable o
    WHERE NOT EXISTS (SELECT 1 FROM dw.Dim_Responsable d WHERE d.ResponsableId = o.ResponsableId);

    -- 3. Casos: se resuelven las claves y la duración en horas hábiles
    SELECT c.CasoId, p.ProcesoKey, r.ResponsableKey,
           YEAR(c.FechaIngreso) * 10000 + MONTH(c.FechaIngreso) * 100 + DAY(c.FechaIngreso) AS FechaIngresoKey,
           YEAR(c.FechaLimite) * 10000 + MONTH(c.FechaLimite) * 100 + DAY(c.FechaLimite) AS FechaLimiteKey,
           YEAR(c.FechaCierre) * 10000 + MONTH(c.FechaCierre) * 100 + DAY(c.FechaCierre) AS FechaCierreKey,
           c.FechaIngreso, c.FechaLimite, c.FechaCierre,
           fin.Posicion - ini.Posicion AS MinutosHabiles
    INTO #Caso
    FROM stg.Caso c
    JOIN dw.Dim_Proceso p ON p.ProcesoId = c.ProcesoId
    JOIN dw.Dim_Responsable r ON r.ResponsableId = c.ResponsableId
    CROSS APPLY dw.fn_MinutoHabil(c.FechaIngreso) ini
    OUTER APPLY dw.fn_MinutoHabil(c.FechaCierre) fin;

    SELECT ce.CasoId, e.EtapaKey, c.ProcesoKey, c.ResponsableKey,
           YEAR(ce.Fin) * 10000 + MONTH(ce.Fin) * 100 + DAY(ce.Fin) AS FechaFinKey,
           ce.Inicio, ce.Fin, fin.Posicion - ini.Posicion AS MinutosHabiles
    INTO #Etapa
    FROM stg.CasoEtapa ce
    JOIN #Caso c ON c.CasoId = ce.CasoId
    JOIN dw.Dim_Etapa e ON e.EtapaId = ce.EtapaId
    CROSS APPLY dw.fn_MinutoHabil(ce.Inicio) ini
    OUTER APPLY dw.fn_MinutoHabil(ce.Fin) fin;

    -- Primero se borra lo que ya no viene (hijos antes que padres)
    DELETE d FROM dw.Hechos_Etapa d
    WHERE NOT EXISTS (SELECT 1 FROM #Etapa o WHERE o.CasoId = d.CasoId AND o.EtapaKey = d.EtapaKey);
    DELETE d FROM dw.Hechos_Caso d WHERE NOT EXISTS (SELECT 1 FROM #Caso o WHERE o.CasoId = d.CasoId);

    UPDATE d SET ProcesoKey = o.ProcesoKey, ResponsableKey = o.ResponsableKey,
                 FechaIngresoKey = o.FechaIngresoKey, FechaLimiteKey = o.FechaLimiteKey, FechaCierreKey = o.FechaCierreKey,
                 FechaIngreso = o.FechaIngreso, FechaLimite = o.FechaLimite, FechaCierre = o.FechaCierre,
                 MinutosHabiles = o.MinutosHabiles
    FROM dw.Hechos_Caso d JOIN #Caso o ON o.CasoId = d.CasoId;
    INSERT dw.Hechos_Caso (CasoId, ProcesoKey, ResponsableKey, FechaIngresoKey, FechaLimiteKey, FechaCierreKey,
                           FechaIngreso, FechaLimite, FechaCierre, MinutosHabiles)
    SELECT CasoId, ProcesoKey, ResponsableKey, FechaIngresoKey, FechaLimiteKey, FechaCierreKey,
           FechaIngreso, FechaLimite, FechaCierre, MinutosHabiles
    FROM #Caso o WHERE NOT EXISTS (SELECT 1 FROM dw.Hechos_Caso d WHERE d.CasoId = o.CasoId);

    UPDATE d SET ProcesoKey = o.ProcesoKey, ResponsableKey = o.ResponsableKey, FechaFinKey = o.FechaFinKey,
                 Inicio = o.Inicio, Fin = o.Fin, MinutosHabiles = o.MinutosHabiles
    FROM dw.Hechos_Etapa d JOIN #Etapa o ON o.CasoId = d.CasoId AND o.EtapaKey = d.EtapaKey;
    INSERT dw.Hechos_Etapa (CasoId, EtapaKey, ProcesoKey, ResponsableKey, FechaFinKey, Inicio, Fin, MinutosHabiles)
    SELECT CasoId, EtapaKey, ProcesoKey, ResponsableKey, FechaFinKey, Inicio, Fin, MinutosHabiles
    FROM #Etapa o
    WHERE NOT EXISTS (SELECT 1 FROM dw.Hechos_Etapa d WHERE d.CasoId = o.CasoId AND d.EtapaKey = o.EtapaKey);

    -- Dimensiones que ya no vienen y nadie usa
    DELETE d FROM dw.Dim_Proceso d WHERE NOT EXISTS (SELECT 1 FROM stg.Proceso o WHERE o.ProcesoId = d.ProcesoId);
    DELETE d FROM dw.Dim_Etapa d WHERE NOT EXISTS (SELECT 1 FROM stg.Etapa o WHERE o.EtapaId = d.EtapaId);
    DELETE d FROM dw.Dim_Responsable d WHERE NOT EXISTS (SELECT 1 FROM stg.Responsable o WHERE o.ResponsableId = d.ResponsableId);

    UPDATE dw.Parametro SET FechaCorte = @FechaCorte, UltimaCarga = SYSDATETIME() WHERE Id = 1;
    IF @@ROWCOUNT = 0 INSERT dw.Parametro (Id, FechaCorte, UltimaCarga) VALUES (1, @FechaCorte, SYSDATETIME());

    COMMIT;
END;
GO
