#:package Microsoft.AnalysisServices.AdomdClient@19.*
// Ejecuta una consulta DAX en el modelo abierto en Power BI Desktop y escribe el resultado como JSON.
// Uso: dotnet run consultar.cs -- <puerto>  (la consulta DAX entra por stdin)
using System.Text;
using System.Text.Json;
using Microsoft.AnalysisServices.AdomdClient;

Console.OutputEncoding = Encoding.UTF8;
using var entrada = new StreamReader(Console.OpenStandardInput(), Encoding.UTF8);
using var conexion = new AdomdConnection($"Data Source=localhost:{args[0]}");
conexion.Open();
using var comando = new AdomdCommand(await entrada.ReadToEndAsync(), conexion);
using var lector = comando.ExecuteReader();
using var salida = new Utf8JsonWriter(Console.OpenStandardOutput());
salida.WriteStartArray();
while (lector.Read())
{
    salida.WriteStartArray();
    for (var i = 0; i < lector.FieldCount; i++)
    {
        var valor = lector.IsDBNull(i) ? null : lector.GetValue(i);
        switch (valor)
        {
            case null: salida.WriteNullValue(); break;
            case string s: salida.WriteStringValue(s); break;
            case bool b: salida.WriteBooleanValue(b); break;
            case DateTime f: salida.WriteStringValue(f.ToString("s")); break;
            default: salida.WriteNumberValue(Convert.ToDouble(valor)); break;
        }
    }
    salida.WriteEndArray();
}
salida.WriteEndArray();
