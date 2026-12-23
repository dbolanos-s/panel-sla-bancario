-- Este archivo se puede ejecutar varias veces: solo crea lo que falta.

------------------------------------------------------------ Preparación (stg)
IF OBJECT_ID('stg.Feriado') IS NULL
CREATE TABLE stg.Feriado (Fecha date NOT NULL, Nombre nvarchar(100) NOT NULL);

IF OBJECT_ID('stg.Proceso') IS NULL
CREATE TABLE stg.Proceso (ProcesoId varchar(10) NOT NULL, Nombre nvarchar(60) NOT NULL, SlaHoras int NOT NULL);

IF OBJECT_ID('stg.Etapa') IS NULL
CREATE TABLE stg.Etapa (EtapaId varchar(10) NOT NULL, Nombre nvarchar(60) NOT NULL, Orden int NOT NULL);

IF OBJECT_ID('stg.Responsable') IS NULL
CREATE TABLE stg.Responsable (ResponsableId varchar(10) NOT NULL, Nombre nvarchar(80) NOT NULL, Equipo nvarchar(40) NOT NULL);

IF OBJECT_ID('stg.Caso') IS NULL
CREATE TABLE stg.Caso (
    CasoId varchar(20) NOT NULL, ProcesoId varchar(10) NOT NULL, ResponsableId varchar(10) NOT NULL,
    FechaIngreso datetime2(0) NOT NULL, FechaLimite datetime2(0) NOT NULL, FechaCierre datetime2(0) NULL);

IF OBJECT_ID('stg.CasoEtapa') IS NULL
CREATE TABLE stg.CasoEtapa (
    CasoId varchar(20) NOT NULL, EtapaId varchar(10) NOT NULL,
    Inicio datetime2(0) NOT NULL, Fin datetime2(0) NULL);
GO

------------------------------------------------------------ Dimensiones (dw)
IF OBJECT_ID('dw.Parametro') IS NULL
CREATE TABLE dw.Parametro (
    Id tinyint NOT NULL CONSTRAINT PK_Parametro PRIMARY KEY CONSTRAINT CK_Parametro_UnaFila CHECK (Id = 1),
    FechaCorte datetime2(0) NOT NULL,       -- el «ahora» del panel
    UltimaCarga datetime2(0) NOT NULL);

IF OBJECT_ID('dw.Dim_Fecha') IS NULL
CREATE TABLE dw.Dim_Fecha (
    FechaKey int NOT NULL CONSTRAINT PK_Dim_Fecha PRIMARY KEY,   -- 20261222
    Fecha date NOT NULL CONSTRAINT UQ_Dim_Fecha UNIQUE,
    Anio smallint NOT NULL,
    Mes tinyint NOT NULL,
    NombreMes nvarchar(12) NOT NULL,
    AnioMes char(7) NOT NULL,                                    -- 2026-12
    DiaSemana tinyint NOT NULL,                                  -- 1 = lunes
    NombreFeriado nvarchar(100) NULL,
    EsHabil bit NOT NULL,
    MinutosHabilesPrevios int NOT NULL);                         -- acumulado antes de este día

IF OBJECT_ID('dw.Dim_Proceso') IS NULL
CREATE TABLE dw.Dim_Proceso (
    ProcesoKey int IDENTITY NOT NULL CONSTRAINT PK_Dim_Proceso PRIMARY KEY,
    ProcesoId varchar(10) NOT NULL CONSTRAINT UQ_Dim_Proceso UNIQUE,
    Nombre nvarchar(60) NOT NULL,
    SlaHoras int NOT NULL CONSTRAINT CK_Proceso_Sla CHECK (SlaHoras > 0));

IF OBJECT_ID('dw.Dim_Etapa') IS NULL
CREATE TABLE dw.Dim_Etapa (
    EtapaKey int IDENTITY NOT NULL CONSTRAINT PK_Dim_Etapa PRIMARY KEY,
    EtapaId varchar(10) NOT NULL CONSTRAINT UQ_Dim_Etapa UNIQUE,
    Nombre nvarchar(60) NOT NULL,
    Orden int NOT NULL);

IF OBJECT_ID('dw.Dim_Responsable') IS NULL
CREATE TABLE dw.Dim_Responsable (
    ResponsableKey int IDENTITY NOT NULL CONSTRAINT PK_Dim_Responsable PRIMARY KEY,
    ResponsableId varchar(10) NOT NULL CONSTRAINT UQ_Dim_Responsable UNIQUE,
    Nombre nvarchar(80) NOT NULL,
    Equipo nvarchar(40) NOT NULL);
GO

