# Movilidad urbana: simulación multiagentes del tráfico

TC2008B · Modelación de sistemas multiagentes con gráficas computacionales

Equipo: Leonardo André Flores Mendoza · A01787221 y Gonzalo Zamarrón Orrantia · A01782739

## 1. Problema y propuesta de solución

En las ciudades de México el tráfico es un problema de todos los días: se pierde tiempo en filas, se gasta más gasolina y se contamina más. Buena parte de esa espera pasa en los cruces, con semáforos de tiempo fijo que le dan el verde a una calle aunque nadie esté pasando por ella, y con coches que siguen la ruta más corta aunque vaya llena.

De las estrategias que propone el reto escogimos dos y las juntamos:

- **Semáforos que se coordinan.** Cada cruce tiene un agente controlador que cuenta los coches formados en cada entrada y decide cuánto dura el verde de cada eje.
- **Rutas menos congestionadas.** Cada coche planea su ruta con A* y, si se queda atorado, la recalcula evitando las calles donde hay coches, aunque no sea la más corta.

Lo resolvimos como un sistema multiagentes porque el tráfico es justo eso: muchos agentes que deciden solos con lo que ven a su alrededor. Las filas y los embotellamientos no los decide nadie; salen de cómo interactúan los coches y los semáforos. Mesa simula a los agentes, un servidor en Flask manda el estado de la ciudad y una visualización en WebGL la dibuja en 3D.

Para saber si la propuesta sirve, comparamos semáforos fijos contra inteligentes con cuatro niveles de tráfico (sección 6). Con los inteligentes, la espera promedio de cada coche baja entre 47 y 86 %, según qué tan cargada esté la ciudad.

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

**Figura 1.** Capas de subsunción del coche. En cada step se revisan de arriba hacia abajo y actúa la primera que aplica; las de seguridad le ganan a la de navegar.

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

### 4.1 La ciudad

La ciudad sale de dos archivos que da el reto: `2025_base.txt`, un mapa de texto de 36 columnas por 35 renglones donde cada carácter es una celda, y `mapDictionary.json`, que dice qué significa cada carácter. En total son 1260 celdas:

| Símbolo | Qué es | Celdas |
|---|---|---|
| `>` `<` `^` `v` | Calle y su sentido: derecha, izquierda, arriba o abajo | 772 |
| `S` y `s` | Semáforo; su verde dura 15 o 7 steps | 48 |
| `#` | Edificio | 414 |
| `D` | Destino | 26 |

El mapa no dice hacia dónde ve cada semáforo; lo sacamos de las calles que tiene alrededor. Los coches aparecen en las 4 esquinas del mapa, que son calles, y cada uno va a uno de los 26 destinos. Los 48 semáforos forman 24 grupos y 12 cruces (sección 2.1).

### 4.2 Propiedades del ambiente

Con las propiedades que vimos en clase, el ambiente de la simulación es:

| Propiedad | Nuestro ambiente | Por qué |
|---|---|---|
| Observable | Parcialmente observable | Cada coche solo ve lo que tiene cerca: la siguiente celda, el semáforo de enfrente y los carriles de al lado. Lo único general que conoce es el mapa y dónde hay coches, como un GPS, y eso solo lo usa para planear su ruta; no sabe a dónde van ni qué van a hacer los demás. Cada controlador solo ve las filas de su cruce |
| Determinista o estocástico | Estocástico | El destino de cada coche y el orden en que actúan en cada step salen al azar. Con la misma semilla la simulación se repite igual; por eso el experimento corre 5 semillas y promedia |
| Episódico o secuencial | Secuencial | Lo que un agente hace ahora cambia lo que le pasa después: un coche que se mete a una calle llena se queda en la fila, y un verde largo en un eje hace crecer la fila del otro |
| Estático o dinámico | Dinámico | Mientras un coche decide, los demás coches y los semáforos también cambian; en cada step el ambiente es otro |
| Discreto o continuo | Discreto | Una cuadrícula de celdas, tiempo en steps y pocas acciones posibles: avanzar, dar vuelta, cambiarse de carril o esperar. La animación en 3D se ve continua, pero solo desliza al coche entre dos celdas |
| Un agente o multiagente | Multiagente | Hay coches y controladores. Los coches compiten por las mismas celdas, pero cooperan sin hablarse: se esperan al de enfrente y no bloquean los cruces. Los controladores buscan lo mismo para todos: que se espere poco |
| Conocido o desconocido | Conocido | Las reglas no cambian: el sentido de cada calle, los tiempos de los semáforos y qué movimientos se permiten están en el mapa, y los agentes los conocen desde el inicio |

