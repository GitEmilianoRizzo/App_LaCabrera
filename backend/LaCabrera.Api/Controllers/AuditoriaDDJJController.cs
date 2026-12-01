using System.Security.Claims;
using LaCabrera.Api.Services.Auditoria;
using Microsoft.AspNetCore.Mvc;
using Swashbuckle.AspNetCore.Annotations;

namespace LaCabrera.Api.Controllers;

/// <summary>Auditoría de la DDJJ de ventas de cada franquicia contra lo relevado por su conexión (T-401).</summary>
[ApiController]
[Route("api/v1/auditoria-ddjj")]
[Produces("application/json")]
public class AuditoriaDDJJController : ControllerBase
{
    private const int MaxArchivos = 20;
    private readonly IAuditoriaDDJJService _service;

    public AuditoriaDDJJController(IAuditoriaDDJJService service) => _service = service;

    [HttpPost("comparar")]
    [RequestSizeLimit(120 * 1024 * 1024)]
    [SwaggerOperation(Summary = "Comparar la DDJJ contra lo relevado",
        Description = "Lee los archivos de la DDJJ (xlsx, xls, csv, pdf), compara día por día con la conexión y guarda la auditoría.")]
    public async Task<IActionResult> Comparar([FromForm] int franquiciaId, [FromForm] int anio, [FromForm] int mes,
        [FromForm] decimal? toleranciaPct, [FromForm] List<IFormFile> archivos, CancellationToken ct)
    {
        if (archivos == null || archivos.Count == 0) return BadRequest(new { message = "Adjuntá al menos un archivo" });
        if (archivos.Count > MaxArchivos) return BadRequest(new { message = $"Como máximo {MaxArchivos} archivos" });

        var leidos = new List<(string, byte[])>();
        foreach (var a in archivos)
        {
            using var ms = new MemoryStream();
            await a.CopyToAsync(ms, ct);
            leidos.Add((a.FileName, ms.ToArray()));
        }
        var usuario = User.FindFirst(ClaimTypes.Email)?.Value ?? User.FindFirst("email")?.Value ?? User.Identity?.Name;
        try
        {
            var r = await _service.CompararAsync(franquiciaId, anio, mes, toleranciaPct ?? AuditoriaDDJJService.ToleranciaPorDefecto,
                leidos, usuario, ct);
            return Ok(r);
        }
        catch (ArgumentException e)
        {
            return BadRequest(new { message = e.Message });
        }
        catch (InvalidOperationException e)
        {
            return StatusCode(502, new { message = e.Message });
        }
    }

    [HttpGet]
    [SwaggerOperation(Summary = "Auditorías guardadas", Description = "Las últimas auditorías, opcionalmente de una franquicia.")]
    public async Task<IActionResult> Listar([FromQuery] int? franquiciaId) => Ok(await _service.ListarAsync(franquiciaId));

    [HttpGet("{id:int}")]
    [SwaggerOperation(Summary = "Ver una auditoría guardada")]
    public async Task<IActionResult> Obtener(int id)
    {
        var r = await _service.ObtenerAsync(id);
        return r == null ? NotFound() : Ok(r);
    }

    [HttpGet("{id:int}/excel")]
    [SwaggerOperation(Summary = "Excel de una auditoría", Description = "Hojas: Resumen, Detalle diario y Archivos leídos.")]
    public async Task<IActionResult> Excel(int id)
    {
        var r = await _service.ObtenerAsync(id);
        if (r == null) return NotFound();
        var bytes = AuditoriaDDJJExcel.Armar(r);
        var nombre = $"Auditoria_DDJJ_{r.Franquicia.Codigo}_{r.Informe.Anio}-{r.Informe.Mes:00}.xlsx";
        return File(bytes, "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet", nombre);
    }
}
