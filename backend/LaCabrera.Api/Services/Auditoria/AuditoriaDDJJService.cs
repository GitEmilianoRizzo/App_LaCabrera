using System.Net.Http.Headers;
using System.Security.Cryptography;
using System.Text.Json;
using System.Text.Json.Serialization;
using ClosedXML.Excel;
using Dapper;
using LaCabrera.Api.Configuration;

namespace LaCabrera.Api.Services.Auditoria;

public interface IAuditoriaDDJJService
{
    Task<AuditoriaResultado> CompararAsync(int franquiciaId, int anio, int mes, decimal toleranciaPct,
        IReadOnlyList<(string Nombre, byte[] Contenido)> archivos, string? usuario, CancellationToken ct = default);
    Task<IReadOnlyList<AuditoriaResumen>> ListarAsync(int? franquiciaId);
    Task<AuditoriaResultado?> ObtenerAsync(int auditoriaId);
    Task<byte[]?> ExcelAsync(int auditoriaId);
}

/// <summary>
/// Auditoría de la DDJJ de una franquicia (T-401): lee los archivos con el parser (perfiles por formato),
/// releva las ventas de la conexión en la misma base, compara día por día y guarda el resultado.
/// Solo lee los datos de ventas: no modifica nada de fact.*.
/// </summary>
public class AuditoriaDDJJService : IAuditoriaDDJJService
{
    public const decimal ToleranciaPorDefecto = 1m;
    private const long TamanioMaximo = 25L * 1024 * 1024;

    private static readonly JsonSerializerOptions Json = new()
    {
        PropertyNameCaseInsensitive = true,
        DefaultIgnoreCondition = JsonIgnoreCondition.Never,
    };

    private readonly IDbConnectionFactory _db;
    private readonly HttpClient _http;
    private readonly ILogger<AuditoriaDDJJService> _logger;
    private readonly string _parserUrl;

    public AuditoriaDDJJService(IDbConnectionFactory db, HttpClient http, IConfiguration configuration, ILogger<AuditoriaDDJJService> logger)
    {
        _db = db;
        _http = http;
        _logger = logger;
        _parserUrl = configuration.GetValue<string>("ParserService:BaseUrl") ?? "http://localhost:8000";
    }

    /// <summary>
    /// Base de lo relevado. Por defecto, la venta neta de la app (sin impuestos, sin service charge, con las
    /// devoluciones restando). Porto Alegre (GCOM) declara el "Faturamento Líquido" = total − propina, con
    /// impuestos, y su conexión guarda la propina dentro del total: se compara total − propina.
    /// </summary>
    public static (string Codigo, string Descripcion) BaseRelevado(string? sistemaOrigen) =>
        string.Equals(sistemaOrigen, "GCOM", StringComparison.OrdinalIgnoreCase)
            ? ("TOTAL_MENOS_PROPINA", "Total de la venta menos la propina (con impuestos), la misma base que el Faturamento Líquido que declara el franquiciado.")
            : ("VENTA_NETA", "Venta neta sin impuestos, sin propina ni service charge y neta de devoluciones (la misma que muestra la app).");