## 5. Implementación

### 5.1 Modelo en Mesa

El modelo está en `Backend/traffic_base/` y usa Mesa 3.5. La clase principal es `CityModel`, que recibe:

| Parámetro | Por default | Qué hace |
|---|---|---|
| `seed` | 42 | Semilla del azar: con la misma sale la misma simulación |
| `spawn_interval` | 10 | Cada cuántos steps aparecen coches. Se puede cambiar en vivo con `POST /config` |
| `smart_lights` | `True` | Semáforos inteligentes o fijos |
| `traffic_aware_routing` | `True` | Si los coches recalculan su ruta para evitar el tráfico |
| `max_steps` | sin tope | Detiene la simulación en ese step; solo lo usa el experimento |

**Cómo se arma la ciudad.** Al crear el modelo:

1. `load_layout` (`city_map.py`) lee el mapa y el diccionario y los pasa a coordenadas de Mesa.
2. La cuadrícula es un `OrthogonalMooreGrid` de 36 × 35, sin toroide: un coche no puede salir por una orilla y entrar por la otra.
3. En cada celda va un agente fijo (`FixedAgent`): 772 calles, 48 semáforos, 414 edificios y 26 destinos.
4. Los semáforos se juntan en 24 grupos y 12 cruces, y cada cruce recibe su controlador.
5. Con networkx se arma el grafo dirigido de las calles (`build_road_graph`): 846 nodos, que son las 820 celdas por donde se circula y los 26 destinos, y 1553 flechas: 817 para avanzar, 79 para dar vuelta, 622 para cambiarse de carril y 35 para entrar a un destino. Del grafo también salen las 78 celdas de cruce, donde un coche no se debe quedar parado.
6. Aparecen los primeros 4 coches, uno en cada esquina.

**Quién está en cada celda.** El modelo guarda en un diccionario qué coche está en cada celda (`occupancy`). Así, saber si una celda está libre es inmediato y no hay que revisar a todos los agentes de la cuadrícula. Si un coche intentara entrar a una celda ocupada, el modelo lanza un error de choque; las pruebas corren cientos de steps y nunca pasa.

**Cada step** (`CityModel.step`) hace, en orden:

1. Los 12 controladores actualizan sus semáforos.
2. Los coches se revuelven al azar y actúan; el que está esperando a otro se pospone (sección 2.4).
3. Si el step es múltiplo de `spawn_interval`, aparece un coche en cada esquina libre con un destino al azar. Si ya no cabe ningún coche, la simulación se detiene (`running = False`) y guarda el motivo.
4. El `DataCollector` guarda una fila con los datos del step.

**Métricas.** El `DataCollector` guarda en cada step cuántos coches hay en la ciudad (`Activos`), cuántos ya llegaron (`Llegaron`), cuántos están detenidos (`Esperando`) y el promedio de steps que tardó cada viaje (`ViajePromedio`). Cuando un coche llega, el modelo anota cuántos steps duró su viaje y cuántos pasó detenido; con eso, `stats()` le manda al servidor los promedios, los coches que han salido, los cambios de carril y los recálculos de ruta.

**Matrices y mapa de calor.** Aunque los coches usan un grafo, es la misma idea que la matriz de estados finitos de la actividad A3 (el tablero de exploración): ahí `S[i, j]` vale 1 si se puede pasar de la celda `i` a la `j`; aquí cada flecha del grafo es ese 1, y su costo (1 o 1.5) hace el papel de la matriz de distancias. Con `networkx.to_numpy_array` el grafo se vuelve esa matriz, de 846 × 846. Para el experimento también armamos una matriz del tamaño del mapa, de 35 × 36, que suma en cada celda un 1 por cada step que un coche pasó detenido ahí: es el mapa de calor de la sección 6.

El modelo tiene pruebas automáticas en `Backend/tests/` (lectura del mapa, modelo, reglas de los coches, semáforos, métricas, servidor y experimento): 113 en total, y todas pasan.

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

### 6.1 Cómo se hizo

