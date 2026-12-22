# Panel de SLA e indicadores operativos

Panel en Power BI para seguir el cumplimiento de los acuerdos de nivel de servicio (SLA) de procesos bancarios: qué casos están por vencer, dónde se acumulan y qué etapa causa el retraso.

> **Estado: en desarrollo.** Este documento es el plan. Todos los datos serán ficticios y el proyecto no tiene relación con ningún banco.

## Problema

Un área operativa atiende solicitudes con plazos distintos (apertura de cuentas, servicios de cobro, actualización de firmas). Si el seguimiento se hace a mano, el incumplimiento se descubre cuando el plazo ya venció.

## Preguntas que debe responder

1. ¿Qué porcentaje de casos se cerró dentro del SLA, por proceso y por mes?
2. ¿Qué casos abiertos vencen en las próximas 24 horas?
3. ¿En qué etapa se pierde más tiempo?
4. ¿Cómo se reparte la carga entre los responsables?

## Tecnologías previstas

| Parte | Herramienta |
|---|---|
| Datos ficticios | Python |
| Base de datos y vistas | SQL Server |
| Modelo y medidas | Power BI, DAX |
| Alertas de vencimiento | Power Automate |

## Modelo de datos

- `Hechos_Caso`: proceso, responsable, fecha de ingreso, fecha límite, fecha de cierre y estado.
- `Hechos_Etapa`: caso, etapa, inicio y fin.
- `Dim_Proceso` (con su SLA en horas), `Dim_Responsable` y `Dim_Fecha`.

**Regla del indicador:** cumplimiento = casos cerrados dentro del plazo ÷ casos cerrados en el período. Los abiertos y ya vencidos se muestran aparte, para que el porcentaje no los oculte.

## Plan de trabajo

- [ ] Generar casos ficticios con una semilla fija, para que el resultado sea reproducible
- [ ] Crear las tablas y vistas en SQL Server
- [ ] Definir las horas hábiles y los feriados
- [ ] Construir el modelo y las medidas DAX
- [ ] Diseñar tres páginas: resumen, casos en riesgo y análisis por etapa
- [ ] Crear el flujo de alertas en Power Automate
- [ ] Contrastar cada indicador del panel con una consulta SQL
- [ ] Publicar capturas y conclusiones en este README

## Terminado cuando

- Los totales del panel coinciden con las consultas SQL.
- Otra persona puede reproducirlo siguiendo este README.
- La alerta llega una sola vez por cada caso en riesgo.

## Autora

Doménica Bolaños · [github.com/dbolanos-s](https://github.com/dbolanos-s)
