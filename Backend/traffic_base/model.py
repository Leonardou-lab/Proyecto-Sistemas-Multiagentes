import datetime
import json
import os
import threading

import requests
from mesa import Model
from mesa.discrete_space import OrthogonalMooreGrid
from mesa.datacollection import DataCollector
from .agent import *
from pathlib import Path

import networkx as nx

from .city_map import DIRECTION_VECTORS, Coord, build_road_graph, crossing_cells, intersections, light_groups, load_layout

#los archivos de la ciudad se buscan desde este archivo, asi funciona aunque se corra desde otra carpeta
CITY_FILES = Path(__file__).resolve().parent.parent / "city_files"
DEFAULT_MAP = CITY_FILES / "2025_base.txt"
DEFAULT_DICTIONARY = CITY_FILES / "mapDictionary.json"
APPROACH_LENGTH = 5
TRAFFIC_PENALTY = 4
#datos del contest site del profe, la direccion se puede cambiar con la variable CONTEST_URL
CONTEST_URL = os.environ.get("CONTEST_URL", "http://10.49.12.26:5000/api/")
CONTEST_CLASSROOM = 301
CONTEST_TEAM = "Equipo 1"
CONTEST_TIMEOUT_SECONDS = 10


#script del profe para el contest site, manda los datos reales de la simulacion,
#primero valida el intento y si pasa lo guarda, si el servidor no contesta solo avisa y la simulacion sigue
def send_attempt(stats, url=CONTEST_URL):
    data = {
        "year": datetime.date.today().year,
        "classroom": CONTEST_CLASSROOM,
        "name": CONTEST_TEAM,
        "current_cars": stats["active"],
        "total_arrived": stats["arrived"],
        "total_spawned": stats["spawned"],
    }
    headers = {"Content-Type": "application/json"}
    print(f"Intento para el contest site: {data}")
    for endpoint in ("validate_attempt", "attempt"):
        try:
            response = requests.post(url + endpoint, data=json.dumps(data), headers=headers, timeout=CONTEST_TIMEOUT_SECONDS)
        except requests.RequestException as error:
            print(f"No se pudo conectar con el contest site en {url}: {error}")
            return False
        print(endpoint, "successful" if response.status_code == 200 else "failed", "Status code:", response.status_code)
        print("Response:", response.text)
        if response.status_code != 200:
            return False
    return True


class Navigator:
    def __init__(self, graph, model):
        self.graph = graph
        self.model = model

    @staticmethod
    def _manhattan(a, b):
        return abs(a[0] - b[0]) + abs(a[1] - b[1])

    #busca la ruta mas barata con a*, la distancia manhattan le dice que tan lejos queda la meta
    #con avoid_traffic cada celda ocupada cuesta 4 mas, asi la ruta prefiere calles vacias
    #regresa none si no se puede llegar
    def route(self, start, goal, avoid_traffic=False):
        if avoid_traffic:
            occupancy = self.model.occupancy

            def weight(_u, v, data):
                return data["weight"] + (TRAFFIC_PENALTY if v in occupancy else 0)
        else:
            weight = "weight"
        try:
            return nx.astar_path(self.graph, start, goal, heuristic=self._manhattan, weight=weight)
        except (nx.NetworkXNoPath, nx.NodeNotFound):
            return None

    def lane_change_options(self, cell):
        options = []
        for _, target, data in self.graph.out_edges(cell, data=True):
            if data["kind"] == "lane_change":
                dx, dy = DIRECTION_VECTORS[self.graph.nodes[cell]["direction"]]
                options.append(((target[0] - dx, target[1] - dy), target))
        return options