Para medir la propuesta escribimos `Backend/experiments.py`, que corre la simulación sin la visualización y compara semáforos fijos contra inteligentes con cuatro niveles de tráfico: un coche en cada esquina libre cada 10, 5, 3 y 2 steps. Cada combinación se corre con las semillas 1 a 5, 1000 steps cada una (40 corridas en total), y se promedian. En todas, los coches recalculan su ruta para evitar el tráfico; lo único que cambia entre fijos e inteligentes es el controlador de los semáforos.

Las columnas son promedios por corrida: **Llegaron** son los coches que llegaron a su destino; **En la calle al final** son los que seguían en la ciudad en el step 1000; **Viaje** y **Espera** son los steps que tardó en promedio cada coche que llegó y cuántos de esos pasó detenido. En ninguna corrida se llenó la ciudad antes del step 1000.

| Coches cada | Semáforos | Llegaron | En la calle al final | Viaje (steps) | Espera (steps) |
|---|---|---|---|---|---|
| 10 steps | fijos | 379.0 | 24.6 | 55.4 | 9.5 |
| 10 steps | inteligentes | 383.0 | 21.0 | 46.6 | 1.3 |
| 5 steps | fijos | 753.2 | 50.6 | 57.8 | 11.1 |
| 5 steps | inteligentes | 764.8 | 38.4 | 48.2 | 2.6 |
| 3 steps | fijos | 1225.4 | 102.8 | 70.0 | 22.4 |
| 3 steps | inteligentes | 1264.8 | 70.0 | 50.9 | 4.6 |
| 2 steps | fijos | 1687.6 | 143.6 | 77.4 | 29.0 |
| 2 steps | inteligentes | 1817.8 | 125.4 | 62.0 | 15.3 |

**Tabla 1.** Semáforos fijos contra inteligentes: promedio de 5 semillas, 1000 steps por corrida (`docs/resultados.md`).

### 6.2 Espera y viaje

Con semáforos inteligentes la espera baja en todos los niveles de tráfico, y con ella el viaje:

- Con el ritmo del reto, un coche cada 10 steps, la espera baja de 9.5 a 1.3 steps por coche (86 % menos) y el viaje de 55.4 a 46.6 steps (16 % menos).
- Con un coche cada 5 y cada 3 steps, la espera baja 77 % y 79 %, y el viaje 17 % y 27 %.
- Con un coche cada 2 steps la ventaja se reduce: la espera baja 47 %, de 29.0 a 15.3 steps. Con tanto tráfico casi siempre hay coches esperando en los dos ejes, así que el controlador ya no puede alargar el verde y se comporta más parecido a uno fijo.

Además llegan más coches y quedan menos atorados: con un coche cada 2 steps llegan 1817.8 en lugar de 1687.6 (8 % más), y con uno cada 3 steps quedan 70.0 coches en la calle al final en lugar de 102.8.

### 6.3 Dónde se forman las filas

El mapa de calor (Figura 2) junta los coches detenidos de las 5 corridas con un coche cada 3 steps. Con semáforos fijos se forma una fila larga en la calle de hasta arriba, por donde entran los coches de la esquina superior derecha, antes de su primer semáforo, y hay puntos calientes en casi todos los cruces. Con semáforos inteligentes esa fila casi desaparece y los demás puntos se apagan: el controlador le da el verde a la entrada que tiene fila y no a la que está vacía.

![Mapa de calor de dónde se detienen los coches](img/mapa_de_calor.png)

**Figura 2.** Dónde se detienen los coches con semáforos fijos (izquierda) e inteligentes (derecha), con un coche cada 3 steps y la suma de 5 semillas de 1000 steps. Cada celda de calle suma un 1 por cada step que un coche pasó detenido ahí; lo gris no es calle (edificios y destinos).

![Coches detenidos en cada step](img/detenidos_por_step.png)

**Figura 3.** Coches detenidos en cada step con un coche cada 3 steps (semilla 1). Con semáforos fijos (rojo) la cuenta sube y baja con cada cambio de luz; con inteligentes (azul) se queda baja.

La Figura 3 muestra lo mismo en el tiempo: con semáforos fijos hay entre 20 y 60 coches detenidos, con picos que siguen los cambios de los semáforos, y con inteligentes casi siempre menos de 15.

### 6.4 Cuándo se llena la ciudad

