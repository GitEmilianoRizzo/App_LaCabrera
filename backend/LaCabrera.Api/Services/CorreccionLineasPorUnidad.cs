using LaCabrera.Api.Models.DTOs;

namespace LaCabrera.Api.Services;

/// <summary>
/// PARCHE TEMPORAL (T-551, Lima / InfoRest): en las líneas con cantidad mayor a 1, el POS manda el neto y el descuento
/// de UNA unidad, mientras que el bruto y el impuesto vienen por el total de la línea. Ej.: Agua ×2, bruto 34,00,
/// impuesto 6,47, neto 13,77 (debería ser 27,53). La venta del día no cambia (sale de la cabecera), pero sí el detalle
/// por producto (Mapa de Consumo). Lo correcto es que lo corrija el proveedor en el origen; mientras tanto:
///   neto de la línea = bruto − impuesto, y descuento de la línea = descuento × cantidad.
///
/// Solo se aplica si el ticket trae los importes con impuesto (bruto = neto + impuesto en la cabecera) y la línea
/// tiene exactamente ese patrón (neto × cantidad ≈ bruto − impuesto). Las líneas que ya cierran no se tocan.
/// El JSON crudo se guarda tal cual llegó, así que la corrección se puede auditar y deshacer reprocesando.
/// </summary>
public static class CorreccionLineasPorUnidad
{
    public const string CodigoAviso = "LINE_NET_PER_UNIT_FIXED";
    private const decimal Tolerancia = 0.05m;

    /// <returns>Cantidad de líneas corregidas.</returns>
    public static int Aplicar(DailySalesBatchRequest request)
    {
        var corregidas = 0;
        foreach (var t in request.Tickets ?? new List<TicketDto>())
        {
            var a = t.Amounts;
            if (a?.TaxAmount is not { } impTicket || Math.Abs(a.GrossAmount - (a.NetAmount + impTicket)) > Tolerancia)
                continue; // el ticket no trae los importes con impuesto: no es este patrón

            foreach (var i in t.Items ?? new List<TicketItemDto>())
            {
                if (i.Quantity <= 1 || i.TaxAmount is not { } imp) continue;
                var netoLinea = i.GrossAmount - imp;
                if (Math.Abs(i.NetAmount + imp - i.GrossAmount) <= Tolerancia) continue;           // ya cierra
                if (Math.Abs(netoLinea - i.NetAmount * i.Quantity) > 0.02m * i.Quantity) continue; // no es neto por unidad

                i.NetAmount = Math.Round(netoLinea, 2);
                i.DiscountAmount = Math.Round(i.DiscountAmount * i.Quantity, 2);
                corregidas++;
            }
        }
        return corregidas;
    }
}