------------------------------------------------------------ Hechos (dw)
-- Grano: una fila por caso.
IF OBJECT_ID('dw.Hechos_Caso') IS NULL
CREATE TABLE dw.Hechos_Caso (
    CasoId varchar(20) NOT NULL CONSTRAINT PK_Hechos_Caso PRIMARY KEY,
    ProcesoKey int NOT NULL CONSTRAINT FK_Caso_Proceso REFERENCES dw.Dim_Proceso,
    ResponsableKey int NOT NULL CONSTRAINT FK_Caso_Responsable REFERENCES dw.Dim_Responsable,
    FechaIngresoKey int NOT NULL CONSTRAINT FK_Caso_Ingreso REFERENCES dw.Dim_Fecha,
    FechaLimiteKey int NOT NULL CONSTRAINT FK_Caso_Limite REFERENCES dw.Dim_Fecha,
    FechaCierreKey int NULL CONSTRAINT FK_Caso_Cierre REFERENCES dw.Dim_Fecha,
    FechaIngreso datetime2(0) NOT NULL,
    FechaLimite datetime2(0) NOT NULL,
    FechaCierre datetime2(0) NULL,
    MinutosHabiles int NULL,                 -- duración total; NULL si sigue abierto
    Estado AS CASE WHEN FechaCierre IS NULL THEN 'Abierto' ELSE 'Cerrado' END PERSISTED NOT NULL,
    CumpleSla AS CASE WHEN FechaCierre IS NULL THEN NULL WHEN FechaCierre <= FechaLimite THEN 1 ELSE 0 END PERSISTED,
    CONSTRAINT CK_Caso_Fechas CHECK (FechaLimite > FechaIngreso AND FechaCierre >= FechaIngreso));

-- Grano: una fila por caso y etapa iniciada. Repite proceso y responsable para
-- filtrar por dimensión sin unir las dos tablas de hechos.
IF OBJECT_ID('dw.Hechos_Etapa') IS NULL
CREATE TABLE dw.Hechos_Etapa (
    CasoId varchar(20) NOT NULL CONSTRAINT FK_Etapa_Caso REFERENCES dw.Hechos_Caso,
    EtapaKey int NOT NULL CONSTRAINT FK_Etapa_Etapa REFERENCES dw.Dim_Etapa,
    ProcesoKey int NOT NULL CONSTRAINT FK_Etapa_Proceso REFERENCES dw.Dim_Proceso,
    ResponsableKey int NOT NULL CONSTRAINT FK_Etapa_Responsable REFERENCES dw.Dim_Responsable,
    FechaFinKey int NULL CONSTRAINT FK_Etapa_Fin REFERENCES dw.Dim_Fecha,
    Inicio datetime2(0) NOT NULL,
    Fin datetime2(0) NULL,
    MinutosHabiles int NULL,
    CONSTRAINT PK_Hechos_Etapa PRIMARY KEY (CasoId, EtapaKey),
    CONSTRAINT CK_Etapa_Fechas CHECK (Fin >= Inicio));

IF NOT EXISTS (SELECT 1 FROM sys.indexes WHERE name = 'IX_Etapa_Historico')
CREATE INDEX IX_Etapa_Historico ON dw.Hechos_Etapa (ProcesoKey, EtapaKey, Fin) INCLUDE (MinutosHabiles);

-- Resultado de aplicar la regla de riesgo en cortes pasados.
IF OBJECT_ID('dw.EvaluacionRiesgo') IS NULL
CREATE TABLE dw.EvaluacionRiesgo (
    FechaCorte datetime2(0) NOT NULL,
    CasoId varchar(20) NOT NULL,
    AlertaRegla bit NOT NULL,                -- nivel Alto
    Alerta24h bit NOT NULL,                  -- vence en 24 horas corridas
    Alerta80 bit NOT NULL,                   -- ya consumió 80 % del SLA
    Incumplio bit NOT NULL,                  -- lo que ocurrió después
    HorasRestantes decimal(9,2) NOT NULL,
    CONSTRAINT PK_EvaluacionRiesgo PRIMARY KEY (FechaCorte, CasoId));
GO

------------------------------------------------------------ Horas hábiles
-- Convierte un instante en minutos hábiles acumulados. La duración entre dos
-- fechas es una resta. Horario 08:30-16:30: 480 minutos por día.
CREATE OR ALTER FUNCTION dw.fn_MinutoHabil (@Instante datetime2(0))
RETURNS TABLE AS RETURN
    SELECT f.MinutosHabilesPrevios
         + CASE WHEN f.EsHabil = 1
                THEN LEAST(GREATEST(DATEDIFF(MINUTE, CAST('08:30' AS time(0)), CAST(@Instante AS time(0))), 0), 480)
                ELSE 0 END AS Posicion
    FROM dw.Dim_Fecha AS f
    WHERE f.Fecha = CAST(@Instante AS date);
GO
