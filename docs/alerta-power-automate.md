# Alerta de vencimiento: diseño

> **Ejercicio de diseño, fuera del alcance de la demostración.** El proyecto es local y sin costo, así que la alerta no se creó ni se va a activar. Nada de esta página se ha probado.

## Qué debe lograr

- Avisar de los casos con **riesgo Alto** o que **vencen en 24 h**.
- Llegar **una sola vez por caso**, como pide el README.
- No avisar de los ya vencidos: esos van en el panel, porque ya no se pueden prevenir.

## El problema de conexión

Power Automate corre en la nube y la base está en `127.0.0.1`, así que no puede verla.

| Opción | Cómo llega el dato | A favor | En contra |
|---|---|---|---|
| **A. Archivo en OneDrive** (la más simple) | La API exporta un CSV y un script lo deja en OneDrive | No abre puertos; usa conectores comunes | El equipo debe estar encendido |
| B. Puerta de enlace local | Conector de SQL Server a través de una puerta de enlace | Es lo habitual en una empresa | Instalar la puerta de enlace; el conector suele pedir licencia premium |
| C. API publicada | El flujo llama a la API por HTTP | Limpio y en tiempo real | Hay que publicar la API con autenticación; la acción HTTP suele pedir licencia premium |

Las licencias dependen de la cuenta: hay que confirmarlas antes de elegir.

## Flujo (opción A)

```mermaid
flowchart TD
    A[Días hábiles, 08:35] --> B[Leer riesgo.csv de OneDrive]
    B --> C{¿El archivo es de hoy?}
    C -- No --> X[Avisar a Doménica: la carga no corrió]
    C -- Sí --> D[Filtrar: Alto o VenceEn24h, y no Vencido]
    D --> E[Por cada caso, uno a la vez]
    E --> F{¿Clave en AlertasEnviadas?}
    F -- Sí --> G[Omitir]
    F -- No --> H[Registrar clave como Pendiente]
    H --> I[Enviar correo con el motivo]
    I --> J[Marcar como Enviada]
```

**Clave para no repetir:** `CasoId + FechaLimite`, por ejemplo `CASO-03018|2026-12-22T13:48`. Si el plazo de un caso cambia, es un vencimiento nuevo y sí merece otro aviso.

**Por qué se registra antes de enviar:** si el correo falla, queda una fila «Pendiente» que se puede revisar. Al revés, un fallo entre el envío y el registro mandaría el correo dos veces. Se prefiere un aviso por revisar a uno duplicado.

**Por qué uno a la vez:** en paralelo, dos ejecuciones podrían consultar la misma clave antes de que alguna la registre. La concurrencia del bucle y la del disparador se fijan en 1.

## Correo de ejemplo

> **Asunto:** Riesgo de vencimiento: CASO-03018 (Actualización de firmas)
>
> Quedan 3,8 h hábiles y el trabajo pendiente suele tomar 17,9 h. Está en Validación documental; responsable con 10 casos.
> Límite: 22-12-2026 13:48.

## Cómo se probaría

| Caso | Resultado esperado |
|---|---|
| Un caso Alto nuevo | Un correo |
| Ejecutar el flujo dos veces seguidas | Ningún correo más |
| Un caso ya vencido | Ningún correo |
| Cambia la fecha límite de un caso avisado | Un correo nuevo |
| CSV de ayer | Aviso de carga atrasada, ningún correo de casos |

Con la fecha de corte fija el CSV no cambia de un día a otro. Para una demo real hay que pasar la hora actual a la carga.

## Si algún día se construyera

1. Usar una cuenta de Microsoft con permiso de su dueña.
2. Confirmar qué conectores incluye la licencia y si tienen costo.
3. Crear la tabla `AlertasEnviadas` y el flujo, enviando los correos **solo a la propia cuenta**.
4. Ejecutar las cinco pruebas de arriba y anotar el resultado.
