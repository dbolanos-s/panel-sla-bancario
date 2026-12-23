using System.Text.RegularExpressions;
using Dapper;
using Microsoft.Data.SqlClient;
using Microsoft.OpenApi;
using PanelSla.Api;

var builder = WebApplication.CreateBuilder(args);

var conexion = Configuracion.CadenaConexion(builder.Environment);
builder.Services.AddScoped(_ => new SqlConnection(conexion));
builder.Services.AddProblemDetails();
builder.Services.AddEndpointsApiExplorer();
builder.Services.AddSwaggerGen(o => o.SwaggerDoc("v1", new OpenApiInfo
{
    Title = "Panel SLA: exportación de indicadores",
    Version = "v1",
    Description = "Solo lectura. Todos los datos son ficticios. Agrega `formato=csv` para descargar un archivo.",
}));

var app = builder.Build();
app.UseExceptionHandler();
app.UseStatusCodePages();
app.UseSwagger();
app.UseSwaggerUI(o => o.DocumentTitle = "Panel SLA · API");

app.MapGet("/", () => Results.Redirect("/swagger")).ExcludeFromDescription();

app.MapGet("/salud", async (SqlConnection db) =>
{
    await db.ExecuteScalarAsync<int>("SELECT 1");
    return Results.Ok(new { estado = "ok" });
}).WithTags("Estado").WithSummary("Comprueba que la API llega a la base de datos");

var api = app.MapGroup("/api/indicadores").WithTags("Indicadores");

api.MapGet("/resumen", async (SqlConnection db, string? formato) =>
        Exportar(await db.QueryAsync<Resumen>("SELECT * FROM bi.Resumen"), formato, "resumen"))
    .WithSummary("Totales a la fecha de corte").Produces<Resumen[]>().ProducesProblem(400);

api.MapGet("/cumplimiento", async (SqlConnection db, string? desde, string? hasta, string? proceso, string? formato) =>
    {
        if (!EsMes(desde) || !EsMes(hasta))
            return Results.Problem("Los meses se escriben AAAA-MM, por ejemplo 2026-03.", statusCode: 400);
        // Los valores viajan como parámetros: nunca se concatenan al SQL.
        return Exportar(await db.QueryAsync<Cumplimiento>("""
            SELECT AnioMes, Proceso, SlaHoras, Cerrados, EnPlazo, Cumplimiento AS PorcentajeCumplimiento
            FROM bi.KpiCumplimiento
            WHERE (@desde IS NULL OR AnioMes >= @desde) AND (@hasta IS NULL OR AnioMes <= @hasta)
              AND (@proceso IS NULL OR Proceso = @proceso)
            ORDER BY AnioMes, Proceso
            """, new { desde, hasta, proceso }), formato, "cumplimiento");
    })
    .WithSummary("Cumplimiento por proceso y mes de cierre (0 a 1)").Produces<Cumplimiento[]>().ProducesProblem(400);

api.MapGet("/etapas", async (SqlConnection db, string? proceso, string? formato) =>
        Exportar(await db.QueryAsync<TiempoEtapa>("""
            SELECT * FROM bi.KpiEtapa WHERE @proceso IS NULL OR Proceso = @proceso ORDER BY Proceso, Orden
            """, new { proceso }), formato, "etapas"))
    .WithSummary("Horas hábiles por etapa y proceso").Produces<TiempoEtapa[]>().ProducesProblem(400);

api.MapGet("/carga", async (SqlConnection db, string? formato) =>
        Exportar(await db.QueryAsync<CargaResponsable>(
            "SELECT * FROM bi.KpiCarga ORDER BY Abiertos DESC, Responsable"), formato, "carga"))
    .WithSummary("Casos abiertos por responsable").Produces<CargaResponsable[]>().ProducesProblem(400);

api.MapGet("/vencen-24h", async (SqlConnection db, string? formato) =>
        Exportar(await Casos(db, "VenceEn24h = 1"), formato, "vencen-24h"))
    .WithSummary("Casos abiertos que vencen en las 24 horas siguientes al corte").Produces<CasoAbierto[]>().ProducesProblem(400);

api.MapGet("/vencidos", async (SqlConnection db, string? formato) =>
        Exportar(await Casos(db, "NivelRiesgo = 'Vencido'"), formato, "vencidos"))
    .WithSummary("Casos abiertos que ya vencieron (no entran en el cumplimiento)").Produces<CasoAbierto[]>().ProducesProblem(400);

api.MapGet("/riesgo", async (SqlConnection db, string? nivel, string? formato) =>
    {
        string[] niveles = ["Vencido", "Alto", "Medio", "Bajo"];
        if (nivel is not null && !niveles.Contains(nivel, StringComparer.OrdinalIgnoreCase))
            return Results.Problem($"Nivel debe ser uno de: {string.Join(", ", niveles)}.", statusCode: 400);
        return Exportar(await Casos(db, "@nivel IS NULL OR NivelRiesgo = @nivel", new { nivel }), formato, "riesgo");
    })
    .WithSummary("Riesgo proyectado de cada caso abierto, con su motivo").Produces<CasoAbierto[]>().ProducesProblem(400);

app.Run();

// `filtro` siempre es un texto fijo de este archivo, nunca algo que escriba el usuario.
static Task<IEnumerable<CasoAbierto>> Casos(SqlConnection db, string filtro, object? valores = null) =>
    db.QueryAsync<CasoAbierto>($"""
        SELECT CasoId, Proceso, Responsable, EtapaActual, FechaIngreso, FechaLimite, HorasRestantes,
               HorasEstimadas, HolguraHoras, NivelRiesgo, VenceEn24h, Motivo
        FROM bi.RiesgoCaso WHERE {filtro} ORDER BY OrdenRiesgo, HolguraHoras, CasoId
        """, valores);

static IResult Exportar<T>(IEnumerable<T> filas, string? formato, string nombre) => formato?.ToLowerInvariant() switch
{
    null or "" or "json" => Results.Ok(filas),
    "csv" => Results.File(Csv.Escribir(filas), "text/csv; charset=utf-8", $"{nombre}.csv"),
    _ => Results.Problem("Formato debe ser json o csv.", statusCode: 400),
};

static bool EsMes(string? texto) => texto is null || Regex.IsMatch(texto, @"^\d{4}-(0[1-9]|1[0-2])$");

public partial class Program;
