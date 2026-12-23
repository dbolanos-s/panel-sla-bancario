namespace PanelSla.Api;

// Cada registro corresponde a una vista del esquema bi. Dapper asigna las
// columnas por nombre, como un serializador de Django REST sobre un queryset.

public record Resumen(
    DateTime FechaCorte, DateTime UltimaCarga, int Cerrados, decimal Cumplimiento,
    int Abiertos, int Vencidos, int VencenEn24h, int RiesgoAlto);

public record Cumplimiento(
    string AnioMes, string Proceso, int SlaHoras, int Cerrados, int EnPlazo, decimal PorcentajeCumplimiento);

public record TiempoEtapa(
    string Proceso, string Etapa, int Orden, int Terminadas,
    decimal PromedioHoras, decimal MedianaHoras, decimal P90Horas, decimal ParteDelSla);

public record CargaResponsable(
    string Responsable, string Equipo, int Abiertos, int Vencidos, int RiesgoAlto, decimal HorasPendientes);

public record CasoAbierto(
    string CasoId, string Proceso, string Responsable, string EtapaActual,
    DateTime FechaIngreso, DateTime FechaLimite, decimal HorasRestantes, decimal HorasEstimadas,
    decimal HolguraHoras, string NivelRiesgo, bool VenceEn24h, string Motivo);
