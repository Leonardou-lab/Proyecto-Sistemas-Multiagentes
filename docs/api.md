# Contrato JSON entre Mesa y WebGL

El servidor (`Backend/city_server.py`, Flask, puerto 8585) corre el modelo de Mesa. La
visualización (`Frontend/`, Vite, puerto 5173) le pide los datos y los dibuja.

## Coordenadas

- `x` es la columna de Mesa y `z` es la fila de Mesa (la `y` de Mesa), igual que en el
  proyecto base del curso.
- `(0, 0)` es la esquina de abajo a la izquierda del mapa: la última fila de
  `2025_base.txt` es `z = 0`.
- La visualización invierte `z` al dibujar, para que el mapa se vea como el archivo de texto.

## Orden de las llamadas

1. `POST /init`: crea el modelo.
2. `GET /getCity`: una sola vez, para armar la ciudad.
3. `GET /update`: en cada step, para mover coches y semáforos.

Para reiniciar la simulación se vuelve a llamar `POST /init`. Para cambiar cada cuántos steps
aparecen coches sin reiniciar se llama `POST /config`.

## Valores fijos

| Campo | Valores |
|---|---|
| `direction` | `Up`, `Down`, `Left`, `Right` |
| `state` de un semáforo | `green`, `yellow`, `red` |
| `state` de un coche | `driving`, `waiting_light`, `waiting_car`, `waiting_crossing` |

Qué significa el `state` de un coche:

- `driving`: avanzó en este step.
- `waiting_light`: está detenido frente a un semáforo en rojo o en amarillo.
- `waiting_car`: tiene otro coche enfrente.
- `waiting_crossing`: espera para no quedarse parado dentro del cruce.

Cuando un coche llega a su destino sale de la simulación: ya no aparece en `cars`.

## `POST /init`

Crea un modelo nuevo y reemplaza al anterior. Todos los campos del cuerpo son opcionales:

```json
{ "seed": 42, "spawnInterval": 10, "smartLights": true }
```

| Campo | Tipo | Por omisión | Qué hace |
|---|---|---|---|
| `seed` | entero | `42` | Semilla: con la misma semilla sale la misma simulación |
| `spawnInterval` | entero ≥ 1 | `10` | Cada cuántos steps aparecen coches en las 4 esquinas |
| `smartLights` | booleano | `true` | Semáforos que ajustan su verde según los coches que esperan |
| `trafficAwareRouting` | booleano | `true` | Los coches recalculan su ruta para evitar el tráfico |
| `maxSteps` | entero | sin tope | Detiene la simulación en ese step (se usa en los experimentos) |

Respuesta `200`:

```json
{
  "message": "Modelo creado",
  "width": 36,
  "height": 35,
  "options": { "seed": 42, "spawn_interval": 10, "smart_lights": true,
               "traffic_aware_routing": true, "max_steps": null }
}
```

Si un campo no se puede convertir (por ejemplo, `"seed": "abc"`), responde `400`:

```json
{ "message": "Parámetros inválidos" }
```

## `GET /getCity`

El ambiente fijo de la ciudad. Se pide una sola vez, justo después de `/init`.

```json
{
  "width": 36,
  "height": 35,
  "roads": [
    { "x": 0, "z": 0, "direction": "Right", "isLight": false },
    { "x": 5, "z": 6, "direction": "Right", "isLight": true }
  ],
  "obstacles": [{ "x": 2, "z": 2 }],
  "destinations": [{ "x": 3, "z": 10 }],
  "spawnPoints": [
    { "x": 0, "z": 0 }, { "x": 35, "z": 0 }, { "x": 35, "z": 34 }, { "x": 0, "z": 34 }
  ],
  "lightGroups": [
    { "id": 0, "direction": "Right", "cells": [{ "x": 5, "z": 6 }, { "x": 5, "z": 7 }], "state": "green" }
  ]
}
```

| Campo | Qué es | En el mapa base |
|---|---|---|
| `roads` | Celdas por donde circulan los coches. Las de semáforo traen `isLight: true` y la dirección que se dedujo de sus vecinas | 820 |
| `obstacles` | Edificios (`#` en el mapa) | 414 |
| `destinations` | Destinos (`D` en el mapa) | 26 |
| `spawnPoints` | Las 4 esquinas donde aparecen los coches | 4 |
| `lightGroups` | Semáforos vecinos que controlan el mismo acceso (por ejemplo, `SS` sobre dos carriles); se prenden y se apagan juntos | 24 grupos (48 semáforos) en 12 cruces |

## `GET /update`

Avanza un step el modelo y regresa cómo quedó. Si la simulación ya se detuvo, no avanza y
regresa el último estado con `"running": false`.

```json
{
  "currentStep": 13,
  "running": true,
  "cars": [
    { "id": "1280", "x": 1, "z": 31, "direction": "Down", "state": "driving",
      "destination": { "x": 10, "z": 20 } }
  ],
  "lights": [{ "id": 0, "state": "red" }],
  "stats": {
    "step": 13, "running": true, "stopReason": null,
    "spawned": 8, "arrived": 0, "active": 8, "waiting": 0,
    "averageTripSteps": 0.0, "averageWaitSteps": 0.0,
    "laneChanges": 0, "reroutes": 0, "smartLights": true
  }
}
```

- `cars[].id` es texto y no cambia mientras el coche existe: la visualización lo usa para
  saber qué coche se movió.
- `lights[].id` es el `id` del grupo que mandó `/getCity`.

Qué es cada campo de `stats`:

| Campo | Qué es |
|---|---|
| `step` | Step actual |
| `running` | `false` cuando la simulación se detuvo |
| `stopReason` | Por qué se detuvo, o `null` si sigue corriendo. Por ejemplo: `"Ya no se pueden agregar coches: las cuatro esquinas están ocupadas"` |
| `spawned` | Coches creados desde el inicio |
| `arrived` | Coches que llegaron a su destino |
| `active` | Coches en la ciudad en este step |
| `waiting` | Coches que no avanzaron en este step |
| `averageTripSteps` | Promedio de steps que tardó cada coche que llegó |
| `averageWaitSteps` | Promedio de steps que esperó cada coche que llegó |
| `laneChanges` | Cambios de carril que llevan los coches que están ahorita en la ciudad |
| `reroutes` | Veces que recalcularon su ruta los coches que están ahorita en la ciudad |
| `smartLights` | Si los semáforos inteligentes están activos |

## `POST /config`

Cambia cada cuántos steps aparecen coches sin reiniciar la simulación. Los coches que ya están
siguen igual y el cambio cuenta desde el siguiente step.

```json
{ "spawnInterval": 3 }
```

Respuesta `200`:

```json
{ "spawnInterval": 3 }
```

Si falta `spawnInterval`, no es un número o es menor a 1, responde `400` y se queda el valor anterior.

## Rutas de apoyo

Regresan lo mismo que `/update`, pero sin avanzar el modelo. Sirven para revisar el estado
desde el navegador.

| Ruta | Respuesta |
|---|---|
| `GET /getCars` | `{ "cars": [...] }` |
| `GET /getLights` | `{ "lights": [...] }` |
| `GET /getStats` | El objeto `stats` |

## Errores

| Código | Cuándo | Cuerpo |
|---|---|---|
| `400` | `/init` o `/config` con un parámetro inválido | `{ "message": "Parámetros inválidos" }` |
| `409` | Cualquier otra ruta antes de llamar `/init` | `{ "message": "Primero llama a /init" }` |
