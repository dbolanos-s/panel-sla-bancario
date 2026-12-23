# Plan de la primera versión

Fecha: 22-12-2026. Todos los datos son ficticios y el proyecto no tiene relación con ningún banco.

## 1. De dónde sale el alcance

| Fuente | Qué aporta | Decisión |
|---|---|---|
| README publicado | Tema (SLA de procesos bancarios), cuatro preguntas, regla del indicador, tres páginas | Se respeta tal cual |
| Ficha del proyecto 2 | Modelo en estrella, Python → SQL Server, Power BI con DAX, API ASP.NET Core para exportar | Se conserva; «ventas» pasa a ser «SLA bancario» |
| Borrador del CV | «Panel en Power BI con indicadores en DAX y filtros interactivos, y una API en .NET para exportar reportes» | Cada frase debe poder demostrarse con este repositorio |

## 2. Benchmarking breve

Se revisó documentación pública el 22-12-2026. No se probaron los productos.

| Producto | Qué muestra | Qué se toma | Qué falta para este caso |
|---|---|---|---|
| [UiPath Orchestrator, Queues SLA](https://docs.uipath.com/orchestrator/automation-cloud/latest/user-guide/monitoring-queue-sla) | En SLA, en riesgo, fuera de SLA; tiempo hasta el primer vencimiento; robots necesarios según el tiempo medio de atención | Predecir con **carga + tiempo histórico**, no solo con el reloj | Usa plazos corridos, sin calendario laboral; deja de predecir si ya hay un vencido |
| [Zendesk, políticas de SLA](https://support.zendesk.com/hc/en-us/articles/4408829459866) | Metas por prioridad, en horas corridas u **horas hábiles** | El plazo se mide en horas hábiles | La página no describe predicción |
| [Jira Service Management, SLA](https://support.atlassian.com/jira-service-management-cloud/docs/what-are-slas/) | Calendarios que pausan el reloj cuando la oficina cierra por feriado | Calendario con feriados explícitos | La página no describe predicción |
| [Kissflow, predicción de incumplimiento](https://kissflow.com/workflow/ai-sla-breach-prediction-workflow/) (texto comercial) | Probabilidad por caso con antigüedad, cola y responsable | Las mismas señales | Modelo estadístico: una probabilidad es difícil de explicar a quien atiende el caso |

Una página de la comunidad de ServiceNow no se pudo leer (error 403) y no se usa.

## 3. Elemento diferenciador: riesgo proyectado explicable

Un tablero común avisa cuando **falta poco tiempo**. Eso llega tarde para un caso al que le quedan 20 horas
hábiles pero tres etapas que suelen tomar 30. Este panel compara el tiempo que queda con el trabajo que falta:

```text
trabajo estimado = (mediana restante de la etapa actual + medianas de las etapas pendientes) × factor de carga
holgura          = horas hábiles hasta el límite − trabajo estimado
```

| Nivel | Condición |
|---|---|
| Vencido | la fecha límite ya pasó (se cuenta aparte) |
| Alto | holgura < 0: al ritmo habitual no alcanza |
| Medio | holgura entre 0 y 20 % del SLA |
| Bajo | el resto |

- **Mediana por proceso y etapa**, calculada solo con etapas terminadas **antes** de la fecha de corte.
- **Mediana restante:** la mediana de lo que tardaron en terminar las etapas que ya habían durado al menos lo mismo que la actual. Así un caso atascado no aparece «casi listo».
- **Factor de carga** = casos abiertos del responsable ÷ promedio de abiertos por responsable, limitado entre 0,8 y 1,5.
- Cada caso lleva un **motivo en texto** que se puede leer en una reunión.
- **Se mide, no se supone:** la regla recibe la fecha de corte como parámetro. Se ejecuta en cortes pasados y se compara con lo que ocurrió, contra la alerta simple «vence en 24 h». Como los datos son simulados, el resultado prueba que la regla está bien construida, no que acertaría en un banco real.

## 4. Decisiones

| Tema | Decisión | Motivo |
|---|---|---|
| Fecha de corte | Fija: 22-12-2026 10:00 (`dw.Parametro`) | Con `GETDATE()` el resultado cambiaría cada día y nadie podría reproducirlo |
| «Vence en 24 h» | 24 horas **corridas** desde el corte | Es lo que dice el README; el SLA sí se mide en horas hábiles |
| Horario hábil | Lunes a viernes, 08:30–16:30 (8 h) | Supuesto del proyecto, no de un banco concreto |
| Feriados | Nacionales de Ecuador 2026–2027, con fuente | Ver [horas-habiles.md](horas-habiles.md) |
| Mes del cumplimiento | Mes de **cierre** | El README define «cerrados en el período» |
| Carga | Copia completa: actualiza, inserta y elimina en una transacción | Repetirla no duplica; si falla, no queda a medias |
| Puertos | SQL Server 1434, API 5085 | 1433 y 5080 son del sistema de citas |
| Acceso de la API y Power BI | Usuario `panel_lectura`, solo `SELECT` sobre el esquema `bi` | Mínimo privilegio |

## 5. Hitos

1. Plan y benchmarking.
2. Generador con semilla fija, horas hábiles y feriados.
3. SQL Server: preparación (`stg`), estrella (`dw`), vistas (`bi`) y carga repetible.
4. API de exportación con Swagger.
5. Power BI: modelo TMDL, medidas DAX e informe de tres páginas.
6. Pruebas de cada KPI contra SQL independiente.
7. README con capturas, guía de aprendizaje y diseño de la alerta.

## 6. Fuera de esta versión

- Power Automate: queda solo el [ejercicio de diseño](alerta-power-automate.md).
- Power BI Service y cualquier servicio con costo. El proyecto se cerró el 23-12-2026 como demostración local, con los datos incluidos en `powerbi/demo`.
- Autenticación de la API, historial de cambios de responsable (SCD tipo 2).
