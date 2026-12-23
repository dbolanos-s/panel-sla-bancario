using System.Net;
using System.Net.Http.Json;
using System.Text;
using Microsoft.AspNetCore.Mvc.Testing;
using PanelSla.Api;

namespace PanelSla.Api.Tests;

// WebApplicationFactory levanta la API en memoria, como el APIClient de Django.
// Usa la base real del contenedor: antes hay que ejecutar la carga.
public class ApiTests(WebApplicationFactory<Program> fabrica) : IClassFixture<WebApplicationFactory<Program>>
{
    private readonly HttpClient _cliente = fabrica.CreateClient();

    [Theory]
    [InlineData("resumen")]
    [InlineData("cumplimiento")]
    [InlineData("etapas")]
    [InlineData("carga")]
    [InlineData("vencen-24h")]
    [InlineData("vencidos")]
    [InlineData("riesgo")]
    public async Task Csv_y_json_tienen_las_mismas_filas(string indicador)
    {
        var json = await _cliente.GetFromJsonAsync<object[]>($"/api/indicadores/{indicador}");
        var respuesta = await _cliente.GetAsync($"/api/indicadores/{indicador}?formato=csv");
        var lineas = (await respuesta.Content.ReadAsStringAsync()).TrimEnd().Split("\r\n");

        Assert.NotEmpty(json!);
        Assert.Equal("text/csv", respuesta.Content.Headers.ContentType!.MediaType);
        Assert.Equal(json!.Length, lineas.Length - 1);
    }

    [Theory]
    [InlineData("cumplimiento?desde=marzo")]
    [InlineData("cumplimiento?hasta=2026-13")]
    [InlineData("riesgo?nivel=urgente")]
    [InlineData("carga?formato=xml")]
    public async Task Parametro_invalido_devuelve_400(string ruta) =>
        Assert.Equal(HttpStatusCode.BadRequest, (await _cliente.GetAsync($"/api/indicadores/{ruta}")).StatusCode);

    [Fact]
    public async Task Cumplimiento_filtra_por_mes_y_proceso()
    {
        var filas = await _cliente.GetFromJsonAsync<Cumplimiento[]>(
            "/api/indicadores/cumplimiento?desde=2026-03&hasta=2026-04&proceso=Servicio de cobro");

        Assert.Equal(["2026-03", "2026-04"], filas!.Select(f => f.AnioMes));
        Assert.All(filas!, f => Assert.Equal("Servicio de cobro", f.Proceso));
    }

    [Fact]
    public async Task El_resumen_coincide_con_los_listados()
    {
        var resumen = (await _cliente.GetFromJsonAsync<Resumen[]>("/api/indicadores/resumen"))!.Single();
        var riesgo = (await _cliente.GetFromJsonAsync<CasoAbierto[]>("/api/indicadores/riesgo"))!;
        var vencidos = (await _cliente.GetFromJsonAsync<CasoAbierto[]>("/api/indicadores/vencidos"))!;
        var carga = (await _cliente.GetFromJsonAsync<CargaResponsable[]>("/api/indicadores/carga"))!;

        Assert.Equal(resumen.Abiertos, riesgo.Length);
        Assert.Equal(resumen.Abiertos, carga.Sum(c => c.Abiertos));
        Assert.Equal(resumen.Vencidos, vencidos.Length);
        Assert.All(vencidos, v => Assert.True(v.FechaLimite < resumen.FechaCorte && !v.VenceEn24h));
    }

    [Fact]
    public async Task Un_intento_de_inyeccion_se_trata_como_texto() =>
        Assert.Empty((await _cliente.GetFromJsonAsync<TiempoEtapa[]>(
            "/api/indicadores/etapas?proceso=" + Uri.EscapeDataString("x' OR '1'='1")))!);

    [Fact]
    public async Task Swagger_describe_los_indicadores() =>
        Assert.Contains("/api/indicadores/riesgo", await _cliente.GetStringAsync("/swagger/v1/swagger.json"));
}

public class CsvTests
{
    private record Fila(string Texto, decimal Numero);

    [Fact]
    public void Escapa_comas_comillas_y_formulas()
    {
        var csv = Encoding.UTF8.GetString(Csv.Escribir([new Fila("a, \"b\"", -1.5m), new Fila("=1+1", 2m)]));

        Assert.Equal("\uFEFFTexto,Numero\r\n\"a, \"\"b\"\"\",-1.5\r\n'=1+1,2\r\n", csv);
    }
}