class CityModel(Model):
    """
    Creates a model based on a city map.

    Args:
        N: Number of agents in the simulation
        seed: Random seed for the model
    """

    #este parametro ya no se usa porque los coches van a salir de las esquinas, se queda para no romper el servidor
    def __init__(self, N=None, seed=42, spawn_interval=10, smart_lights=True, traffic_aware_routing=True, max_steps=None,
                 report_attempt=False):

        #en esta version de mesa seed ya esta deprecado, rng recibe la misma semilla
        super().__init__(rng=seed)

        # Load the map dictionary. The dictionary maps the characters in the map file to the corresponding agent.
       
        self.layout = load_layout(DEFAULT_MAP, DEFAULT_DICTIONARY)

        self.num_agents = N
        self.traffic_lights = []
        #el semaforo de cada celda, para encontrarlo sin recorrer la lista
        self.lights_by_cell: dict[Coord, TrafficLight] = {}
        #grupos de semaforos y el controlador de cada cruce
        self.groups: list[LightGroup] = []
        self.controllers: list[IntersectionController] = []
        self.smart_lights = smart_lights
        self.traffic_aware_routing = traffic_aware_routing
        self.max_steps = max_steps

        self.width = self.layout.width
        self.height = self.layout.height

        self.grid = OrthogonalMooreGrid(
            [self.width, self.height], capacity=100, torus=False, random=self.random
        )

        self._create_environment()
        self._create_traffic_lights()

        #el grafo de las calles, con el los coches van a buscar su ruta
        self.graph = build_road_graph(self.layout)
        #las celdas de cruce, ahi un coche no se debe quedar parado
        self.crossings = crossing_cells(self.graph)
        self.navigator = Navigator(self.graph, self)
        #que coche esta en cada celda, asi saber si una celda esta ocupada es inmediato y no hay que revisar los agentes de todo el grid
        self.occupancy: dict[Coord, Car] = {}
        self.spawn_interval = spawn_interval
        self.destinations = sorted(self.layout.destinations)
        self.spawned = 0
        self.arrived = 0
        self.trip_steps = []
        self.trip_waits = []
        self.stop_reason = None
        #solo el servidor lo prende, asi las pruebas y el experimento no mandan nada
        self.report_attempt = report_attempt
        self.attempt_sent = False
        self.attempt_thread = None

        self.running = True
        self.spawn_cars()
        #guarda una fila por step con estos datos, de ahi salen las graficas del informe
        self.datacollector = DataCollector(model_reporters={
            "Activos": lambda m: len(m.occupancy),
            "Llegaron": lambda m: m.arrived,
            "Esperando": lambda m: m.cars_waiting(),
            "ViajePromedio": lambda m: m.average(m.trip_steps),
        })
        self.datacollector.collect(self)

    #un agente fijo por celda, las calles con su direccion, los edificios y los destinos
    def _create_environment(self):
        layout = self.layout
        for coord, direction in layout.roads.items():
            #en las celdas con semaforo no va calle, ahi va el semaforo
            if coord not in layout.lights:
                Road(self, self.grid[coord], direction)
        for coord in layout.obstacles:
            Obstacle(self, self.grid[coord])
        for coord in layout.destinations:
            Destination(self, self.grid[coord])

    #los semaforos pegados del mismo sentido forman un grupo, y los grupos cercanos forman un cruce
    def _create_traffic_lights(self):
        layout = self.layout
        cell_groups = light_groups(layout)
        for group_id, cells in enumerate(cell_groups):
            lights = []
            for coord in cells:
                light = TrafficLight(self, self.grid[coord], layout.roads[coord], layout.lights[coord], group_id)
                lights.append(light)
                self.traffic_lights.append(light)
                self.lights_by_cell[coord] = light
            #el verde dura lo del diccionario, la s 7 steps y la S 15
            green_steps = max(layout.light_times[layout.lights[coord]] for coord in cells)
            self.groups.append(LightGroup(group_id, lights, green_steps, self._approach(cells)))
        #un controlador por cruce
        for members in intersections(cell_groups):
            self.controllers.append(IntersectionController(self, [self.groups[i] for i in members], self.smart_lights))

    #la fila de un grupo son sus semaforos y hasta 5 celdas atras en cada carril,
    #se corta si la calle cambia de sentido o si llega a otro semaforo
    def _approach(self, cells):
        approach = list(cells)
        for cell in cells:
            direction = self.layout.roads[cell]
            dx, dy = DIRECTION_VECTORS[direction]
            current = cell
            for _ in range(APPROACH_LENGTH):
                current = (current[0] - dx, current[1] - dy)
                if self.layout.roads.get(current) != direction or current in self.layout.lights:
                    break
                approach.append(current)
        return approach

    def car_at(self, coord):
        return self.occupancy.get(coord)

    def light_at(self, coord):
        return self.lights_by_cell.get(coord)

    @property
    def cars(self):
        return list(self.occupancy.values())

    def move_car(self, car, old, new):
        if new in self.occupancy:
            raise RuntimeError(f"Choque: el coche {car.unique_id} quiso entrar a {new}, que está ocupada")
        del self.occupancy[old]
        self.occupancy[new] = car

    def register_arrival(self, car):
        self.occupancy.pop(car.position, None)
        self.arrived += 1
        self.trip_steps.append(car.age)
        self.trip_waits.append(car.waiting_steps)

    #pone un coche en cada esquina libre con un destino al azar, regresa cuantos puso
    def spawn_cars(self):
        added = 0
        for corner in self.layout.spawn_points:
            if corner in self.occupancy:
                continue
            destination = self.random.choice(self.destinations)
            car = Car(self, self.grid[corner], destination)
            if not car.path:
                car.remove()
                continue
            self.occupancy[corner] = car
            self.spawned += 1
            added += 1
        if added == 0:
            self.running = False
            self.stop_reason = "Ya no se pueden agregar coches: las cuatro esquinas están ocupadas"
        return added

    def step(self):
        """Advance the model by one step."""
        #primero cambian los semaforos, asi los coches ya ven el color nuevo en este step
        for controller in self.controllers:
            controller.step()
        #despues se mueven los coches, en orden al azar
        cars = self.cars
        self.random.shuffle(cars)
        for car in cars:
            car.acted = False
        #si el coche de enfrente todavia no actua, este se pospone para ver si el otro se movio,
        #y si ya nadie avanza porque se esperan entre ellos, todos actuan con lo que ven
        pending = cars
        while pending:
            deferred = [car for car in pending if not car.step()]
            if len(deferred) == len(pending):
                for car in deferred:
                    car.step(final=True)
                break
            pending = deferred
        if self.steps % self.spawn_interval == 0:
            self.spawn_cars()
        if self.max_steps is not None and self.steps >= self.max_steps:
            self.running = False
            self.stop_reason = self.stop_reason or f"Se alcanzó el tope de {self.max_steps} steps"
        self.datacollector.collect(self)
        #al detenerse se manda el intento al contest site una sola vez, en otro hilo para que la pagina no espere la respuesta
        if not self.running and self.report_attempt and not self.attempt_sent:
            self.attempt_sent = True
            self.attempt_thread = threading.Thread(target=send_attempt, args=(self.stats(),), daemon=True)
            self.attempt_thread.start()

    @staticmethod
    def average(values):
        return round(sum(values) / len(values), 2) if values else 0.0

    def cars_waiting(self):
        return sum(1 for car in self.occupancy.values() if car.state != CarState.DRIVING)

    def stats(self):
        cars = self.cars
        return {
            "step": self.steps,
            "running": self.running,
            "stopReason": self.stop_reason,
            "spawned": self.spawned,
            "arrived": self.arrived,
            "active": len(cars),
            "waiting": self.cars_waiting(),
            "averageTripSteps": self.average(self.trip_steps),
            "averageWaitSteps": self.average(self.trip_waits),
            "laneChanges": sum(car.lane_changes for car in cars),
            "reroutes": sum(car.reroutes for car in cars),
            "smartLights": self.smart_lights,
        }