    public async Task<AuditoriaResultado> CompararAsync(int franquiciaId, int anio, int mes, decimal toleranciaPct,
        IReadOnlyList<(string Nombre, byte[] Contenido)> archivos, string? usuario, CancellationToken ct = default)
    {
        if (mes is < 1 or > 12 || anio is < 2020 or > 2100) throw new ArgumentException("Período inválido");
        if (archivos.Count == 0) throw new ArgumentException("Adjuntá al menos un archivo");
        if (archivos.Any(a => a.Contenido.LongLength > TamanioMaximo)) throw new ArgumentException("Cada archivo puede pesar hasta 25 MB");
        if (toleranciaPct is < 0 or > 50) throw new ArgumentException("La tolerancia tiene que estar entre 0 y 50 %");

        using var cn = _db.CreateConnection();
        var fr = await cn.QueryFirstOrDefaultAsync<FranquiciaInfo>(@"
            SELECT f.FranquiciaId, f.Codigo, f.Nombre, f.SistemaOrigen, m.CodigoISO AS Moneda
            FROM dim.Franquicia f LEFT JOIN dim.Moneda m ON m.MonedaId = f.MonedaId
            WHERE f.FranquiciaId = @franquiciaId", new { franquiciaId })
            ?? throw new ArgumentException("Franquicia inexistente");

        var lectura = await LeerArchivosAsync(fr.Codigo, anio, mes, archivos, ct);

        // Lo declarado: se suman por día los archivos que se leyeron bien
        var declarado = new Dictionary<DateTime, AuditoriaDDJJComparador.DiaDeclarado>();
        decimal? mensual = null;
        var traeTickets = false;
        foreach (var a in lectura.Archivos.Where(a => a.Estado == "OK"))
        {
            if (a.SoloMensual && a.Total is { } t) mensual = (mensual ?? 0) + t;
            foreach (var d in a.Dias)
            {
                var f = d.Fecha.Date;
                declarado.TryGetValue(f, out var prev);
                declarado[f] = new AuditoriaDDJJComparador.DiaDeclarado(f, (prev?.Neto ?? 0) + d.Neto,
                    Sumar(prev?.Tickets, d.Tickets), Sumar(prev?.Cubiertos, d.Cubiertos));
                traeTickets |= d.Tickets != null;
            }
        }

        var (baseCodigo, baseDescripcion) = BaseRelevado(fr.SistemaOrigen);
        var relevado = await RelevarAsync(cn, fr.FranquiciaId, anio, mes, baseCodigo);
        var cotizaciones = await CotizacionesAsync(cn, fr.Moneda, anio, mes);
        decimal? Tc(DateTime dia) => string.Equals(fr.Moneda, "USD", StringComparison.OrdinalIgnoreCase) ? 1m
            : cotizaciones.Where(c => c.Fecha <= dia).OrderByDescending(c => c.Fecha).Select(c => (decimal?)c.UnidadesPorUsd).FirstOrDefault();

        var informe = AuditoriaDDJJComparador.Comparar(anio, mes, toleranciaPct, declarado,
            declarado.Count == 0 ? mensual : null, relevado, Tc, traeTickets);

        var resultado = new AuditoriaResultado
        {
            Franquicia = new AuditoriaFranquicia(fr.FranquiciaId, fr.Codigo, fr.Nombre, fr.Moneda),
            BaseRelevado = baseDescripcion,
            Informe = informe,
            Archivos = lectura.Archivos,
            Usuario = usuario,
            FechaCreacion = DateTime.UtcNow,
        };
        if (!lectura.Archivos.Any(a => a.Estado == "OK"))
            informe.Observaciones.Insert(0, "Ningún archivo se pudo leer para esta franquicia y período: no hay nada declarado para comparar.");
        if (relevado.Count == 0)
            informe.Observaciones.Insert(0, "La conexión de esta franquicia no tiene ventas en el período.");

        resultado.Id = await GuardarAsync(cn, resultado, archivos);
        return resultado;
    }

    private static int? Sumar(int? a, int? b) => a is null && b is null ? null : (a ?? 0) + (b ?? 0);

    private async Task<LecturaParser> LeerArchivosAsync(string franquicia, int anio, int mes,
        IReadOnlyList<(string Nombre, byte[] Contenido)> archivos, CancellationToken ct)
    {
        using var form = new MultipartFormDataContent
        {
            { new StringContent(franquicia), "franquicia" },
            { new StringContent(anio.ToString()), "anio" },
            { new StringContent(mes.ToString()), "mes" },
        };
        foreach (var (nombre, contenido) in archivos)
        {
            var parte = new ByteArrayContent(contenido);
            parte.Headers.ContentType = new MediaTypeHeaderValue("application/octet-stream");
            form.Add(parte, "archivos", Path.GetFileName(nombre));
        }
        using var resp = await _http.PostAsync($"{_parserUrl.TrimEnd('/')}/auditoria/leer", form, ct);
        var cuerpo = await resp.Content.ReadAsStringAsync(ct);
        if (!resp.IsSuccessStatusCode)
        {
            _logger.LogWarning("Parser /auditoria/leer respondió {Status}", (int)resp.StatusCode);
            throw new InvalidOperationException($"El lector de archivos respondió {(int)resp.StatusCode}");
        }
        return JsonSerializer.Deserialize<LecturaParser>(cuerpo, Json) ?? new LecturaParser();
    }

    private static async Task<Dictionary<DateTime, AuditoriaDDJJComparador.DiaRelevado>> RelevarAsync(
        System.Data.IDbConnection cn, int franquiciaId, int anio, int mes, string baseCodigo)
    {
        var desde = new DateTime(anio, mes, 1);
        var hasta = desde.AddMonths(1).AddDays(-1);
        // Tickets no anulados (las devoluciones REFUNDED no están anuladas y restan); la propina no es venta.
        // Los tickets se cuentan sin las devoluciones: no son ventas nuevas.
        var filas = await cn.QueryAsync<(DateTime Fecha, decimal Neto, decimal TotalMenosPropina, int Tickets,
            decimal Propina, decimal Impuesto, decimal Servicio, decimal Devoluciones)>(@"
            SELECT vt.FechaNegocio,
                   SUM(COALESCE(vt.ImporteNetoSinImpuesto, vt.ImporteNeto) - ISNULL(vt.ImporteServicio, 0)),
                   SUM(ISNULL(vt.ImporteBruto, 0) - ISNULL(vt.ImportePropina, 0)),
                   SUM(CASE WHEN vt.Estado = 'REFUNDED' THEN 0 ELSE 1 END),
                   SUM(ISNULL(vt.ImportePropina, 0)),
                   SUM(ISNULL(vt.ImporteImpuesto, 0)),
                   SUM(ISNULL(vt.ImporteServicio, 0)),
                   SUM(CASE WHEN vt.Estado = 'REFUNDED' THEN COALESCE(vt.ImporteNetoSinImpuesto, vt.ImporteNeto) ELSE 0 END)
            FROM fact.VentaTicket vt
            WHERE vt.FranquiciaId = @franquiciaId AND vt.EstaAnulado = 0
              AND vt.FechaNegocio BETWEEN @desde AND @hasta
            GROUP BY vt.FechaNegocio", new { franquiciaId, desde, hasta });

        return filas.ToDictionary(f => f.Fecha.Date, f => new AuditoriaDDJJComparador.DiaRelevado(
            f.Fecha.Date, Math.Round(baseCodigo == "TOTAL_MENOS_PROPINA" ? f.TotalMenosPropina : f.Neto, 2),
            f.Tickets, f.Propina, f.Impuesto, f.Servicio, f.Devoluciones));
    }

    /// <summary>La misma cotización que usa la app para venta_neta_usd: la última con fecha ≤ al día.</summary>
    private static async Task<List<(DateTime Fecha, decimal UnidadesPorUsd)>> CotizacionesAsync(
        System.Data.IDbConnection cn, string? moneda, int anio, int mes)
    {
        if (string.IsNullOrEmpty(moneda) || moneda == "USD") return new();
        var hasta = new DateTime(anio, mes, 1).AddMonths(1).AddDays(-1);
        var desde = new DateTime(anio, mes, 1);
        var filas = await cn.QueryAsync<(DateTime Fecha, decimal UnidadesPorUsd)>(@"
            SELECT Fecha, UnidadesPorUsd FROM dim.TipoCambio
            WHERE CodigoMoneda = @moneda AND UnidadesPorUsd > 0 AND Fecha BETWEEN @desde AND @hasta
            UNION
            SELECT TOP 1 Fecha, UnidadesPorUsd FROM dim.TipoCambio
            WHERE CodigoMoneda = @moneda AND UnidadesPorUsd > 0 AND Fecha < @desde ORDER BY Fecha DESC",
            new { moneda, desde, hasta });
        return filas.ToList();
    }

    private static async Task<int> GuardarAsync(System.Data.IDbConnection cn, AuditoriaResultado r,
        IReadOnlyList<(string Nombre, byte[] Contenido)> archivos)
    {
        cn.Open();
        using var tx = cn.BeginTransaction();
        var t = r.Informe.Totales;
        var id = await cn.ExecuteScalarAsync<int>(@"
            INSERT INTO audit.AuditoriaDDJJ (FranquiciaId, Anio, Mes, ToleranciaPct, MonedaCodigo, TotalDeclaradoLocal,
                TotalRelevadoLocal, TotalDeclaradoUsd, TotalRelevadoUsd, DiasDesvio, ResultadoJson, Usuario, FechaCreacion)
            OUTPUT INSERTED.AuditoriaDDJJId
            VALUES (@FranquiciaId, @Anio, @Mes, @Tol, @Moneda, @DecL, @RelL, @DecU, @RelU, @Desvio, @Json, @Usuario, @Fecha)",
            new
            {
                FranquiciaId = r.Franquicia.Id, r.Informe.Anio, r.Informe.Mes, Tol = r.Informe.ToleranciaPct,
                Moneda = r.Franquicia.Moneda, DecL = t.DeclaradoLocal, RelL = t.RelevadoLocal, DecU = t.DeclaradoUsd,
                RelU = t.RelevadoUsd, Desvio = t.DiasDesvio, Json = JsonSerializer.Serialize(r), r.Usuario, Fecha = r.FechaCreacion,
            }, tx);
        for (var i = 0; i < archivos.Count; i++)
        {
            var leido = i < r.Archivos.Count ? r.Archivos[i] : null;
            await cn.ExecuteAsync(@"
                INSERT INTO audit.AuditoriaDDJJArchivo (AuditoriaDDJJId, NombreArchivo, TamanioBytes, HashSha256, Perfil, Estado, TotalLeido)
                VALUES (@id, @Nombre, @Tam, @Hash, @Perfil, @Estado, @Total)",
                new
                {
                    id, Nombre = Path.GetFileName(archivos[i].Nombre), Tam = archivos[i].Contenido.Length,
                    Hash = Convert.ToHexString(SHA256.HashData(archivos[i].Contenido)).ToLowerInvariant(),
                    Perfil = leido?.Perfil, Estado = leido?.Estado ?? "ERROR", Total = leido?.Total,
                }, tx);
        }
        tx.Commit();
        return id;
    }

    public async Task<IReadOnlyList<AuditoriaResumen>> ListarAsync(int? franquiciaId)
    {
        using var cn = _db.CreateConnection();
        var filas = await cn.QueryAsync<AuditoriaResumen>(@"
            SELECT TOP 200 a.AuditoriaDDJJId AS Id, a.FranquiciaId, f.Nombre AS FranquiciaNombre, a.Anio, a.Mes,
                   a.MonedaCodigo AS Moneda, a.TotalDeclaradoLocal, a.TotalRelevadoLocal, a.TotalDeclaradoUsd,
                   a.TotalRelevadoUsd, a.DiasDesvio, a.Usuario, a.FechaCreacion
            FROM audit.AuditoriaDDJJ a JOIN dim.Franquicia f ON f.FranquiciaId = a.FranquiciaId
            WHERE (@franquiciaId IS NULL OR a.FranquiciaId = @franquiciaId)
            ORDER BY a.FechaCreacion DESC", new { franquiciaId });
        return filas.ToList();
    }

    public async Task<AuditoriaResultado?> ObtenerAsync(int auditoriaId)
    {
        using var cn = _db.CreateConnection();
        var json = await cn.QueryFirstOrDefaultAsync<string>(
            "SELECT ResultadoJson FROM audit.AuditoriaDDJJ WHERE AuditoriaDDJJId = @auditoriaId", new { auditoriaId });
        if (json == null) return null;
        var r = JsonSerializer.Deserialize<AuditoriaResultado>(json, Json)!;
        r.Id = auditoriaId;
        return r;
    }

    public async Task<byte[]?> ExcelAsync(int auditoriaId)
    {
        var r = await ObtenerAsync(auditoriaId);
        return r == null ? null : AuditoriaDDJJExcel.Armar(r);
    }

    private record FranquiciaInfo(int FranquiciaId, string Codigo, string Nombre, string? SistemaOrigen, string? Moneda);
}

// ---------------------------------------------------------------- DTOs

public record AuditoriaFranquicia(
    [property: JsonPropertyName("id")] int Id,
    [property: JsonPropertyName("codigo")] string Codigo,
    [property: JsonPropertyName("nombre")] string Nombre,
    [property: JsonPropertyName("moneda")] string? Moneda);

public class AuditoriaResultado
{
    [JsonPropertyName("id")] public int Id { get; set; }
    [JsonPropertyName("franquicia")] public AuditoriaFranquicia Franquicia { get; set; } = new(0, "", "", null);
    [JsonPropertyName("base_relevado")] public string BaseRelevado { get; set; } = "";
    [JsonPropertyName("informe")] public AuditoriaInforme Informe { get; set; } = new();
    [JsonPropertyName("archivos")] public List<ArchivoLeido> Archivos { get; set; } = new();
    [JsonPropertyName("usuario")] public string? Usuario { get; set; }
    [JsonPropertyName("fecha_creacion")] public DateTime FechaCreacion { get; set; }
}

public class AuditoriaResumen
{
    [JsonPropertyName("id")] public int Id { get; set; }
    [JsonPropertyName("franquicia_id")] public int FranquiciaId { get; set; }
    [JsonPropertyName("franquicia_nombre")] public string FranquiciaNombre { get; set; } = "";
    [JsonPropertyName("anio")] public short Anio { get; set; }
    [JsonPropertyName("mes")] public byte Mes { get; set; }
    [JsonPropertyName("moneda")] public string? Moneda { get; set; }
    [JsonPropertyName("total_declarado_local")] public decimal? TotalDeclaradoLocal { get; set; }
    [JsonPropertyName("total_relevado_local")] public decimal? TotalRelevadoLocal { get; set; }
    [JsonPropertyName("total_declarado_usd")] public decimal? TotalDeclaradoUsd { get; set; }
    [JsonPropertyName("total_relevado_usd")] public decimal? TotalRelevadoUsd { get; set; }
    [JsonPropertyName("dias_desvio")] public int DiasDesvio { get; set; }
    [JsonPropertyName("usuario")] public string? Usuario { get; set; }
    [JsonPropertyName("fecha_creacion")] public DateTime FechaCreacion { get; set; }
}

/// <summary>Lo que devuelve el parser (/auditoria/leer) por archivo.</summary>
public class ArchivoLeido
{
    [JsonPropertyName("archivo")] public string Archivo { get; set; } = "";
    [JsonPropertyName("estado")] public string Estado { get; set; } = "";
    [JsonPropertyName("mensaje")] public string? Mensaje { get; set; }
    [JsonPropertyName("perfil")] public string? Perfil { get; set; }
    [JsonPropertyName("formato")] public string? Formato { get; set; }
    [JsonPropertyName("hojas")] public List<string> Hojas { get; set; } = new();
    [JsonPropertyName("impuestos_incluidos_origen")] public bool? ImpuestosIncluidosOrigen { get; set; }
    [JsonPropertyName("moneda")] public string? Moneda { get; set; }
    [JsonPropertyName("notas")] public List<string> Notas { get; set; } = new();
    [JsonPropertyName("advertencias")] public List<string> Advertencias { get; set; } = new();
    [JsonPropertyName("desde")] public string? Desde { get; set; }
    [JsonPropertyName("hasta")] public string? Hasta { get; set; }
    [JsonPropertyName("dias_leidos")] public int DiasLeidos { get; set; }
    [JsonPropertyName("total")] public decimal? Total { get; set; }
    [JsonPropertyName("solo_mensual")] public bool SoloMensual { get; set; }
    [JsonPropertyName("detalle")] public string? Detalle { get; set; }
    [JsonPropertyName("otras_franquicias")] public List<string> OtrasFranquicias { get; set; } = new();
    [JsonPropertyName("dias")] public List<DiaLeido> Dias { get; set; } = new();
}

public class DiaLeido
{
    [JsonPropertyName("fecha")] public DateTime Fecha { get; set; }
    [JsonPropertyName("neto")] public decimal Neto { get; set; }
    [JsonPropertyName("tickets")] public int? Tickets { get; set; }
    [JsonPropertyName("cubiertos")] public int? Cubiertos { get; set; }
}

public class LecturaParser
{
    [JsonPropertyName("archivos")] public List<ArchivoLeido> Archivos { get; set; } = new();
}
