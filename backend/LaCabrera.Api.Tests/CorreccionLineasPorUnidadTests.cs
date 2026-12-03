using LaCabrera.Api.Models.DTOs;
using LaCabrera.Api.Services;

namespace LaCabrera.Api.Tests;

public class CorreccionLineasPorUnidadTests
{
    private static DailySalesBatchRequest Batch(TicketAmounts cabecera, params TicketItemDto[] items) => new()
    {
        Tickets = new List<TicketDto> { new() { TicketId = "T1", Amounts = cabecera, Items = items.ToList() } },
    };

    private static TicketItemDto Linea(decimal cant, decimal bruto, decimal desc, decimal neto, decimal imp) => new()
    {
        LineId = "L", ProductCode = "P", ProductName = "Agua", ProductCategory = "BEVERAGE",
        Quantity = cant, UnitPrice = bruto / cant, GrossAmount = bruto, DiscountAmount = desc, NetAmount = neto, TaxAmount = imp,
    };

    // Cabecera con importes con impuesto (bruto = neto + impuesto), como manda InfoRest
    private static TicketAmounts ConImpuesto() => new() { GrossAmount = 726m, NetAmount = 587.85m, TaxAmount = 138.15m };

    [Fact]
    public void Corrige_el_neto_y_el_descuento_por_unidad()
    {
        // Ticket 18328, Agua ×2: bruto 34,00, impuesto 6,47, neto 13,77 (de una unidad) → 27,53
        var agua = Linea(2, 34.00m, 1.50m, 13.77m, 6.47m);
        var r = Batch(ConImpuesto(), agua);

        Assert.Equal(1, CorreccionLineasPorUnidad.Aplicar(r));
        Assert.Equal(27.53m, agua.NetAmount);
        Assert.Equal(3.00m, agua.DiscountAmount);
    }

    [Fact]
    public void No_toca_las_lineas_que_ya_cierran()
    {
        var bien = Linea(2, 34.00m, 0m, 27.53m, 6.47m);
        var una = Linea(1, 17.00m, 0m, 13.77m, 3.23m);
        Assert.Equal(0, CorreccionLineasPorUnidad.Aplicar(Batch(ConImpuesto(), bien, una)));
        Assert.Equal(27.53m, bien.NetAmount);
    }

    [Fact]
    public void No_aplica_si_la_cabecera_no_trae_los_importes_con_impuesto()
    {
        // Toast: el bruto no incluye impuesto (bruto = neto + descuento)
        var linea = Linea(2, 40.00m, 0m, 20.00m, 3.20m);
        var cabecera = new TicketAmounts { GrossAmount = 40m, NetAmount = 40m, TaxAmount = 3.20m };
        Assert.Equal(0, CorreccionLineasPorUnidad.Aplicar(Batch(cabecera, linea)));
        Assert.Equal(20.00m, linea.NetAmount);
    }

    [Fact]
    public void No_aplica_si_la_diferencia_no_es_el_patron_por_unidad()
    {
        var rara = Linea(3, 30.00m, 0m, 5.00m, 4.00m); // neto × 3 = 15 ≠ 26: otra causa, no se inventa
        Assert.Equal(0, CorreccionLineasPorUnidad.Aplicar(Batch(ConImpuesto(), rara)));
        Assert.Equal(5.00m, rara.NetAmount);
    }
}
