# Guía de aprendizaje

Para poder explicar cada parte en una entrevista. Compara con lo que ya usas: Django, PostgreSQL y React.

## Hito 1. Plan y elemento diferenciador

**Qué se hizo y por qué.** Se revisó qué muestran UiPath, Zendesk y Jira. Todos miden el plazo; pocos explican *por qué* un caso va a fallar. De ahí sale el riesgo proyectado.

**Lee:** [plan.md](plan.md).

**Preguntas**

1. *¿Por qué no usaste machine learning?* Porque quien atiende el caso necesita saber qué hacer. «Quedan 4 h y faltan 18 h de trabajo» se entiende; «82 % de probabilidad» no. Además es una línea base: un modelo tendría que superarla para justificarse.
2. *¿Por qué los vencidos van aparte?* El cumplimiento divide entre casos **cerrados**. Un caso vencido que nadie cierra no baja el porcentaje: el indicador se vería mejor justo cuando peor va la operación.
3. *¿Por qué una fecha de corte fija?* Con la hora actual, el resultado cambiaría cada día y no se podría reproducir ni probar.

**Tu turno.** Explica en voz alta, en menos de un minuto, la diferencia entre «vence pronto» y «no va a alcanzar».

## Hito 2. Generador y horas hábiles

**Qué se hizo y por qué.** Una simulación por eventos crea 3055 casos. Una semilla fija hace que siempre salgan los mismos. Para medir horas hábiles, cada instante se convierte en una **posición**: minutos laborables acumulados desde el 1 de enero de 2026. Así, una duración es una resta.

**Lee:** [etl/calendario.py](../etl/calendario.py), luego [etl/generar.py](../etl/generar.py) y [tests/test_calendario.py](../tests/test_calendario.py).

**Preguntas**

1. *¿Cómo calculas las horas hábiles entre dos fechas?* Resto dos posiciones acumuladas. La alternativa, recorrer día por día, da lo mismo pero cuesta más; la uso solo como prueba independiente.
2. *¿Qué casos límite probaste?* Plazo que termina justo al cierre, fin de semana, ingreso de noche, Carnaval, feriado trasladado y Navidad.
3. *¿Para qué sirve la semilla?* El generador aleatorio empieza en el mismo punto y otra persona obtiene los mismos números.
4. *¿Qué limita a los datos simulados?* Reflejan mis supuestos. Puedo probar que el cálculo es correcto, no sacar conclusiones sobre un banco.

**Tu turno.** Calcula a mano la fecha límite de un caso que entra el viernes 22-05-2026 a las 15:30 con SLA de 8 horas. Compruébalo con `Calendario().sumar_horas(...)`. Pista: el lunes 25 es feriado.

## Hito 3. SQL Server y modelo en estrella

**Qué se hizo y por qué.** Tres esquemas: `stg` (copia cruda), `dw` (estrella) y `bi` (vistas). La API y Power BI solo ven `bi`, con un usuario que no puede escribir.

| En PostgreSQL y Django | En SQL Server |
|---|---|
| `SERIAL` o `IDENTITY` | `IDENTITY` |
| `CREATE OR REPLACE` | `CREATE OR ALTER` |
| `LIMIT 10` | `TOP 10` |
| `LATERAL` | `CROSS APPLY` / `OUTER APPLY` |
| `boolean` | `bit` |
| `PERCENTILE_CONT` agrega con `GROUP BY` | Es función de ventana: pide `OVER` y luego `DISTINCT` |
| `bulk_create` | `fast_executemany` |
| `transaction.atomic()` | `BEGIN TRANSACTION` con `SET XACT_ABORT ON` |

**Lee:** [sql/02_tablas.sql](../sql/02_tablas.sql), [sql/03_carga.sql](../sql/03_carga.sql), [sql/04_riesgo.sql](../sql/04_riesgo.sql).

**Preguntas**

1. *¿Qué es un modelo en estrella y por qué no normalizar más?* Hechos con números en el centro y dimensiones que los describen alrededor. En una app, como en Django, se normaliza para escribir sin errores; aquí se busca leer y filtrar rápido.
2. *¿Cuál es el grano de cada tabla de hechos?* `Hechos_Caso`: un caso. `Hechos_Etapa`: una etapa de un caso. Mezclarlos contaría el mismo caso hasta cinco veces.
3. *¿Cómo evitas duplicados?* Clave primaria, y una carga que actualiza lo que existe, inserta lo nuevo y borra lo que ya no viene. Todo en una transacción.
4. *Cuéntame un problema de rendimiento que resolviste.* La carga llegó a tardar 370 s. El tiempo se iba en evaluar la regla: SQL Server recalculaba las medianas muchas veces. Las guardé en variables de tabla y bajó a 19,5 s, con resultados idénticos. Se midió en mi equipo con otros contenedores activos: es un orden de magnitud, no un benchmark.
5. *¿Cómo sabes que la evaluación no hace trampa?* La función recibe la fecha de corte y filtra `Fin <= @Corte`. Una prueba borra el futuro y comprueba que la predicción no cambia.

**Tu turno.** Agrega un feriado inventado a `datos/feriados.csv`, repite la carga y mira qué pruebas fallan y por qué. Después deshaz el cambio.

## Hito 4. API en ASP.NET Core

**Qué se hizo y por qué.** Siete indicadores de solo lectura en JSON o CSV. Se usó Dapper y no Entity Framework porque solo se leen vistas: no hay entidades que guardar.

