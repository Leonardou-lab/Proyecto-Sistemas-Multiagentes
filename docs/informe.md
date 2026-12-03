# Movilidad urbana: simulación multiagentes del tráfico

TC2008B · Modelación de sistemas multiagentes con gráficas computacionales

Equipo: [Nombre completo de Leo · matrícula] y Gonzalo Zamarrón Orrantia · A01782739

## 1. Problema y propuesta de solución

[PENDIENTE: Leo, L14]

## 2. Diseño de los agentes

### 2.1 Tipos de agentes

| Agente | Clase de Mesa | ¿Decide? | Qué representa |
|---|---|---|---|
| Coche (`Car`) | `CellAgent` | Sí | Un vehículo que sale de una esquina de la ciudad y va a un destino |
| Controlador de cruce (`IntersectionController`) | `Agent` | Sí | Lo que decide los semáforos de un cruce, o sea, qué eje tiene el paso |
| Semáforo (`TrafficLight`) | `FixedAgent` | No | Una celda con semáforo; solo muestra el color que le pone su controlador |
| Calle, edificio y destino (`Road`, `Obstacle`, `Destination`) | `FixedAgent` | No | El ambiente: por dónde se puede circular y en qué sentido |

Los que toman decisiones son los coches y los 12 controladores (uno por cruce). Los 48 semáforos del mapa se juntan en 24 grupos: los semáforos pegados que van en el mismo sentido, como los dos carriles de una calle, controlan la misma entrada al cruce y siempre tienen el mismo color.

### 2.2 Agente coche

| Aspecto | Descripción |
|---|---|
| Objetivo | Llegar a su destino lo más rápido posible, sin chocar y respetando las reglas de tránsito |
| Percepción | La siguiente celda de su ruta y si está ocupada; el semáforo de enfrente y el de la celda donde está; si la siguiente celda es un cruce y si la de después del cruce está ocupada; si el carril de al lado está libre. Para planear usa el mapa de calles y dónde hay coches en ese momento, como un GPS con tráfico en vivo |
| Capacidad efectora | Avanzar una celda, dar vuelta, cambiarse de carril en diagonal, detenerse, recalcular su ruta y entrar a su destino (ahí sale de la simulación) |
| Proactividad | Al aparecer planea su ruta con A*. Si lleva varios steps parado detrás de otro coche, busca un carril libre o una ruta por calles menos llenas |
| Reactividad | Frena si tiene un coche parado enfrente, si el semáforo está en rojo o en amarillo, o si se va a quedar atorado a la mitad de un cruce |
| Habilidad social | Se coordina con los demás coches sin mandarse mensajes: si el de enfrente todavía no decide en ese step, espera a ver qué hace (activación con "posponer"), y no se mete a un cruce si con eso bloquea a otros |
| Arquitectura | Híbrida: una parte deliberativa (planear la ruta con A*) y capas reactivas en subsunción (sección 3) |
| Métricas de desempeño | Steps que tarda su viaje, steps que pasa detenido, cambios de carril y veces que recalcula su ruta |

**Cómo planea su ruta.** La ciudad es un grafo dirigido: cada celda de calle es un nodo y cada movimiento permitido es una flecha que solo va en el sentido de la calle. Avanzar o dar vuelta cuesta 1, cambiarse de carril cuesta 1.5 (para que prefiera seguir derecho) y entrar al destino cuesta 1. El coche busca la ruta más barata con A*, y usa la distancia Manhattan para estimar cuánto le falta. Cuando planea, cada celda donde hay otro coche cuesta 4 más, así que prefiere las calles vacías.

### 2.3 Agente controlador de cruce

| Aspecto | Descripción |
|---|---|
| Objetivo | Dar el paso de forma segura, sin que dos ejes estén en verde al mismo tiempo, y que los coches esperen lo menos posible |
| Percepción | Cuántos coches hay formados en la fila de cada entrada: la celda del semáforo y hasta 5 celdas hacia atrás en cada carril |
| Capacidad efectora | Cambiar el color de los semáforos de su cruce: verde, amarillo o rojo |
| Proactividad | Deja el verde más tiempo si nadie espera del otro lado, y lo corta antes si su fila ya se vació y del otro lado hay coches |
| Reactividad | Cambia de fase cuando se acaba el tiempo de verde o cuando cambia cuántos coches esperan |
| Habilidad social | Coordina los semáforos de su cruce: los separa en dos fases por eje (horizontal y vertical) y solo una puede estar en verde o en amarillo |
| Métricas de desempeño | Cuánto esperan en promedio los coches que pasan por su cruce |

