from dataclasses import dataclass
from enum import Enum

from mesa import Agent
from mesa.discrete_space import CellAgent, FixedAgent

from .city_map import Coord

# steps que dura el amarillo
YELLOW_STEPS = 2
# lo minimo que dura un verde antes de poder cortarlo
MIN_GREEN_STEPS = 3

class Car(CellAgent):
    """
    Agent that moves randomly.
    """
    def __init__(self, model, cell, destination):
        """
        Creates a new random agent.
        Args:
            model: Model reference for the agent
            cell: The initial position of the agent
        """
        super().__init__(model)
        self.cell = cell
        self.destination = destination
        self.path = []
        self.age = 0
        self.plan_route(avoid_traffic=True)

    @property
    def position(self):
        return self.cell.coordinate

    def plan_route(self, avoid_traffic=False):
        path = self.model.navigator.route(self.position, self.destination, avoid_traffic)
        if path is None:
            return False
        self.path = path[1:]
        return True

    def step(self):
        """ 
        Determines the new direction it will take, and then moves
        """
        #por ahora solo avanza si la siguiente celda esta libre, los semaforos y los cruces llegan en g06
        self.age += 1
        if self.path and self.model.car_at(self.path[0]) is None:
            self._advance(self.path[0])

    def _advance(self, coord):
        self._move_to(coord)
        self.path.pop(0)
        if coord == self.destination:
            self.model.register_arrival(self)
            self.remove()

    def _move_to(self, coord):
        self.model.move_car(self, self.position, coord)
        self.cell = self.model.grid[coord]

class LightState(str, Enum):
    """Colores del semaforo. Hereda de str para poder mandarlo directo en el JSON."""
    GREEN = "green"
    YELLOW = "yellow"
    RED = "red"

class TrafficLight(FixedAgent):
    """
    Semaforo de una celda. No decide su color, se lo pone el controlador del cruce.
    """
    def __init__(self, model, cell, direction: str, symbol: str, group_id: int):
        """
        Args:
            model: Model reference for the agent
            cell: The initial position of the agent
            direction: sentido de la calle (Up, Down, Left o Right)
            symbol: "s" o "S", como viene en el mapa
            group_id: grupo al que pertenece
        """
        super().__init__(model)
        self.cell = cell
        self.direction = direction
        self.symbol = symbol
        self.group_id = group_id
        self.state = LightState.RED

@dataclass
class LightGroup:
    """
    Semaforos pegados que controlan la misma entrada al cruce (por ejemplo los dos
    carriles de "SS"). Siempre tienen el mismo color.
    """
    group_id: int
    lights: list[TrafficLight]
    green_steps: int    # lo que dura el verde, s = 7 y S = 15
    approach: list[Coord]    # celdas donde se hace la fila

    @property
    def direction(self) -> str:
        return self.lights[0].direction

    @property
    def state(self) -> LightState:
        return self.lights[0].state

    def set_state(self, state: LightState) -> None:
        for light in self.lights:
            light.state = state

class IntersectionController(Agent):
    """
    Controla los semaforos de un cruce. Los separa en dos fases: horizontal
    (Left y Right) y vertical (Up y Down). Solo una puede estar en verde o
    amarillo, la otra siempre esta en rojo. Si es inteligente, el verde depende
    de los coches que estan esperando.
    """
    def __init__(self, model, groups: list[LightGroup], smart: bool):
        super().__init__(model)
        self.groups = groups
        self.smart = smart
        self.phases = self._build_phases(groups)
        self.current = self._initial_phase()    # la fase que esta abierta
        self.yellow = False
        self.timer = 0                          # steps desde el ultimo cambio
        self._apply()

    @staticmethod
    def _build_phases(groups: list[LightGroup]) -> list[list[LightGroup]]:
        horizontal = [group for group in groups if group.direction in ("Left", "Right")]
        vertical = [group for group in groups if group.direction in ("Up", "Down")]
        # si el cruce solo tiene un eje queda una sola fase
        return [phase for phase in (horizontal, vertical) if phase]

    def _initial_phase(self) -> int:
        # en el mapa la s empieza en verde y la S en rojo
        for index, phase in enumerate(self.phases):
            if any(light.symbol == "s" for group in phase for light in group.lights):
                return index
        return 0

    def _green_steps(self) -> int:
        return max(group.green_steps for group in self.phases[self.current])

    def _next_phase(self) -> int:
        return (self.current + 1) % len(self.phases)

    def demand(self, phase_index: int) -> int:
        # cuantos coches hay formados en esa fase
        return sum(
            1
            for group in self.phases[phase_index]
            for cell in group.approach
            if self.model.car_at(cell) is not None
        )

    def _should_end_green(self) -> bool:
        """
        Fijo: el verde dura lo del diccionario.
        Inteligente:
        - si nadie espera del otro lado se queda en verde
        - si el otro lado espera, no pasa del tiempo del diccionario
        - si ya no hay coches de este lado y del otro si, corta antes (minimo MIN_GREEN_STEPS)
        """
        green_over = self.timer >= self._green_steps()
        if not self.smart or len(self.phases) == 1:
            return green_over
        if self.demand(self._next_phase()) == 0:
            return False
        if green_over:
            return True
        return self.timer >= MIN_GREEN_STEPS and self.demand(self.current) == 0

    def _apply(self) -> None:
        """La fase actual va en verde o amarillo y todas las demas en rojo."""
        for index, phase in enumerate(self.phases):
            if index != self.current:
                state = LightState.RED
            elif self.yellow:
                state = LightState.YELLOW
            else:
                state = LightState.GREEN
            for group in phase:
                group.set_state(state)

    def step(self) -> None:
        self.timer += 1
        if self.yellow:
            # termino el amarillo, le toca a la otra fase
            if self.timer >= YELLOW_STEPS:
                self.yellow = False
                self.current = self._next_phase()
                self.timer = 0
        elif self._should_end_green():
            # termino el verde, pasa a amarillo
            self.yellow = True
            self.timer = 0
        self._apply()

class Destination(FixedAgent):
    """
    Destination agent. Where each car should go.
    """
    def __init__(self, model, cell):
        """
        Creates a new destination agent
        Args:
            model: Model reference for the agent
            cell: The initial position of the agent
        """
        super().__init__(model)
        self.cell = cell

class Obstacle(FixedAgent):
    """
    Obstacle agent. Just to add obstacles to the grid.
    """
    def __init__(self, model, cell):
        """
        Creates a new obstacle.
        
        Args:
            model: Model reference for the agent
            cell: The initial position of the agent
        """
        super().__init__(model)
        self.cell = cell

class Road(FixedAgent):
    """
    Road agent. Determines where the cars can move, and in which direction.
    """
    def __init__(self, model, cell, direction= "Left"):
        """
        Creates a new road.
        Args:
            model: Model reference for the agent
            cell: The initial position of the agent
        """
        super().__init__(model)
        self.cell = cell
        self.direction = direction
