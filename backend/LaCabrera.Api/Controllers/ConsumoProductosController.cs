using System.Text.Json;
using LaCabrera.Api.Services.Consumo;
using Microsoft.AspNetCore.Mvc;
using Swashbuckle.AspNetCore.Annotations;

namespace LaCabrera.Api.Controllers;

/// <summary>Consumo por producto canónico y zona: alimenta el mapa de consumo (sección "Mapa de Consumo").</summary>
[ApiController]
[Route("api/v1/dashboard/consumo-productos")]
[Produces("application/json")]
public class ConsumoProductosController : ControllerBase
{
    // Sin indentar: la respuesta trae miles de filas compactas.
    private static readonly JsonSerializerOptions Json = new() { PropertyNamingPolicy = JsonNamingPolicy.SnakeCaseLower };

    private readonly IConsumoProductosService _service;
    private readonly IControlMapaConsumoService _control;

    public ConsumoProductosController(IConsumoProductosService service, IControlMapaConsumoService control)
    {
        _service = service;
        _control = control;
    }

    [HttpGet]
    [SwaggerOperation(Summary = "Consumo por producto canónico",
        Description = "Unidades, kg y venta (USD y ARS) por día, franquicia y producto canónico. Por defecto, los últimos 60 días con datos.")]
    public async Task<IActionResult> Get([FromQuery] DateTime? fechaDesde, [FromQuery] DateTime? fechaHasta, [FromQuery] int? franquiciaId)
    {
        var data = await _service.GetAsync(fechaDesde, fechaHasta, franquiciaId);
        return new JsonResult(data, Json);
    }

    [HttpGet("platos")]
    [SwaggerOperation(Summary = "Platos concretos de unas franquicias",
        Description = "Venta, porciones y cantidad por plato (nombre del POS) con su producto canónico, en el rango y las franquicias pedidas (franquiciaIds=1,2,3). Mismos criterios que la matriz: la suma de los platos da la venta.")]
    public async Task<IActionResult> GetPlatos([FromQuery] DateTime fechaDesde, [FromQuery] DateTime fechaHasta, [FromQuery] string franquiciaIds)
    {
        var ids = (franquiciaIds ?? "").Split(',', StringSplitOptions.RemoveEmptyEntries | StringSplitOptions.TrimEntries)
            .Select(x => int.TryParse(x, out var n) ? n : 0).Where(n => n > 0).Distinct().ToList();
        if (ids.Count == 0 || ids.Count > 100) return BadRequest(new { message = "franquiciaIds: entre 1 y 100 franquicias" });
        var data = await _service.GetPlatosAsync(fechaDesde, fechaHasta, ids);
        return new JsonResult(data, Json);
    }

    [HttpGet("control")]
    [SwaggerOperation(Summary = "Control de la regla del Mapa de Consumo",
        Description = "Por franquicia: ubicación en el mapa, cotización, % de venta clasificada (con los nombres a clasificar), no producto, días sin detalle y cubiertos. Ventana: los últimos N días con ventas de cada franquicia.")]
    public async Task<IActionResult> GetControl([FromQuery] int dias = 30)
    {
        var data = await _control.ControlarAsync(dias);
        return new JsonResult(data, Json);
    }
}