| Django REST | ASP.NET Core |
|---|---|
| `urls.py` y vista | `app.MapGet("/ruta", ...)` |
| Serializer | `record` |
| `cursor.execute(sql, params)` | `db.QueryAsync<T>(sql, new { ... })` |
| Inyección manual o `settings` | `builder.Services` y parámetros del endpoint |
| `APIClient` | `WebApplicationFactory` |
| drf-spectacular | Swashbuckle |

**Lee:** [Program.cs](../api/PanelSla.Api/Program.cs), [Csv.cs](../api/PanelSla.Api/Csv.cs), [ApiTests.cs](../api/PanelSla.Api.Tests/ApiTests.cs).

**Preguntas**

1. *¿Cómo evitas la inyección SQL?* Los valores viajan como parámetros. Una prueba envía `x' OR '1'='1` y recibe cero filas.
2. *¿Qué riesgo tiene exportar un CSV?* Un texto que empieza con `=` se ejecuta como fórmula en Excel. Se le antepone un apóstrofo.
3. *¿Por qué un usuario de base de datos aparte?* Mínimo privilegio: aunque la API tuviera un fallo, ese usuario no puede escribir ni leer las tablas internas.
4. *¿Qué le falta para producción?* Autenticación, límite de peticiones, HTTPS y un certificado válido en SQL Server.

**Tu turno.** Agrega el filtro `equipo` a `/carga`, con su prueba.

## Hito 5. Power BI y DAX

**Qué se hizo y por qué.** El modelo está en TMDL y el informe en PBIR: texto que Git compara línea por línea. Un `.pbix` es un binario y no permite revisar cambios.

**La idea clave de DAX:** una medida no tiene un valor fijo; se calcula en el **contexto de filtro** de cada celda. `CALCULATE` cambia ese contexto. Se parece a un `queryset` al que cada visual le agrega su propio `.filter()`.

**Lee:** [Medidas.tmdl](../powerbi/PanelSla.SemanticModel/definition/tables/Medidas.tmdl) y [relationships.tmdl](../powerbi/PanelSla.SemanticModel/definition/relationships.tmdl).

**Preguntas**

1. *¿Medida o columna calculada?* La columna se guarda por fila al actualizar; la medida se calcula al consultar. Un porcentaje debe ser medida: promediar porcentajes por fila daría otro resultado.
2. *¿Por qué `REMOVEFILTERS(Dim_Fecha)` en los abiertos?* La relación activa usa la fecha de cierre y un caso abierto no la tiene. Al filtrar un mes, desaparecerían todos.
3. *¿Qué es `USERELATIONSHIP`?* Entre dos tablas solo puede haber una relación activa. Con esa función una medida usa otra, por ejemplo la fecha de ingreso.
4. *¿Por qué `DIVIDE` y no `/`?* Devuelve vacío si el divisor es cero, en vez de un error.
5. *¿Cuál es la etapa que más demora?* En total, Validación documental. Pero en Reclamo de tarjeta y Servicio de cobro es Aprobación: el total depende de la mezcla de procesos y conviene filtrar antes de concluir.

**La demostración.** `powerbi/demo` es el mismo informe con los datos comprimidos dentro de cada tabla, como hace «Introducir datos» en Power BI. La crea [etl/demo.py](../etl/demo.py) y una prueba comprueba que solo cambia el origen de los datos.

**Tu turno.** Abre `powerbi/demo/PanelSlaDemo.pbip`, pulsa Actualizar y crea la medida `Horas promedio del caso` a partir de `Hechos_Caso[MinutosHabiles]`. Guarda y mira el cambio con `git diff`. Después deshazlo con `git restore powerbi/demo`.

## Hito 6. Pruebas

**Qué se hizo y por qué.** Si la prueba repite la misma fórmula, repite el mismo error. Por eso los controles parten de los datos crudos y usan otro método.

**Lee:** [independiente.py](../tests/independiente.py), [test_kpis.py](../tests/test_kpis.py), [test_dax.py](../tests/test_dax.py).

**Preguntas**

1. *¿Cómo validaste los indicadores?* Cada KPI se compara con una consulta que no usa el modelo. La regla de riesgo se programó otra vez en Python.
2. *¿Cómo pruebas DAX de forma automática?* Power BI Desktop levanta un motor local de Analysis Services. La prueba busca su puerto, envía DAX y compara con SQL.
3. *¿Qué pasa si Power BI está cerrado?* Esas pruebas se omiten y pytest lo dice. Omitida no es aprobada.

**Tu turno.** Cambia `<=` por `<` en `CumpleSla` dentro de una copia y mira qué prueba lo detecta. Si ninguna lo hace, escribe la que falta.

## Hito 7. Alerta (solo diseño)

**Lee:** [alerta-power-automate.md](alerta-power-automate.md).

**Preguntas**

1. *¿Cómo evitas avisar dos veces?* Una clave `CasoId + FechaLimite` se registra antes de enviar.
2. *¿Por qué registrar antes y no después?* Si falla entre los dos pasos, prefiero un aviso por revisar a un correo duplicado.
3. *¿Por qué la nube no lee tu base?* Está en `127.0.0.1`. Hace falta un archivo intermedio, una puerta de enlace o publicar la API.

**Tu turno.** Decide qué opción usarías en una empresa y defiéndela en tres frases.

## Qué puedes decir y qué no

- Sí: «Evalué la regla en 42 cortes pasados con datos simulados: avisó del 60 % de los incumplimientos, frente al 27 % de la alerta de 24 horas».
- No: «Reduje los incumplimientos de un banco». No hubo banco ni usuarios.
