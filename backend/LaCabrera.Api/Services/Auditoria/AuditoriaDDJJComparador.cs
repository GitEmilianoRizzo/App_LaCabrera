using System.Text.Json.Serialization;

namespace LaCabrera.Api.Services.Auditoria;

/// <summary>
/// Cruce día por día de lo declarado por el franquiciado (DDJJ) contra lo relevado por su conexión (T-401).
/// Pura: no lee la base ni archivos, así se prueba con datos armados a mano.
/// </summary>
public static class AuditoriaDDJJComparador
{
    public const string Ok = "OK";
    public const string Desvio = "DESVIO";
    public const string SinRelevado = "SIN_DATO_RELEVADO";
    public const string SinDeclarado = "SIN_DATO_DECLARADO";
    public const string SinDatos = "SIN_DATOS";

    public record DiaDeclarado(DateTime Fecha, decimal Neto, int? Tickets, int? Cubiertos);

    /// <summary>Lo relevado de un día, con los componentes que sirven para explicar una diferencia.</summary>
    public record DiaRelevado(DateTime Fecha, decimal Venta, int Tickets, decimal Propina, decimal Impuesto,
        decimal Servicio, decimal Devoluciones);

    public static AuditoriaInforme Comparar(
        int anio, int mes, decimal toleranciaPct,
        IReadOnlyDictionary<DateTime, DiaDeclarado> declarado,
        decimal? declaradoSoloMensual,
        IReadOnlyDictionary<DateTime, DiaRelevado> relevado,
        Func<DateTime, decimal?> unidadesPorUsd,
        bool declaradoTraeTickets)
    {
        var inf = new AuditoriaInforme { Anio = anio, Mes = mes, ToleranciaPct = toleranciaPct };
        var dias = DateTime.DaysInMonth(anio, mes);
        decimal decL = 0, relL = 0, decU = 0, relU = 0;
        var usdCompleto = true;

        if (declaradoSoloMensual is { } mensual && declarado.Count == 0)
        {
            // Formatos sin detalle diario (Lima): se compara solo el total del mes
            inf.SoloMensual = true;
            relL = relevado.Values.Sum(r => r.Venta);
            foreach (var r in relevado.Values)
            {
                var tc = unidadesPorUsd(r.Fecha);
                if (tc is > 0) relU += r.Venta / tc.Value; else usdCompleto = false;
            }
            decL = mensual;
            // El declarado mensual se pasa a USD con la misma cotización promedio que resultó para lo relevado
            decU = relL != 0 && usdCompleto ? mensual * relU / relL : 0;
            if (relL == 0) usdCompleto = false;
            inf.Observaciones.Add("La DDJJ de esta franquicia trae solo el total del mes: se compara el total, no día por día.");
        }
        else
        {
            for (var d = 1; d <= dias; d++)
            {
                var fecha = new DateTime(anio, mes, d);
                declarado.TryGetValue(fecha, out var de);
                relevado.TryGetValue(fecha, out var re);
                var tc = unidadesPorUsd(fecha);
                var fila = new AuditoriaDia
                {
                    Fecha = fecha,
                    DeclaradoLocal = de?.Neto,
                    RelevadoLocal = re?.Venta,
                    TipoCambio = tc,
                    TicketsDeclarados = de?.Tickets,
                    TicketsRelevados = re?.Tickets,
                };
                if (de != null && re != null)
                {
                    fila.DiferenciaLocal = R(re.Venta - de.Neto);
                    fila.DifPct = de.Neto != 0 ? Math.Round((re.Venta - de.Neto) / de.Neto * 100, 2) : null;
                    var dentro = de.Neto == 0 ? re.Venta == 0 : Math.Abs(re.Venta - de.Neto) <= Math.Abs(de.Neto) * toleranciaPct / 100;
                    fila.Estado = dentro ? Ok : Desvio;
                    if (!dentro) fila.Observacion = Explicar(re, de.Neto);
                }
                else if (de != null)
                {
                    fila.Estado = SinRelevado;
                    fila.Observacion = "La conexión no trae ventas de ese día: no se cuenta como desvío de venta.";
                }
                else if (re != null)
                {
                    fila.Estado = SinDeclarado;
                    fila.Observacion = "El franquiciado no declaró ventas ese día y la conexión sí tiene.";
                }
                else
                {
                    fila.Estado = SinDatos;
                }

                if (tc is > 0)
                {
                    if (de != null) fila.DeclaradoUsd = R(de.Neto / tc.Value);
                    if (re != null) fila.RelevadoUsd = R(re.Venta / tc.Value);
                    if (de != null && re != null) fila.DiferenciaUsd = R((re.Venta - de.Neto) / tc.Value);
                }
                else if (de != null || re != null)
                {
                    usdCompleto = false;
                    fila.Observacion = string.Join(" ", new[] { fila.Observacion, "Sin cotización para pasar a USD." }.Where(s => !string.IsNullOrEmpty(s)));
                }

                if (de != null && fila.TicketsDeclarados is > 0) fila.TicketPromedioDeclarado = R(de.Neto / fila.TicketsDeclarados.Value);
                if (re != null && re.Tickets > 0) fila.TicketPromedioRelevado = R(re.Venta / re.Tickets);

                // Los totales comparables son los de los días que tienen las dos puntas
                if (de != null) { decL += de.Neto; if (tc is > 0) decU += de.Neto / tc.Value; }
                if (re != null) { relL += re.Venta; if (tc is > 0) relU += re.Venta / tc.Value; }
                inf.Dias.Add(fila);
            }

            var ambos = inf.Dias.Where(x => x.DeclaradoLocal != null && x.RelevadoLocal != null).ToList();
            inf.Totales.DeclaradoLocalComparable = R(ambos.Sum(x => x.DeclaradoLocal!.Value));
            inf.Totales.RelevadoLocalComparable = R(ambos.Sum(x => x.RelevadoLocal!.Value));
            inf.Totales.DiasOk = inf.Dias.Count(x => x.Estado == Ok);
            inf.Totales.DiasDesvio = inf.Dias.Count(x => x.Estado == Desvio);
            inf.Totales.DiasSinRelevado = inf.Dias.Count(x => x.Estado == SinRelevado);
            inf.Totales.DiasSinDeclarado = inf.Dias.Count(x => x.Estado == SinDeclarado);
            if (declaradoTraeTickets)
            {
                inf.Totales.TicketsDeclarados = inf.Dias.Sum(x => x.TicketsDeclarados ?? 0);
                inf.Totales.TicketsRelevados = inf.Dias.Where(x => x.TicketsDeclarados != null).Sum(x => x.TicketsRelevados ?? 0);
            }

            var sinRel = inf.Dias.Where(x => x.Estado == SinRelevado).ToList();
            if (sinRel.Count > 0)
                inf.Observaciones.Add($"{sinRel.Count} día(s) sin datos de la conexión ({string.Join(", ", sinRel.Select(x => x.Fecha.ToString("dd/MM")))}), "
                    + $"declarados por {N(sinRel.Sum(x => x.DeclaradoLocal ?? 0))}: se informan aparte y no se cuentan como desvío de venta.");
        }

        inf.Totales.DeclaradoLocal = R(decL);
        inf.Totales.RelevadoLocal = R(relL);
        inf.Totales.DiferenciaLocal = R(relL - decL);
        inf.Totales.DifPct = decL != 0 ? Math.Round((relL - decL) / decL * 100, 2) : null;
        if (usdCompleto || decU != 0 || relU != 0)
        {
            inf.Totales.DeclaradoUsd = R(decU);
            inf.Totales.RelevadoUsd = R(relU);
            inf.Totales.DiferenciaUsd = R(relU - decU);
        }
        if (!usdCompleto)
            inf.Observaciones.Add("Hay días sin cotización: los totales en USD no incluyen esos días.");
        return inf;
    }

