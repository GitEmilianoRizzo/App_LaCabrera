-- =====================================================
-- Cotización de PEN (soles, Lima Miraflores y Lima Polo) desde el BCRA (T-551)
--
-- Mismo mecanismo y criterio que BRL, CLP y COP (migración 032): proveedor BCRA, TipoTasa 'OFICIAL',
-- cruce contra el USD a través del peso (tipoCotizacion USD / tipoCotizacion PEN). Los fines de semana y
-- feriados argentinos (el BCRA no publica) arrastran la cotización del último día hábil.
--
-- Solo marca al BCRA como proveedor preferido de PEN. No toca otras monedas ni borra cotizaciones.
-- El backfill se hace después con el servicio (RefreshRatesAsync, solo PEN, desde el 01/08/2026).
-- Re-ejecutable y no destructiva.
-- =====================================================

SET NOCOUNT ON;

DECLARE @Bcra INT = (SELECT ProveedorId FROM cfg.TipoCambioProveedor WHERE Codigo = 'BCRA');

IF @Bcra IS NULL
    THROW 50001, 'No existe el proveedor BCRA en cfg.TipoCambioProveedor', 1;

IF NOT EXISTS (SELECT 1 FROM dim.Moneda WHERE CodigoISO = 'PEN')
    INSERT INTO dim.Moneda (CodigoISO, Nombre, Simbolo, Activo, ProveedorPreferidoId)
    VALUES ('PEN', 'Sol peruano', 'S/', 1, @Bcra);
ELSE
    UPDATE dim.Moneda SET ProveedorPreferidoId = @Bcra
    WHERE CodigoISO = 'PEN' AND (ProveedorPreferidoId IS NULL OR ProveedorPreferidoId <> @Bcra);

SELECT m.CodigoISO, m.Nombre, m.Activo, p.Codigo AS ProveedorPreferido
FROM dim.Moneda m LEFT JOIN cfg.TipoCambioProveedor p ON p.ProveedorId = m.ProveedorPreferidoId
WHERE m.CodigoISO = 'PEN';
