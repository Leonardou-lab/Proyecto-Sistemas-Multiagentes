from mesa import Agent
from mesa.discrete_space import CellAgent, FixedAgent

# steps que dura el amarillo
YELLOW_STEPS = 2
# lo minimo que dura un verde antes de poder cortarlo
MIN_GREEN_STEPS = 3
# steps parado detras de otro coche antes de intentar rebasar y antes de buscar otra ruta
LANE_CHANGE_AFTER = 1
REROUTE_AFTER = 4

class CarState:
    DRIVING = "driving"
    WAITING_LIGHT = "waiting_light"
    WAITING_CAR = "waiting_car"
    WAITING_CROSSING = "waiting_crossing"
    ARRIVED = "arrived"

class Perception:
    def __init__(self, position, next_cell, next_is_destination, car_ahead, light_ahead, light_here, next_is_crossing, car_after_crossing):
        self.position = position
        self.next_cell = next_cell
        self.next_is_destination = next_is_destination
        self.car_ahead = car_ahead
        self.light_ahead = light_ahead
        self.light_here = light_here
        self.next_is_crossing = next_is_crossing
        self.car_after_crossing = car_after_crossing

class Car(CellAgent):
    """
    Coche con capas de subsuncion. En cada step revisa las capas en orden y
    hace la primera que aplica: llegar, semaforo, rebasar o buscar otra ruta,
    no chocar, no bloquear el cruce y seguir la ruta.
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
        self.position = cell.coordinate
        self.destination = destination
        self.direction = model.layout.roads.get(cell.coordinate)
        self.path = []
        self.age = 0
        self.state = CarState.DRIVING
        self.waiting_steps = 0      # todos los steps que ha esperado
        self.consecutive_wait = 0   # los que lleva esperando seguidos
        self.acted = False          # si ya actuo en este step
        self.lane_changes = 0
        self.reroutes = 0
        self.plan_route(avoid_traffic=model.traffic_aware_routing)

    def plan_route(self, avoid_traffic=False):
        path = self.model.navigator.route(self.position, self.destination, avoid_traffic)
        if path is None:
            return False
        self.path = path[1:]
        return True

    # junta todo lo que el coche ve en este step
    def perceive(self):
        model = self.model
        next_cell = self.path[0] if self.path else None
        after = self.path[1] if len(self.path) > 1 else None
        is_crossing = next_cell in model.crossings
        return Perception(
            position=self.position,
            next_cell=next_cell,
            next_is_destination=next_cell == self.destination,
            car_ahead=model.car_at(next_cell),
            light_ahead=model.light_at(next_cell),
            light_here=model.light_at(self.position),
            next_is_crossing=is_crossing,
            car_after_crossing=model.car_at(after) if is_crossing else None,
        )

    def step(self, final=False):
        """ 
        Determines the new direction it will take, and then moves
        """
        perception = self.perceive()
        # regresa False si se pospone, final=True lo obliga a actuar
        if not final and self._blocked_by_pending_car(perception):
            return False
        self.acted = True
        self.age += 1
        # revisa las capas en orden y se queda con la primera que actua
        for layer in (
            self._arrive,
            self._obey_traffic_light,
            self._overtake_or_reroute,
            self._avoid_collision,
            self._keep_crossing_clear,
            self._follow_route,
        ):
            if layer(perception):
                break
        return True

    # si el de enfrente (o el de despues del cruce) todavia no se mueve, mejor esperar a ver que hace
    def _blocked_by_pending_car(self, p):
        return any(car is not None and not car.acted for car in (p.car_ahead, p.car_after_crossing))

    # capa 0: si lo que sigue es su destino y esta libre, entra
    def _arrive(self, p):
        if not p.next_is_destination or p.car_ahead is not None:
            return False
        self._advance(p.next_cell)
        return True

    # capa 1: solo entra al semaforo en verde, y no sale de el en rojo
    def _obey_traffic_light(self, p):
        entering_without_green = p.light_ahead is not None and p.light_ahead.state != LightState.GREEN
        leaving_on_red = (
            p.light_here is not None
            and p.light_here.state == LightState.RED
            and p.light_ahead is None
        )
        if entering_without_green or leaving_on_red:
            self._wait(CarState.WAITING_LIGHT)
            return True
        return False

    # capa 2: si un coche parado le estorba, rebasa por el carril de al lado o busca otra ruta,
    # solo le gana al freno de la capa 3 cuando encuentra un movimiento seguro
    def _overtake_or_reroute(self, p):
        if p.car_ahead is None:
            return False
        if self.consecutive_wait >= LANE_CHANGE_AFTER and self._try_lane_change():
            return True
        if self.consecutive_wait >= REROUTE_AFTER:
            return self._try_reroute()
        return False

    def _try_lane_change(self):
        model = self.model
        for side_cell, target in model.navigator.lane_change_options(self.position):
            if model.car_at(side_cell) is not None or model.car_at(target) is not None:
                continue
            path = model.navigator.route(target, self.destination, avoid_traffic=True)
            if path is None or self._would_block_crossing(target, path[1:]):
                continue
            self._move_to(target)
            self.path = path[1:]
            self.lane_changes += 1
            self.consecutive_wait = 0
            self.state = CarState.DRIVING
            return True
        return False

    def _try_reroute(self):
        old_next = self.path[0] if self.path else None
        if not self.plan_route(avoid_traffic=True):
            return False
        self.reroutes += 1
        new_next = self.path[0] if self.path else None
        if new_next is None or new_next == old_next:
            return False
        light = self.model.light_at(new_next)
        free = self.model.car_at(new_next) is None
        green = light is None or light.state == LightState.GREEN
        if free and green and not self._would_block_crossing(new_next, self.path[1:]):
            self._advance(new_next)
            return True
        return False

    def _would_block_crossing(self, cell, rest_of_path):
        return cell in self.model.crossings and bool(rest_of_path) and self.model.car_at(rest_of_path[0]) is not None

    # capa 3: si hay un coche enfrente, frena
    def _avoid_collision(self, p):
        if p.car_ahead is not None:
            self._wait(CarState.WAITING_CAR)
            return True
        return False

    # capa 4: no se mete al cruce si no va a poder salir
    def _keep_crossing_clear(self, p):
        if p.next_is_crossing and p.car_after_crossing is not None:
            self._wait(CarState.WAITING_CROSSING)
            return True
        return False

    # capa 5: avanza a la siguiente celda de su ruta
    def _follow_route(self, p):
        if p.next_cell is None:
            self._wait(CarState.WAITING_CAR)
            return True
        self._advance(p.next_cell)
        return True

    def _wait(self, state):
        self.state = state
        self.waiting_steps += 1
        self.consecutive_wait += 1

    def _advance(self, coord):
        self._move_to(coord)
        self.path.pop(0)
        self.consecutive_wait = 0
        if coord == self.destination:
            self.state = CarState.ARRIVED
            self.model.register_arrival(self)
            self.remove()
        else:
            self.state = CarState.DRIVING

    def _move_to(self, coord):
        self.model.move_car(self, self.position, coord)
        self.cell = self.model.grid[coord]
        self.position = coord
        # al entrar al destino ya no hay calle, se queda con la direccion que traia
        self.direction = self.model.layout.roads.get(coord, self.direction)

class LightState:
    """Colores del semaforo. Son texto para poder mandarlos directo en el JSON."""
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

class LightGroup:
    """
    Semaforos pegados que controlan la misma entrada al cruce (por ejemplo los dos
    carriles de "SS"). Siempre tienen el mismo color.
    """
    def __init__(self, group_id, lights, green_steps, approach):
        self.group_id = group_id
        self.lights = lights
        self.green_steps = green_steps    # lo que dura el verde, s = 7 y S = 15
        self.approach = approach    # celdas donde se hace la fila
        self.direction = lights[0].direction
        self.state = lights[0].state

    def set_state(self, state):
        self.state = state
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

    def _build_phases(self, groups: list[LightGroup]) -> list[list[LightGroup]]:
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
