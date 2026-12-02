CREATE PROCEDURE [dw].[usp_CargaFactVentas]
    @FechaDesde DATE = NULL
AS
BEGIN
    SET NOCOUNT ON;

    IF @FechaDesde IS NULL
        SELECT @FechaDesde = ISNULL(MAX(FechaFactura), '2020-01-01') FROM dw.FactVentas;

    -- Limpia la ventana que se va a recargar
    DELETE FROM dw.FactVentas WHERE FechaFactura >= @FechaDesde;

    INSERT INTO dw.FactVentas (FechaFactura, ClienteKey, ProductoKey, Unidades, ImporteNeto, EsDevolucion)
    SELECT
        c.FechaFactura,
        ISNULL(dc.ClienteKey, -1),
        ISNULL(dp.ProductoKey, -1),
        l.Cantidad,
        l.Cantidad * l.PrecioUnitario * (1 - ISNULL(l.Descuento, 0)),
        CASE WHEN c.TipoDoc = 'AB' THEN 1 ELSE 0 END
    FROM stg.FacturaCabecera c
    JOIN stg.FacturaLinea l ON l.FacturaId = c.FacturaId
    LEFT JOIN dw.DimCliente dc ON dc.CodCliente = c.CodCliente AND dc.EsActual = 1
    LEFT JOIN dw.DimProducto dp ON dp.CodProducto = l.CodProducto
    WHERE c.FechaFactura >= @FechaDesde
      AND c.Estado <> 'ANULADA'
      AND c.Empresa IN ('01', '03');
END
