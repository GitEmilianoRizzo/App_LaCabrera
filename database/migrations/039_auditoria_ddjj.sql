-- =====================================================
-- Auditoría de DDJJ (T-401): cada cruce de la declaración jurada de ventas de una franquicia contra lo
-- relevado por su conexión queda guardado para volver a verlo sin subir los archivos de nuevo.
--
-- - audit.AuditoriaDDJJ: franquicia, período, tolerancia, totales y el informe completo (JSON).
-- - audit.AuditoriaDDJJArchivo: los archivos leídos (nombre, tamaño, huella SHA-256, perfil, estado y total).
--   No se guarda el contenido de los archivos.
--
-- Solo lee los datos de ventas: no toca fact.*. Re-ejecutable y no destructiva.
-- =====================================================

SET NOCOUNT ON;

IF SCHEMA_ID('audit') IS NULL EXEC('CREATE SCHEMA audit');
GO

IF OBJECT_ID('audit.AuditoriaDDJJ') IS NULL
BEGIN
    CREATE TABLE audit.AuditoriaDDJJ (
        AuditoriaDDJJId      INT IDENTITY(1,1) NOT NULL CONSTRAINT PK_AuditoriaDDJJ PRIMARY KEY,
        FranquiciaId         INT NOT NULL CONSTRAINT FK_AuditoriaDDJJ_Franquicia REFERENCES dim.Franquicia (FranquiciaId),
        Anio                 SMALLINT NOT NULL,
        Mes                  TINYINT NOT NULL,
        ToleranciaPct        DECIMAL(6,2) NOT NULL,
        MonedaCodigo         VARCHAR(3) NULL,
        TotalDeclaradoLocal  DECIMAL(18,2) NULL,
        TotalRelevadoLocal   DECIMAL(18,2) NULL,
        TotalDeclaradoUsd    DECIMAL(18,2) NULL,
        TotalRelevadoUsd     DECIMAL(18,2) NULL,
        DiasDesvio           INT NOT NULL CONSTRAINT DF_AuditoriaDDJJ_DiasDesvio DEFAULT 0,
        ResultadoJson        NVARCHAR(MAX) NOT NULL,
        Usuario              NVARCHAR(200) NULL,
        FechaCreacion        DATETIME2 NOT NULL CONSTRAINT DF_AuditoriaDDJJ_Fecha DEFAULT SYSUTCDATETIME()
    );
    CREATE INDEX IX_AuditoriaDDJJ_Franquicia ON audit.AuditoriaDDJJ (FranquiciaId, Anio, Mes, FechaCreacion DESC);
END
GO

IF OBJECT_ID('audit.AuditoriaDDJJArchivo') IS NULL
BEGIN
    CREATE TABLE audit.AuditoriaDDJJArchivo (
        AuditoriaDDJJArchivoId INT IDENTITY(1,1) NOT NULL CONSTRAINT PK_AuditoriaDDJJArchivo PRIMARY KEY,
        AuditoriaDDJJId        INT NOT NULL CONSTRAINT FK_AuditoriaDDJJArchivo_Auditoria REFERENCES audit.AuditoriaDDJJ (AuditoriaDDJJId),
        NombreArchivo          NVARCHAR(400) NOT NULL,
        TamanioBytes           INT NOT NULL,
        HashSha256             CHAR(64) NOT NULL,
        Perfil                 VARCHAR(60) NULL,
        Estado                 VARCHAR(30) NOT NULL,
        TotalLeido             DECIMAL(18,2) NULL
    );
    CREATE INDEX IX_AuditoriaDDJJArchivo_Auditoria ON audit.AuditoriaDDJJArchivo (AuditoriaDDJJId);
END
GO

SELECT s.name + '.' + t.name AS Tabla FROM sys.tables t JOIN sys.schemas s ON s.schema_id = t.schema_id
WHERE s.name = 'audit' AND t.name LIKE 'AuditoriaDDJJ%';
