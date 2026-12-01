using ClosedXML.Excel;

namespace LaCabrera.Api.Services.Auditoria;

/// <summary>Excel del informe de desvíos: Resumen (totales), Detalle diario y Archivos leídos.</summary>
public static class AuditoriaDDJJExcel
{
    private const string Num = "#,##0.00;[Red]-#,##0.00";
    private const string Pct = "0.00\" %\";[Red]-0.00\" %\"";

    public static byte[] Armar(AuditoriaResultado r)
    {
        using var wb = new XLWorkbook();
        var inf = r.Informe;
        var t = inf.Totales;
        var mon = r.Franquicia.Moneda ?? "";

        var ws = wb.AddWorksheet("Resumen");
        ws.Cell(1, 1).Value = $"Auditoría DDJJ – {r.Franquicia.Nombre} – {inf.Mes:00}/{inf.Anio}";
        ws.Cell(1, 1).Style.Font.SetBold().Font.SetFontSize(14);
        var fila = 3;
        void Par(string k, XLCellValue v, string? fmt = null)
        {
            ws.Cell(fila, 1).Value = k;
            ws.Cell(fila, 1).Style.Font.SetBold();
            ws.Cell(fila, 2).Value = v;
            if (fmt != null) ws.Cell(fila, 2).Style.NumberFormat.Format = fmt;
            fila++;
        }
        Par("Base comparable", r.BaseRelevado);
        Par("Tolerancia por día", $"±{inf.ToleranciaPct:0.##} %");
        Par("Auditó", r.Usuario ?? "");
        Par("Fecha", r.FechaCreacion.ToString("dd/MM/yyyy HH:mm") + " UTC");
        fila++;
        ws.Cell(fila, 1).Value = "";
        ws.Cell(fila, 2).Value = $"Moneda local ({mon})";
        ws.Cell(fila, 3).Value = "USD";
        ws.Range(fila, 1, fila, 3).Style.Font.SetBold().Fill.SetBackgroundColor(XLColor.FromHtml("#EDEDED"));
        fila++;
        void Tot(string k, decimal? local, decimal? usd, string fmt = Num)
        {
            ws.Cell(fila, 1).Value = k;
            if (local != null) ws.Cell(fila, 2).Value = local.Value;
            if (usd != null) ws.Cell(fila, 3).Value = usd.Value;
            ws.Range(fila, 2, fila, 3).Style.NumberFormat.Format = fmt;
            fila++;
        }
        Tot("Declarado", t.DeclaradoLocal, t.DeclaradoUsd);
        Tot("Relevado", t.RelevadoLocal, t.RelevadoUsd);
        Tot("Diferencia (relevado − declarado)", t.DiferenciaLocal, t.DiferenciaUsd);
        Tot("Dif. % sobre lo declarado", t.DifPct, null, Pct);
        if (!inf.SoloMensual)
        {
            Tot("Declarado (solo días con las dos puntas)", t.DeclaradoLocalComparable, null);
            Tot("Relevado (solo días con las dos puntas)", t.RelevadoLocalComparable, null);
            fila++;
            Par("Días OK", t.DiasOk);
            Par("Días con desvío", t.DiasDesvio);
            Par("Días sin dato relevado", t.DiasSinRelevado);
            Par("Días sin dato declarado", t.DiasSinDeclarado);
            if (t.TicketsDeclarados != null)
            {
                Par("Tickets declarados", t.TicketsDeclarados.Value);
                Par("Tickets relevados (mismos días)", t.TicketsRelevados ?? 0);
            }
        }
        if (inf.Observaciones.Count > 0)
        {
            fila++;
            ws.Cell(fila++, 1).Value = "Observaciones";
            ws.Cell(fila - 1, 1).Style.Font.SetBold();
            foreach (var o in inf.Observaciones) ws.Cell(fila++, 1).Value = "• " + o;
        }
        ws.Column(1).Width = 44;
        ws.Columns(2, 3).Width = 22;

        var wd = wb.AddWorksheet("Detalle diario");
        var enc = new[] { "Fecha", $"Declarado ({mon})", $"Relevado ({mon})", $"Diferencia ({mon})", "Dif. %",
            "Declarado USD", "Relevado USD", "Diferencia USD", "Tipo de cambio", "Estado", "Observación",
            "Tickets declarados", "Tickets relevados", "Ticket prom. declarado", "Ticket prom. relevado" };
        for (var i = 0; i < enc.Length; i++) wd.Cell(1, i + 1).Value = enc[i];
        wd.Row(1).Style.Font.SetBold().Fill.SetBackgroundColor(XLColor.FromHtml("#EDEDED"));
        var n = 2;
        foreach (var d in inf.Dias)
        {
            wd.Cell(n, 1).Value = d.Fecha;
            wd.Cell(n, 1).Style.DateFormat.Format = "dd/MM/yyyy";
            Set(wd.Cell(n, 2), d.DeclaradoLocal); Set(wd.Cell(n, 3), d.RelevadoLocal); Set(wd.Cell(n, 4), d.DiferenciaLocal);
            Set(wd.Cell(n, 5), d.DifPct, Pct);
            Set(wd.Cell(n, 6), d.DeclaradoUsd); Set(wd.Cell(n, 7), d.RelevadoUsd); Set(wd.Cell(n, 8), d.DiferenciaUsd);
            Set(wd.Cell(n, 9), d.TipoCambio, "#,##0.0000");
            wd.Cell(n, 10).Value = Estado(d.Estado);
            wd.Cell(n, 11).Value = d.Observacion ?? "";
            if (d.TicketsDeclarados != null) wd.Cell(n, 12).Value = d.TicketsDeclarados.Value;
            if (d.TicketsRelevados != null) wd.Cell(n, 13).Value = d.TicketsRelevados.Value;
            Set(wd.Cell(n, 14), d.TicketPromedioDeclarado); Set(wd.Cell(n, 15), d.TicketPromedioRelevado);
            if (d.Estado == AuditoriaDDJJComparador.Desvio) wd.Cell(n, 10).Style.Font.SetFontColor(XLColor.Red).Font.SetBold();
            n++;
        }
        if (inf.Dias.Count > 0)
        {
            wd.Cell(n, 1).Value = "Total";
            wd.Row(n).Style.Font.SetBold();
            foreach (var c in new[] { 2, 3, 4, 6, 7, 8 })
            {
                wd.Cell(n, c).FormulaA1 = $"SUM({wd.Cell(2, c).Address}:{wd.Cell(n - 1, c).Address})";
                wd.Cell(n, c).Style.NumberFormat.Format = Num;
            }
        }
        wd.SheetView.FreezeRows(1);
        wd.Columns().AdjustToContents(1, Math.Min(n, 40));
        wd.Column(11).Width = 60;

        var wa = wb.AddWorksheet("Archivos leídos");
        var ea = new[] { "Archivo", "Estado", "Formato", "Perfil", "Hojas / páginas", "Desde", "Hasta", "Días leídos",
            "Total leído", "Montos con impuestos en el origen", "Notas", "Advertencias / mensaje" };
        for (var i = 0; i < ea.Length; i++) wa.Cell(1, i + 1).Value = ea[i];
        wa.Row(1).Style.Font.SetBold().Fill.SetBackgroundColor(XLColor.FromHtml("#EDEDED"));
        n = 2;
        foreach (var a in r.Archivos)
        {
            wa.Cell(n, 1).Value = a.Archivo;
            wa.Cell(n, 2).Value = a.Estado;
            wa.Cell(n, 3).Value = a.Formato ?? "";
            wa.Cell(n, 4).Value = a.Perfil ?? "";
            wa.Cell(n, 5).Value = string.Join(", ", a.Hojas);
            wa.Cell(n, 6).Value = a.Desde ?? "";
            wa.Cell(n, 7).Value = a.Hasta ?? "";
            wa.Cell(n, 8).Value = a.SoloMensual ? "solo total mensual" : a.DiasLeidos.ToString();
            Set(wa.Cell(n, 9), a.Total);
            wa.Cell(n, 10).Value = a.ImpuestosIncluidosOrigen switch { true => "Sí", false => "No", _ => "No se sabe" };
            wa.Cell(n, 11).Value = string.Join(" ", a.Notas);
            wa.Cell(n, 12).Value = string.Join(" ", new[] { a.Mensaje }.Concat(a.Advertencias).Where(s => !string.IsNullOrEmpty(s)));
            n++;
        }
        wa.Columns().AdjustToContents(1, Math.Min(n, 40));
        wa.Column(11).Width = 60;
        wa.Column(12).Width = 60;

        using var ms = new MemoryStream();
        wb.SaveAs(ms);
        return ms.ToArray();
    }

    private static void Set(IXLCell c, decimal? v, string fmt = Num)
    {
        if (v == null) return;
        c.Value = v.Value;
        c.Style.NumberFormat.Format = fmt;
    }

    public static string Estado(string e) => e switch
    {
        AuditoriaDDJJComparador.Ok => "OK",
        AuditoriaDDJJComparador.Desvio => "Desvío",
        AuditoriaDDJJComparador.SinRelevado => "Sin dato relevado",
        AuditoriaDDJJComparador.SinDeclarado => "Sin dato declarado",
        _ => "Sin datos",
    };
}
