# Movilidad urbana: simulación multiagentes del tráfico

Proyecto del reto de TC2008B (Modelación de sistemas multiagentes con gráficas computacionales).

Hicimos una ciudad de 36 × 35 celdas llena de coches que son agentes: cada uno planea su ruta, respeta los semáforos, no choca y, si se queda atorado detrás de otro, se cambia de carril o busca otro camino. Los semáforos de cada cruce también son agentes y deciden cuándo cambiar según cuántos coches están esperando. La simulación está hecha en Mesa (Python), un servidor en Flask la comparte y la visualización en WebGL la dibuja en 3D.

## El reto

El reto consiste en proponer una solución al problema de movilidad urbana en México, mediante un enfoque que reduzca la congestión vehicular al simular de manera gráfica el tráfico, representando la salida de un sistema multi agentes.

Imagina una solución que implemente una de las siguientes estrategias de ejemplo:

Controlar y asignar los espacios de estacionamiento disponible en una zona de la ciudad, evitando así que los autos estén dando vueltas para encontrar estacionamiento.
Compartir tu vehículo con otras personas. Aumentando la ocupación de los vehículos, reduciría el número de vehículos en las calles.
Tomar las rutas menos congestionadas. Quizás no más las cortas, pero las rutas con menos tráfico. Más movilidad, menos consumo, menos contaminación.
Que permita a los semáforos coordinar sus tiempos y, así, reducir la congestión de un cruce. O, quizás, indicar en qué momento un vehículo va a cruzar una intersección y que de esta forma, el semáforo puede determinar el momento y duración de la luz verde.

Nosotros juntamos dos de esas ideas: semáforos que alargan o cortan su verde dependiendo de los coches que esperan en el cruce, y coches que prefieren las calles con menos tráfico aunque no sean la ruta más corta.

## Correrlo con Docker

Es la forma más fácil, solo hay que tener Docker abierto (Docker Desktop, OrbStack o el de Linux). Desde la carpeta del repo:

```bash
docker compose up --build
```

La primera vez se tarda unos minutos en bajar todo. Cuando acabe, abre http://localhost:5173 y ya debe verse la ciudad.

Para apagarlo: `Ctrl + C` y luego `docker compose down`. Ojo, los puertos 5173 y 8585 tienen que estar libres.

## Correrlo sin Docker

Necesitas Python 3.12 o más nuevo y Node 22.12 o más nuevo. Se abren dos terminales:

```bash
# terminal 1: el servidor de la simulacion (puerto 8585)
cd Backend
pip install -r requirements.txt
python city_server.py
```

```bash
# terminal 2: la visualizacion (puerto 5173)
cd Frontend
npm install
npm run dev
```

Y luego abres http://localhost:5173.

## Cómo se usa

- **Girar la cámara:** arrastra con el mouse.
- **Moverte por la ciudad:** arrastra con clic derecho (o con Shift).
- **Acercar y alejar:** la rueda del mouse.
- **Panel «Datos»** (arriba a la izquierda): si la simulación está corriendo, en qué step va, cuántos coches hay en la calle y cuántos ya llegaron. Abajo puedes cambiar en vivo, sin reiniciar, la velocidad (steps por segundo) y cada cuántos steps salen coches: entre menos steps, más coches.
- **Panel «Controles»** (arriba a la derecha): la noche y las luces, pausa, semáforos fijos o inteligentes y la semilla. Con «Reiniciar con estos valores» arranca otra vez con lo que pusiste.

## Pruebas y experimento

```bash
cd Backend
python -m unittest discover -s tests -t .
python experiments.py
```

Las pruebas revisan que el mapa se lea bien, el modelo, que los coches respeten las reglas de tránsito, los semáforos, las métricas, el servidor y el experimento.

El experimento compara semáforos fijos contra inteligentes con distintas cantidades de tráfico (se tarda como un minuto). La tabla queda en [docs/resultados.md](docs/resultados.md) y las gráficas, junto con el mapa de calor, en `docs/img/`.

Si lo tienes con Docker, las pruebas se corren así:

```bash
docker compose run --rm backend python -m unittest discover -s tests -t .
```

## Mandar el intento a la competencia

`Backend/send_attempt.py` toma los datos de la simulación que está corriendo en la página y los manda al servidor de la competencia del curso: coches en la calle (`current_cars`), coches que llegaron (`total_arrived`) y coches que han salido (`total_spawned`). Con la página abierta y la simulación corriendo:

```bash
cd Backend
python send_attempt.py --salon 301 --equipo "Nombre del equipo"           # solo valida (validate_attempt)
python send_attempt.py --salon 301 --equipo "Nombre del equipo" --subir   # guarda el intento (attempt)
```

Por omisión lo manda a `http://localhost:5000/api/`. Si el servidor de la competencia está en otra dirección, se cambia con `--api`, por ejemplo `--api http://localhost:3000/api/`. En las Mac el puerto 5000 lo usa AirPlay y contesta 403.

## Qué hay en cada carpeta

| Carpeta o archivo | Qué hay |
|---|---|
| `Backend/traffic_base/` | El modelo de Mesa: la ciudad, los coches y los controladores de los semáforos |
| `Backend/city_server.py` | El servidor Flask que une el modelo con la visualización |
| `Backend/city_files/` | El mapa de la ciudad (`2025_base.txt`) y su diccionario |
| `Backend/experiments.py` | El experimento de semáforos fijos contra inteligentes |
| `Backend/send_attempt.py` | Manda el estado de la simulación al servidor de la competencia |
| `Backend/tests/` | Las pruebas |
| `Frontend/src/` | La visualización en WebGL (TypeScript con Vite) |
| `Frontend/assets/` | Los shaders y los modelos OBJ |
| `docs/` | El informe, los resultados y el video |

## Documentos

- [Informe](docs/informe.md)
- [Resultados del experimento](docs/resultados.md)
- [Video de la simulación](docs/video/simulacion-movilidad-urbana.mp4)

## Equipo

- Leonardo André Flores Mendoza
- Gonzalo Zamarrón Orrantia

## Créditos
Proyecto base: BaseProject de TC2008B (Gilberto Echeverría y Octavio Navarro), licencia MIT.