**Reglas del controlador.** Empieza en verde la fase que tiene los semáforos `s`, como viene en el mapa. El amarillo siempre dura 2 steps. Con semáforos fijos, el verde dura lo que dice `mapDictionary.json`: 7 steps para `s` y 15 para `S`. Con semáforos inteligentes:

- si nadie espera del otro lado, el verde se queda aunque ya se le haya acabado el tiempo;
- si del otro lado hay coches, el verde nunca dura más que el tiempo del diccionario, para que nadie se quede sin turno;
- si su fila se vació y del otro lado hay coches, corta el verde antes, pero después de al menos 3 steps.

### 2.4 Cómo interactúan en cada step

1. Primero actúan los 12 controladores, así los coches ya ven el color nuevo de los semáforos.
2. Luego actúan los coches en orden al azar. Si a un coche lo bloquea otro que todavía no actúa, se espera y vuelve a intentar cuando el otro ya se movió. Así una fila completa avanza en el mismo step y no a saltos. Si varios coches se esperan entre ellos en círculo, todos actúan con lo que ven y el step no se traba.
3. Cada 10 steps aparece un coche en cada esquina libre, con un destino al azar. Si no hay ninguna esquina libre, la simulación se detiene.

## 3. Arquitectura de subsunción del coche

```mermaid
flowchart TB
    P["Percepción"] --> L0
    L0["0 · Llegar · ¿la siguiente celda es mi destino y está libre? → entrar y salir de la simulación"] -->|no aplica| L1
    L1["1 · Semáforo · ¿el de enfrente no está en verde? ¿estoy en uno en rojo? → detenerse"] -->|no aplica| L2
    L2["2 · Fluidez · ¿un coche detenido me bloquea? → rebasar o tomar otra ruta, solo si es seguro"] -->|no aplica| L3
    L3["3 · Evitar choque · ¿la siguiente celda está ocupada? → frenar"] -->|no aplica| L4
    L4["4 · No bloquear el cruce · ¿la siguiente es un cruce y la de después está ocupada? → esperar"] -->|no aplica| L5
    L5["5 · Navegar · avanzar a la siguiente celda de la ruta A*"]
```

En cada step el coche revisa sus capas de arriba hacia abajo y hace la primera cuya condición se cumple:

| Capa | Condición | Acción |
|---|---|---|
| 0 · Llegar | La siguiente celda es su destino y está libre | Entra al destino y sale de la simulación |
| 1 · Semáforo | El semáforo de enfrente no está en verde, o el coche está sobre un semáforo en rojo | Se detiene. De un semáforo sale con verde o amarillo, nunca con rojo |
| 2 · Fluidez | Un coche parado le estorba | Si lleva 1 step o más esperando, busca cambiarse de carril (la celda de al lado y la diagonal tienen que estar libres). Si lleva 4 o más, recalcula su ruta evitando el tráfico y avanza si la ruta nueva sale por otra celda libre |
| 3 · Evitar choque | La siguiente celda está ocupada | Frena |
| 4 · No bloquear el cruce | La siguiente celda es un cruce y la de después está ocupada | Espera fuera del cruce |
| 5 · Navegar | No aplica ninguna de las anteriores | Avanza a la siguiente celda de su ruta |

Las capas de seguridad (semáforo, choque y cruce) le ganan a la de navegar. La capa de fluidez **suprime** el freno de la capa de choque, pero solo cuando encuentra un movimiento seguro: un carril libre o una ruta alterna libre, sin semáforo en rojo y sin meterse a un cruce del que no va a poder salir. Eso es lo que la hace subsunción y no solo una lista de reglas: el comportamiento más listo (rebasar) se pone encima de los básicos sin romperlos.

Las reglas del reto se revisan con pruebas automáticas (`Backend/tests/test_car_rules.py`). Se corren 400 steps con 3 semillas distintas, con tráfico normal y con tráfico pesado, y después de cada step se checa que:

- nunca haya dos coches en la misma celda;
- todo movimiento sea una flecha del grafo, o sea, en el sentido de la calle;
- ningún coche entre a un semáforo que no esté en verde;
- ningún coche salga de un semáforo en rojo.

## 4. Características del ambiente

[PENDIENTE: Leo, L14]

## 5. Implementación

### 5.1 Modelo en Mesa

[PENDIENTE: Leo, L14]

### 5.2 Servidor

