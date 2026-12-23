# Horas hábiles y feriados

## Horario

- Lunes a viernes, de 08:30 a 16:30: 8 horas o 480 minutos por día.
- Es un **supuesto del proyecto**, no el horario de un banco concreto. Se cambia en `etl/calendario.py` y en `sql/02_tablas.sql`, función `dw.fn_MinutoHabil`; una prueba avisa si quedan distintos.
- Hora local de Ecuador continental (UTC−5, sin horario de verano).
- Un caso que llega de noche o en feriado empieza a contar en la siguiente apertura.
- Un plazo que termina justo al cierre vence a las 16:30 de ese día, no a las 08:30 del siguiente.

## Feriados

La lista está en [datos/feriados.csv](../datos/feriados.csv). Se usan las fechas de **descanso efectivo**.

| 2026 | 2027 |
|---|---|
| 1 y 2 de enero (el 2, por decreto) | 1 de enero |
| 16 y 17 de febrero, Carnaval | 8 y 9 de febrero, Carnaval |
| 3 de abril, Viernes Santo | 26 de marzo, Viernes Santo |
| 1 de mayo, Trabajo | 30 de abril (por el 1 de mayo) |
| 25 de mayo (por el 24) | 24 de mayo, Pichincha |
| 10 de agosto, Primer Grito | 9 de agosto (por el 10) |
| 9 de octubre, Guayaquil | 8 de octubre (por el 9) |
| 2 y 3 de noviembre | 1 y 2 de noviembre |
| 25 de diciembre, Navidad | 25 de diciembre (sábado, no se traslada) |

**Regla de traslado:** sábado, miércoles y jueves pasan al viernes; domingo y martes, al lunes. No se trasladan el 1 de enero, el 25 de diciembre ni el martes de Carnaval.

**Fuentes** (prensa que reproduce el calendario del Viceministerio de Turismo, consultadas el 22-12-2026):

- 2026: [El Comercio](https://www.elcomercio.com/actualidad/negocios/ecuador-define-el-calendario-oficial-de-feriados-nacionales-para-2026/), [Teleamazonas](https://www.teleamazonas.com/actualidad/noticias/ecuador/ecuador-11-feriados-nacionales-2026-calendario-oficial-101597/) y [El Universo](https://www.eluniverso.com/noticias/ecuador/cuantos-dias-de-feriado-quedan-en-el-2026-nota/), que coinciden en las fechas.
- 2 de enero de 2026: [El Comercio](https://www.elcomercio.com/actualidad/ecuador/cambios-feriados-ecuador-fin-ano-como-queda-el-calendario/).
- 2027: [Primicias](https://www.primicias.ec/sociedad/feriados-ecuador2027-calendario-turismo-carnaval-semana-santa-136547/).

**Límites:** no se abrió el documento oficial, solo prensa. No se incluyen feriados locales (por ejemplo, el 25 de julio en Guayaquil).
Un decreto puede agregar días: basta una fila nueva en el CSV y repetir la carga.