    /// <summary>Causa probable de un desvío, si la diferencia coincide con un componente del día (±1 %).</summary>
    internal static string? Explicar(DiaRelevado re, decimal declarado)
    {
        var dif = re.Venta - declarado;
        bool Coincide(decimal valor) => valor != 0 && Math.Abs(Math.Abs(dif) - Math.Abs(valor)) <= Math.Max(1m, Math.Abs(valor) * 0.01m);

        if (Coincide(re.Propina)) return $"La diferencia es la propina del día ({N(re.Propina)}).";
        if (Coincide(re.Impuesto)) return $"La diferencia es el impuesto del día ({N(re.Impuesto)}): ¿lo declarado incluye impuestos?";
        if (Coincide(re.Servicio)) return $"La diferencia es el service charge del día ({N(re.Servicio)}).";
        if (Coincide(re.Devoluciones)) return $"La diferencia son las devoluciones del día ({N(re.Devoluciones)}).";
        if (Coincide(re.Propina - re.Impuesto)) return "La diferencia es la propina menos el impuesto del día.";
        return dif > 0 ? "La conexión registra más venta que la declarada." : "La conexión registra menos venta que la declarada.";
    }

    private static decimal R(decimal v) => Math.Round(v, 2);
    private static string N(decimal v) => v.ToString("#,##0.00", System.Globalization.CultureInfo.GetCultureInfo("es-AR"));
}

