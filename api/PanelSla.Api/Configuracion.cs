using Microsoft.Data.SqlClient;

namespace PanelSla.Api;

public static class Configuracion
{
    /// <summary>
    /// Arma la conexión con las variables SQL_*. En desarrollo también lee el .env
    /// de la raíz del repositorio; una variable de entorno tiene prioridad.
    /// </summary>
    public static string CadenaConexion(IHostEnvironment entorno)
    {
        var env = entorno.IsDevelopment() ? LeerEnv(entorno.ContentRootPath) : [];
        string? Valor(string clave) => Environment.GetEnvironmentVariable(clave) ?? env.GetValueOrDefault(clave);

        return new SqlConnectionStringBuilder
        {
            DataSource = $"{Valor("SQL_SERVIDOR") ?? "127.0.0.1"},{Valor("SQL_PUERTO") ?? "1434"}",
            InitialCatalog = Valor("SQL_BASE") ?? "PanelSla",
            UserID = "panel_lectura",
            Password = Valor("SQL_LECTURA_PASSWORD")
                ?? throw new InvalidOperationException("Falta SQL_LECTURA_PASSWORD. Revisa el archivo .env."),
            // El contenedor local usa un certificado autofirmado.
            TrustServerCertificate = entorno.IsDevelopment(),
            ApplicationIntent = ApplicationIntent.ReadOnly,
        }.ConnectionString;
    }

    private static Dictionary<string, string> LeerEnv(string desde)
    {
        for (var carpeta = new DirectoryInfo(desde); carpeta is not null; carpeta = carpeta.Parent)
        {
            var ruta = Path.Combine(carpeta.FullName, ".env");
            if (!File.Exists(ruta)) continue;
            return File.ReadLines(ruta)
                .Where(l => !l.TrimStart().StartsWith('#') && l.Contains('='))
                .Select(l => l.Split('=', 2))
                .ToDictionary(p => p[0].Trim(), p => p[1].Trim());
        }
        return [];
    }
}
