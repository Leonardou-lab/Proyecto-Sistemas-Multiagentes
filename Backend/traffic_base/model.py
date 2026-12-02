from mesa import Model
from mesa.discrete_space import OrthogonalMooreGrid
from .agent import *
from pathlib import Path

from .city_map import Coord, build_road_graph, crossing_cells, load_layout

#los archivos de la ciudad se buscan desde este archivo, asi funciona aunque se corra desde otra carpeta
CITY_FILES = Path(__file__).resolve().parent.parent / "city_files"
DEFAULT_MAP = CITY_FILES / "2025_base.txt"
DEFAULT_DICTIONARY = CITY_FILES / "mapDictionary.json"


class CityModel(Model):
    """
    Creates a model based on a city map.

    Args:
        N: Number of agents in the simulation
        seed: Random seed for the model
    """

    #este parametro ya no se usa porque los coches van a salir de las esquinas, se queda para no romper el servidor
    def __init__(self, N=None, seed=42):

        #en esta version de mesa seed ya esta deprecado, rng recibe la misma semilla
        super().__init__(rng=seed)

        # Load the map dictionary. The dictionary maps the characters in the map file to the corresponding agent.
       
        self.layout = load_layout(DEFAULT_MAP, DEFAULT_DICTIONARY)

        self.num_agents = N
        self.traffic_lights = []
        #el semaforo de cada celda, para encontrarlo sin recorrer la lista
        self.lights_by_cell: dict[Coord, Traffic_Light] = {}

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
        #que coche esta en cada celda, asi saber si una celda esta ocupada es inmediato y no hay que revisar los agentes de todo el grid
        self.occupancy: dict[Coord, Car] = {}

        self.running = True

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

    #un semaforo por celda, gonzalo los agrupa por cruce en g05
    def _create_traffic_lights(self):
        layout = self.layout
        for coord, symbol in layout.lights.items():
            #la s minuscula empieza en verde y la mayuscula en rojo, cada uno cambia con su tiempo del diccionario
            light = Traffic_Light(self, self.grid[coord], symbol == "s", layout.light_times[symbol])
            self.traffic_lights.append(light)
            self.lights_by_cell[coord] = light

    def car_at(self, coord):
        return self.occupancy.get(coord)

    def light_at(self, coord):
        return self.lights_by_cell.get(coord)

    def step(self):
        """Advance the model by one step."""
        self.agents.shuffle_do("step")