public class AuditoriaInforme
{
    [JsonPropertyName("anio")] public int Anio { get; set; }
    [JsonPropertyName("mes")] public int Mes { get; set; }
    [JsonPropertyName("tolerancia_pct")] public decimal ToleranciaPct { get; set; }
    [JsonPropertyName("solo_mensual")] public bool SoloMensual { get; set; }
    [JsonPropertyName("totales")] public AuditoriaTotales Totales { get; set; } = new();
    [JsonPropertyName("dias")] public List<AuditoriaDia> Dias { get; set; } = new();
    [JsonPropertyName("observaciones")] public List<string> Observaciones { get; set; } = new();
}

public class AuditoriaTotales
{
    [JsonPropertyName("declarado_local")] public decimal DeclaradoLocal { get; set; }
    [JsonPropertyName("relevado_local")] public decimal RelevadoLocal { get; set; }
    [JsonPropertyName("diferencia_local")] public decimal DiferenciaLocal { get; set; }
    [JsonPropertyName("dif_pct")] public decimal? DifPct { get; set; }
    [JsonPropertyName("declarado_usd")] public decimal? DeclaradoUsd { get; set; }
    [JsonPropertyName("relevado_usd")] public decimal? RelevadoUsd { get; set; }
    [JsonPropertyName("diferencia_usd")] public decimal? DiferenciaUsd { get; set; }
    /// <summary>Totales solo de los días con declarado y relevado (sin los días sin dato de un lado).</summary>
    [JsonPropertyName("declarado_local_comparable")] public decimal? DeclaradoLocalComparable { get; set; }
    [JsonPropertyName("relevado_local_comparable")] public decimal? RelevadoLocalComparable { get; set; }
    [JsonPropertyName("dias_ok")] public int DiasOk { get; set; }
    [JsonPropertyName("dias_desvio")] public int DiasDesvio { get; set; }
    [JsonPropertyName("dias_sin_relevado")] public int DiasSinRelevado { get; set; }
    [JsonPropertyName("dias_sin_declarado")] public int DiasSinDeclarado { get; set; }
    [JsonPropertyName("tickets_declarados")] public int? TicketsDeclarados { get; set; }
    [JsonPropertyName("tickets_relevados")] public int? TicketsRelevados { get; set; }
}

public class AuditoriaDia
{
    [JsonPropertyName("fecha")] public DateTime Fecha { get; set; }
    [JsonPropertyName("declarado_local")] public decimal? DeclaradoLocal { get; set; }
    [JsonPropertyName("relevado_local")] public decimal? RelevadoLocal { get; set; }
    [JsonPropertyName("diferencia_local")] public decimal? DiferenciaLocal { get; set; }
    [JsonPropertyName("dif_pct")] public decimal? DifPct { get; set; }
    [JsonPropertyName("declarado_usd")] public decimal? DeclaradoUsd { get; set; }
    [JsonPropertyName("relevado_usd")] public decimal? RelevadoUsd { get; set; }
    [JsonPropertyName("diferencia_usd")] public decimal? DiferenciaUsd { get; set; }
    [JsonPropertyName("tipo_cambio")] public decimal? TipoCambio { get; set; }
    [JsonPropertyName("estado")] public string Estado { get; set; } = AuditoriaDDJJComparador.SinDatos;
    [JsonPropertyName("observacion")] public string? Observacion { get; set; }
    [JsonPropertyName("tickets_declarados")] public int? TicketsDeclarados { get; set; }
    [JsonPropertyName("tickets_relevados")] public int? TicketsRelevados { get; set; }
    [JsonPropertyName("ticket_promedio_declarado")] public decimal? TicketPromedioDeclarado { get; set; }
    [JsonPropertyName("ticket_promedio_relevado")] public decimal? TicketPromedioRelevado { get; set; }
}
