using System.Globalization;
using System.Reflection;
using System.Text;

namespace PanelSla.Api;

public static class Csv
{
    /// <summary>Escribe una lista de registros como CSV (coma, punto decimal, UTF-8 con BOM para Excel).</summary>
    public static byte[] Escribir<T>(IEnumerable<T> filas)
    {
        PropertyInfo[] columnas = typeof(T).GetProperties();
        var texto = new StringBuilder();
        texto.AppendJoin(',', columnas.Select(c => c.Name)).Append("\r\n");
        foreach (var fila in filas)
            texto.AppendJoin(',', columnas.Select(c => Campo(c.GetValue(fila)))).Append("\r\n");

        return [.. Encoding.UTF8.GetPreamble(), .. Encoding.UTF8.GetBytes(texto.ToString())];
    }

    private static string Campo(object? valor)
    {
        var texto = valor switch
        {
            null => "",
            DateTime f => f.ToString("yyyy-MM-dd HH:mm:ss", CultureInfo.InvariantCulture),
            // Un texto que empieza así se ejecutaría como fórmula al abrirlo en Excel.
            string s when s.Length > 0 && "=+-@\t\r".Contains(s[0]) => "'" + s,
            IFormattable n => n.ToString(null, CultureInfo.InvariantCulture),
            _ => valor.ToString() ?? "",
        };
        return texto.AsSpan().ContainsAny(",\"\r\n") ? $"\"{texto.Replace("\"", "\"\"")}\"" : texto;
    }
}