El servidor (`Backend/city_server.py`, Flask, puerto 8585) une el modelo de Mesa con la visualización. Sigue el contrato que escribimos en `docs/api.md`:

| Ruta | Qué hace |
|---|---|
| `POST /init` | Crea el modelo con la semilla, cada cuántos steps aparecen coches, semáforos fijos o inteligentes, si las rutas evitan el tráfico y un tope opcional de steps. Si un parámetro no sirve, responde 400 |
| `GET /getCity` | Manda una sola vez lo fijo de la ciudad: calles con su sentido, semáforos, edificios, destinos, esquinas y grupos de semáforos |
| `GET /update` | Avanza un step (si la simulación sigue corriendo) y regresa los coches, el color de cada grupo de semáforos y las métricas |
| `POST /config` | Cambia cada cuántos steps aparecen coches sin reiniciar la simulación. Si el valor no sirve, responde 400 |
| `GET /getCars`, `/getLights` y `/getStats` | Lo mismo, pero sin avanzar el modelo |

Si se llama cualquier ruta antes de `/init`, responde 409. Un candado (`Lock`) evita que dos peticiones muevan el modelo al mismo tiempo, y CORS solo deja entrar a la página de la visualización. El servidor tiene sus propias pruebas (`Backend/tests/test_server.py`) que revisan cada punto del contrato.

### 5.3 Visualización en WebGL

La visualización (`Frontend/`, TypeScript con Vite y las clases del curso) dibuja la ciudad en 3D y anima lo que manda el servidor:

- **Iluminación:** un solo shader con el modelo de Phong: luz ambiente, una luz direccional que hace de luna, una luz puntual por cada grupo de semáforos (24, con espacio para 32) y una niebla ligera. En los edificios el shader dibuja ventanas, y algunas están prendidas.
- **Fondo:** un fondo de mar inspirado en Fondo de Bikini: agua turquesa con flores y burbujas animadas con CSS detrás del canvas, que se limpia transparente. La niebla usa el mismo color del agua, así las orillas de la ciudad se pierden en el fondo, y los dos se oscurecen con el control de noche.
- **Modelos:** el coche, la rueda y el semáforo son los OBJ del curso. Cada parte del modelo se marca en el canal alfa de su color, usando el color `Kd` de su material, para que el shader sepa qué es: la carrocería se pinta del color de cada coche, los faros y calaveras brillan más de noche, y en el semáforo solo se prende la lámpara del estado actual.
- **Ciudad:** las calles con sus marcas, las banquetas, los destinos y los edificios se arman a partir de `/getCity` y se juntan en dos mallas. Así toda la parte fija de la ciudad se dibuja con 2 llamadas a WebGL en vez de más de mil.
- **Coches con matrices:** el servidor solo dice en qué celda está cada coche, así que entre un step y otro el coche se desliza de la celda anterior a la nueva. La carrocería se coloca con `T(posición) · Ry(rumbo) · S(0.085)`; con esa escala el coche mide 0.8 de una celda. Las ruedas cuelgan de la carrocería con una jerarquía de matrices: `rueda = carrocería · T(posición de la rueda) · Ry(dirección) · Ry(90°) · Rx(giro) · S(rueda)`. El giro crece con la distancia recorrida entre el radio (`s = r·θ`), y solo las ruedas de adelante voltean en las vueltas.
- **Semáforos:** un modelo por grupo, colocado con `T(origen) · Ry(giro) · S(0.5)` para que las lámparas miren a los coches que llegan. Cada grupo tiene una luz puntual del color de su estado, que ilumina la calle y las fachadas de alrededor.
- **Dos ciclos separados:** el dibujo corre a unos 60 cuadros por segundo y la simulación le pide un step al servidor cada cierto tiempo (400 ms por default), así la animación no se traba esperando al servidor.
- **Paneles:** «Datos» muestra el estado, el step, los coches en la calle y los que ya llegaron, y deja cambiar en vivo la velocidad y cada cuántos steps aparecen coches. El cambio de los coches se manda al servidor con `POST /config` y el modelo lo usa desde el siguiente step, sin reiniciar. «Controles» deja pausar, elegir el tipo de semáforos y la semilla, y ajustar la noche y las luces. La cámara se mueve con el mouse.

## 6. Resultados del experimento

[PENDIENTE: Leo, L15]

## 7. Conclusiones

[PENDIENTE: conclusiones de Leo (L15), de Gonzalo (G15) y conclusión conjunta]