Para probar el límite pusimos un coche en cada esquina en cada step. Así la ciudad sí se llena y la simulación se detiene sola, como pide el reto: con semáforos fijos, en promedio en el step 149 (entre el 49 y el 212, según la semilla), y con inteligentes en el step 257 (entre el 110 y el 345). Los semáforos inteligentes aguantan 72 % más antes de saturarse, pero con tanta entrada de coches ninguna regla local alcanza.

### 6.5 El tráfico como sistema

Los resultados se explican con los bucles de retroalimentación del sistema:

- **Bucle de equilibrio de los semáforos:** más fila en una entrada → el controlador le da el verde → baja la fila.
- **Bucle de refuerzo de los embotellamientos:** fila → coches detenidos dentro del cruce → la otra calle no avanza aunque tenga verde → más fila. La regla de no bloquear el cruce corta este bucle.
- **Bucle de equilibrio de las rutas:** fila → los coches recalculan su ruta → se reparten por calles libres → baja la fila.
- **Límite del sistema:** si entran más coches de los que los cruces pueden despachar, los bucles de equilibrio ya no alcanzan y la ciudad se satura (sección 6.4).

## 7. Conclusiones

### 7.1 Conclusión de Leonardo André Flores Mendoza

Mi parte fue la base de la ciudad: leer el mapa, convertirlo en un grafo dirigido para que los coches solo puedan ir en el sentido de las calles, la navegación con A*, que los coches aparezcan en las esquinas y que la simulación se detenga cuando ya no caben, la ciudad en 3D, las métricas y el experimento. Lo que más me sirvió fue representar la ciudad como un grafo: reglas que parecían difíciles, como no ir en sentido contrario o no meterse a un edificio, salieron solas, porque esos movimientos simplemente no existen en el grafo. También entendí que la matriz de estados que hicimos en la actividad del tablero de exploración es lo mismo que ese grafo, escrito de otra forma.

De gráficas aprendí a generar la geometría de la ciudad a partir de los datos del servidor y a juntarla en pocas mallas para que se dibuje rápido. Y del experimento me quedo con que medir cambia la conversación: antes, que los semáforos inteligentes fueran mejores era solo una idea; con 40 corridas y el mapa de calor se ve cuánto mejoran y en qué calles.

### 7.2 Conclusión de Gonzalo Zamarrón Orrantia

Mi parte fue el comportamiento de los agentes y la conexión con la visualización: los controladores de los semáforos, las capas de subsunción del coche, el servidor en Flask y, en WebGL, los coches con sus ruedas, los semáforos y la iluminación. Lo que más aprendí de agentes es que el orden en que actúan importa: con las mismas reglas, si los coches se mueven en cualquier orden, las filas avanzan a saltos; con la activación con «posponer», una fila completa avanza junta. La subsunción me ayudó a agregar comportamientos sin romper los que ya funcionaban: rebasar se montó encima de frenar y de respetar el semáforo, y las pruebas confirman que nunca se pasa un rojo ni hay choques.

De gráficas, lo más interesante fue la jerarquía de matrices: las ruedas heredan la posición y el giro de la carrocería, y cuánto giran sale de la distancia recorrida (s = r·θ). También aprendí que la animación y la simulación tienen que ir en ciclos separados para que el dibujo no se trabe esperando al servidor.

### 7.3 Conclusión conjunta

Cumplimos todos los requisitos del reto: los coches usan el mapa y el diccionario, solo circulan en el sentido de las calles, aparecen cada 10 steps en las esquinas, llegan a su destino y desaparecen, respetan los semáforos y no chocan, y la simulación se detiene cuando ya no caben más coches. Todo se revisa con 113 pruebas automáticas.

La propuesta funciona: con el ritmo del reto, un coche cada 10 steps, los semáforos inteligentes bajan la espera de cada coche de 9.5 a 1.3 steps (86 % menos) y el viaje de 55.4 a 46.6 steps, y con tráfico extremo retrasan la saturación de la ciudad del step 149 al 257 en promedio. Nadie programó que la ciudad fluyera: sale de las reglas locales de cada agente, que es justo la idea de un sistema multiagentes.

Limitaciones y trabajo a futuro:

- Los semáforos no se coordinan entre cruces vecinos. Una ola verde podría bajar todavía más la espera, sobre todo con tráfico pesado, donde la ventaja actual baja a 47 %.
- Los tiempos del controlador se eligieron a mano; se podrían aprender con aprendizaje por refuerzo.
- Todos los coches avanzan una celda por step, sin aceleración ni velocidades distintas, y no hay peatones ni transporte público.
