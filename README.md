# Panel de SLA e indicadores operativos

Panel en Power BI para seguir el cumplimiento de los acuerdos de nivel de servicio (SLA) de procesos bancarios: qué casos están por vencer, dónde se acumulan y qué etapa causa el retraso.

> Todos los datos son **ficticios** y el proyecto no tiene relación con ningún banco.
> **Estado:** terminado como demostración local y gratuita. No usa Power BI Service, licencias de pago ni servicios en la nube.

![Página de resumen](docs/capturas/resumen.png)

## Ver la demostración

Solo necesitas [Power BI Desktop](https://www.microsoft.com/power-platform/products/power-bi/desktop), que es gratuito y para Windows. Sin servidor, sin claves y sin iniciar sesión.

1. Descarga el repositorio y abre `powerbi/demo/PanelSlaDemo.pbip`.
2. Pulsa **Actualizar** en la pestaña Inicio. Los datos ya vienen dentro del archivo; hasta ese momento el panel se ve vacío.
3. Usa los filtros de arriba y las tres pestañas de abajo.

Los casos, las personas y los plazos salen de un generador con semilla fija: **nada es real**. La fecha de corte es siempre el 22-12-2026 a las 10:00, así que verás los mismos números que en estas capturas.

## Problema

Un área operativa atiende solicitudes con plazos distintos (apertura de cuentas, servicios de cobro, actualización de firmas). Si el seguimiento se hace a mano, el incumplimiento se descubre cuando el plazo ya venció.

## Qué responde

| Pregunta | Resultado con los datos simulados (corte: 22-12-2026 10:00) |
|---|---|
| ¿Qué porcentaje se cerró dentro del SLA? | 79,1 % de 3010 casos. Peor mes: diciembre, 72,0 %. Peor proceso: Servicio de cobro, 76,3 % |
| ¿Qué casos abiertos vencen en 24 horas? | 7 de 45. Otros 7 **ya vencieron** y se muestran aparte |
| ¿En qué etapa se pierde más tiempo? | Validación documental: 7,8 h hábiles de promedio. En Servicio de cobro y Reclamo de tarjeta es Aprobación |
| ¿Cómo se reparte la carga? | De 0 a 11 casos por persona; dos responsables tienen 21 de los 45 |

**Regla del indicador:** cumplimiento = casos cerrados dentro del plazo ÷ casos cerrados en el período. Los abiertos y ya vencidos se muestran aparte, para que el porcentaje no los oculte.

## Qué lo hace distinto: riesgo proyectado

Una alerta común avisa cuando queda poco tiempo. Esta compara el tiempo que queda con el trabajo que falta:

```text
trabajo estimado = (mediana restante de la etapa actual + medianas de las etapas pendientes) × factor de carga
holgura          = horas hábiles hasta el límite − trabajo estimado      →  negativa = riesgo Alto
```

Cada caso lleva su motivo en palabras: *«Quedan 20,9 h hábiles y el trabajo pendiente suele tomar 27,4 h. Está en Aprobación; responsable con 7 casos.»*

La regla se aplicó en 42 miércoles pasados, usando solo lo que se sabía cada día, y se comparó con lo que ocurrió después:

| Alerta | Incumplimientos avisados | Avisos correctos | Anticipación media |
|---|---|---|---|
| **Riesgo proyectado** | **60,0 %** | **72,6 %** | **16,9 h hábiles** |
| 80 % del SLA consumido | 18,2 % | 66,7 % | 4,8 h hábiles |
| Vence en 24 h | 26,8 % | 44,2 % | 4,3 h hábiles |

Son 1287 observaciones; un mismo caso puede aparecer en varias semanas. **Los datos son simulados** y en la simulación la carga alarga las etapas, así que esto demuestra que la regla está bien construida, no que acertaría igual en un banco real.

![Casos en riesgo](docs/capturas/casos-en-riesgo.png)
![Análisis por etapa](docs/capturas/analisis-por-etapa.png)

## Arquitectura

```mermaid
flowchart LR
    G[Generador Python<br/>semilla fija] --> C[CSV]
    C --> S[(stg<br/>copia cruda)]
    S --> D[(dw<br/>estrella y regla)]
    D --> B[(bi<br/>vistas)]
    B --> P[Power BI<br/>TMDL y DAX]
    B --> E[Demostración<br/>datos incluidos]
    B --> A[API ASP.NET Core<br/>CSV y JSON]
```

| Parte | Herramienta | Carpeta |
|---|---|---|
| Datos ficticios y carga | Python, pyodbc | `etl/`, `datos/` |
| Base, estrella y vistas | SQL Server 2022 en Docker | `sql/` |
| Modelo, medidas e informe | Power BI en texto (PBIP, TMDL, PBIR) | `powerbi/` |
| Exportación | ASP.NET Core 10, Dapper, Swagger | `api/` |
| Pruebas | pytest, xUnit | `tests/`, `api/PanelSla.Api.Tests/` |

**Estrella:** `Hechos_Caso` (una fila por caso) y `Hechos_Etapa` (una por caso y etapa), con `Dim_Proceso`, `Dim_Responsable`, `Dim_Etapa` y `Dim_Fecha`.
El SLA se mide en [horas hábiles con feriados de Ecuador](docs/horas-habiles.md).

## Cómo reproducirlo completo (opcional)

Esto recrea los datos, la base y la API en tu equipo. Tampoco tiene costo.

**Necesitas:** Windows, Docker Desktop, Python 3.13 o superior, [ODBC Driver 18 para SQL Server](https://learn.microsoft.com/sql/connect/odbc/download-odbc-driver-for-sql-server), .NET SDK 10 y Power BI Desktop. Puertos libres: 1434 y 5085.

1. Crea tu configuración y complétala. `ACCEPT_EULA=Y` significa que aceptas la licencia de SQL Server.

   ```powershell
   Copy-Item .env.example .env
   ```

2. Levanta SQL Server y espera a que esté listo.

   ```powershell
   docker compose up -d --wait
   ```

3. Instala las dependencias, genera los datos y cárgalos. La carga se puede repetir: no duplica.

   ```powershell
   python -m venv .venv
   ```

   ```powershell
   .venv\Scripts\python -m pip install -r requirements.txt
   ```

   ```powershell
   .venv\Scripts\python -m etl.generar
   ```

   ```powershell
   .venv\Scripts\python -m etl.cargar
   ```

   Debe terminar con 3055 casos y 15 176 etapas.

4. Levanta la API y abre <http://localhost:5085/swagger>.

   ```powershell
   dotnet run --project api/PanelSla.Api
   ```

   Ejemplo: `http://localhost:5085/api/indicadores/cumplimiento?desde=2026-10&formato=csv`

5. Opcional: conecta Power BI a tu base. Abre `powerbi/PanelSla.pbip`, pulsa **Actualizar** y en las credenciales elige **Base de datos**, usuario `panel_lectura` y la clave `SQL_LECTURA_PASSWORD` de tu `.env`. Si cambiaste el puerto o la base, ajusta los parámetros `Servidor` y `BaseDatos`.

Si cambias los datos o el informe, vuelve a crear la demostración con `.venv\Scripts\python -m etl.demo`.

## Cómo apagar todo

1. Cierra Power BI Desktop. No hace falta guardar.
2. Detén la API con `Ctrl+C` en su terminal.
3. Apaga SQL Server. Los datos se conservan para la próxima vez.

   ```powershell
   docker compose stop
   ```

![Swagger](docs/capturas/swagger.png)

## Pruebas

```powershell
.venv\Scripts\python -m pytest
```

```powershell
dotnet test api/PanelSla.sln
```

- **KPI contra SQL independiente.** Las consultas de [tests/independiente.py](tests/independiente.py) parten de los datos crudos y cuentan las horas hábiles con otro método.
- **Medidas DAX contra SQL.** Consultan el informe abierto en Power BI Desktop. Si no está abierto, se **omiten**.
- **Sin mirar el futuro.** Se borra todo lo posterior a un corte pasado y la predicción no debe cambiar.
- **Carga repetible**, permisos de solo lectura, calendario igual en Python y SQL, y archivos del informe coherentes con el modelo.

## Qué está comprobado y qué no

| Tema | Estado |
|---|---|
| KPI de las vistas y de la API | Comprobado contra SQL |
| Medidas DAX | Comprobado contra SQL, en la demostración abierta en Power BI Desktop |
| Demostración sin servidor | Abre y carga sin claves. Se probaron con clics los filtros Mes y Proceso (Resumen), Nivel y Responsable (Casos en riesgo) y Proceso (Análisis por etapa) |
| Conexión opcional de Power BI a SQL Server | **No comprobada**: nadie ha escrito la clave en Power BI todavía |

## Límites

- La API no tiene autenticación: es para uso local.
- La alerta por correo no forma parte de la demostración; queda como [ejercicio de diseño](docs/alerta-power-automate.md).
- La fecha de corte es fija para que el resultado se pueda reproducir.
- Si un caso cambia de responsable, se guarda solo el actual.
- Horario de 08:30 a 16:30 supuesto; sin feriados locales.

## Documentación

[Plan y benchmarking](docs/plan.md) · [Horas hábiles](docs/horas-habiles.md) · [Diseño de la alerta](docs/alerta-power-automate.md) · [Guía de aprendizaje](docs/aprendizaje.md)

## Autora

Doménica Bolaños · [github.com/dbolanos-s](https://github.com/dbolanos-s)
