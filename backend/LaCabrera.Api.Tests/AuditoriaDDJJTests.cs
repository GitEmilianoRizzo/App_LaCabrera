using ClosedXML.Excel;
using LaCabrera.Api.Services.Auditoria;
using C = LaCabrera.Api.Services.Auditoria.AuditoriaDDJJComparador;

namespace LaCabrera.Api.Tests;

public class AuditoriaDDJJTests
{
    private static DateTime D(int dia) => new(2026, 10, dia);
    private static C.DiaRelevado Rel(int dia, decimal venta, int tickets = 10, decimal propina = 0, decimal imp = 0, decimal dev = 0)
        => new(D(dia), venta, tickets, propina, imp, 0, dev);

    [Fact]
    public void Coincide_al_centavo_queda_OK_y_dentro_de_la_tolerancia()
    {
        var dec = new Dictionary<DateTime, C.DiaDeclarado> { [D(1)] = new(D(1), 1000m, 9, null), [D(2)] = new(D(2), 500m, null, null) };
        var rel = new Dictionary<DateTime, C.DiaRelevado> { [D(1)] = Rel(1, 1000m), [D(2)] = Rel(2, 504m) };
        var inf = C.Comparar(2026, 10, 1m, dec, null, rel, _ => 2m, true);

        Assert.Equal(31, inf.Dias.Count);
        Assert.Equal(C.Ok, inf.Dias[0].Estado);
        Assert.Equal(C.Ok, inf.Dias[1].Estado);           // 0,8 % < 1 %
        Assert.Equal(C.SinDatos, inf.Dias[2].Estado);
        Assert.Equal(4m, inf.Totales.DiferenciaLocal);
        Assert.Equal(752m, inf.Totales.RelevadoUsd);
        Assert.Equal(2m, inf.Totales.DiferenciaUsd);      // misma cotización de los dos lados
        Assert.Equal(9, inf.Totales.TicketsDeclarados);
        Assert.Equal(10, inf.Totales.TicketsRelevados);   // solo de los días con tickets declarados
    }

    [Fact]
    public void Dia_sin_relevado_no_es_desvio_y_se_explica_la_propina()
    {
        var dec = new Dictionary<DateTime, C.DiaDeclarado>
        {
            [D(1)] = new(D(1), 28051.31m, null, null),
            [D(20)] = new(D(20), 34904m, null, null),
        };
        // La conexión tiene la propina adentro: 20/10 da 4.537,44 de más
        var rel = new Dictionary<DateTime, C.DiaRelevado> { [D(20)] = Rel(20, 39441.44m, propina: 4537.44m, imp: 1170.26m) };
        var inf = C.Comparar(2026, 10, 1m, dec, null, rel, _ => 5m, false);

        Assert.Equal(C.SinRelevado, inf.Dias[0].Estado);
        Assert.Equal(C.Desvio, inf.Dias[19].Estado);
        Assert.Contains("propina", inf.Dias[19].Observacion);
        Assert.Equal(1, inf.Totales.DiasSinRelevado);
        Assert.Equal(1, inf.Totales.DiasDesvio);
        Assert.Contains(inf.Observaciones, o => o.Contains("sin datos de la conexión"));
        Assert.Equal(34904m, inf.Totales.DeclaradoLocalComparable);
    }

    [Fact]
    public void Formato_solo_mensual_compara_el_total()
    {
        var rel = new Dictionary<DateTime, C.DiaRelevado> { [D(1)] = Rel(1, 300m), [D(2)] = Rel(2, 700m) };
        var inf = C.Comparar(2026, 10, 1m, new Dictionary<DateTime, C.DiaDeclarado>(), 950m, rel, _ => 4m, false);
        Assert.True(inf.SoloMensual);
        Assert.Empty(inf.Dias);
        Assert.Equal(50m, inf.Totales.DiferenciaLocal);
        Assert.Equal(237.5m, inf.Totales.DeclaradoUsd);
    }

    [Fact]
    public void Sin_cotizacion_lo_avisa()
    {
        var dec = new Dictionary<DateTime, C.DiaDeclarado> { [D(1)] = new(D(1), 100m, null, null) };
        var rel = new Dictionary<DateTime, C.DiaRelevado> { [D(1)] = Rel(1, 100m) };
        var inf = C.Comparar(2026, 10, 1m, dec, null, rel, _ => null, false);
        Assert.Null(inf.Dias[0].DeclaradoUsd);
        Assert.Contains("Sin cotización", inf.Dias[0].Observacion);
        Assert.Contains(inf.Observaciones, o => o.Contains("sin cotización"));
    }

    [Fact]
    public void Porto_Alegre_compara_total_menos_propina()
    {
        Assert.Equal("TOTAL_MENOS_PROPINA", AuditoriaDDJJService.BaseRelevado("GCOM").Codigo);
        Assert.Equal("VENTA_NETA", AuditoriaDDJJService.BaseRelevado("AGORA").Codigo);
    }

    [Fact]
    public void Excel_tiene_las_tres_hojas()
    {
        var dec = new Dictionary<DateTime, C.DiaDeclarado> { [D(1)] = new(D(1), 100m, null, null) };
        var rel = new Dictionary<DateTime, C.DiaRelevado> { [D(1)] = Rel(1, 110m) };
        var r = new AuditoriaResultado
        {
            Franquicia = new AuditoriaFranquicia(3, "MARBELLA_01", "Marbella", "EUR"),
            BaseRelevado = "Venta neta",
            Informe = C.Comparar(2026, 10, 1m, dec, null, rel, _ => 0.9m, false),
            Archivos = new() { new ArchivoLeido { Archivo = "x.xlsx", Estado = "OK", Total = 100m } },
        };
        using var wb = new XLWorkbook(new MemoryStream(AuditoriaDDJJExcel.Armar(r)));
        Assert.Equal(new[] { "Resumen", "Detalle diario", "Archivos leídos" }, wb.Worksheets.Select(w => w.Name));
        Assert.Equal("Desvío", wb.Worksheet("Detalle diario").Cell(2, 10).GetString());
    }
}
