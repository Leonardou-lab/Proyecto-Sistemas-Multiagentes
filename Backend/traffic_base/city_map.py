#hace la lectura del mapa de la ciudad y cnvención de coordenadas 

from __future__ import annotations

import json
from dataclasses import dataclass, field
from pathlib import Path

import networkx as nx

Coord = tuple[int, int]

ROAD_SYMBOLS = {">", "<", "^", "v"}
LIGHT_SYMBOLS = {"S", "s"}


# hacia donde se mueve un coche en cada dirección del diccionario
DIRECTION_VECTORS: dict[str, Coord] = {
    "Up": (0, 1),
    "Down": (0, -1),
    "Left": (-1, 0),
    "Right": (1, 0),
}
#la direccion contraria de cada direccion
OPPOSITE = {"Up": "Down", "Down": "Up", "Left": "Right", "Right": "Left"}

#cuanto cuesta cada movimiento, a* los usa para escoger la ruta mas corta
# y ccambiar de carril cuesta mas para que el coche prefiera seguir derecho
FORWARD_COST = 1.0
LANE_CHANGE_COST = 1.5
PARK_COST = 1.0


def add(a: Coord, b: Coord) -> Coord:
    return (a[0] + b[0], a[1] + b[1])


#regresa los dos lados de una direccion, izquierda y derecha
def perpendiculars(direction: str) -> tuple[Coord, Coord]:
    dx, dy = DIRECTION_VECTORS[direction]
    #para girar el vector 90 grados se cambian dx y dy de lugar y a uno se le cambia el signo
    return (-dy, dx), (dy, -dx)


@dataclass
class CityLayout:

    width: int
    height: int
    roads: dict[Coord, str] = field(default_factory=dict)      #calle -> direccion
    lights: dict[Coord, str] = field(default_factory=dict)     #semforo -> símbolo S/s
    light_times: dict[str, int] = field(default_factory=dict)  #símbolo -> steps de verde
    obstacles: set[Coord] = field(default_factory=set)
    destinations: set[Coord] = field(default_factory=set)

    @property
    def spawn_points(self) -> list[Coord]:
        corners = [
            (0, 0),
            (self.width - 1, 0),
            (self.width - 1, self.height - 1),
            (0, self.height - 1),
        ]
        return [c for c in corners if c in self.roads]

    def in_bounds(self, cell: Coord) -> bool:
        return 0 <= cell[0] < self.width and 0 <= cell[1] < self.height

    # Lee el mapa y el diccionario y regresa la ciudad en coordenadas de Mesa.
def load_layout(map_path: str | Path, dictionary_path: str | Path) -> CityLayout:
    dictionary = json.loads(Path(dictionary_path).read_text(encoding="utf-8"))
    lines = [line.strip() for line in Path(map_path).read_text(encoding="utf-8").splitlines()]
    lines = [line for line in lines if line]
    

    height = len(lines)
    width = len(lines[0])
    if any(len(line) != width for line in lines):
        raise ValueError("todas las filas del mapa deben tener el mismo ancho")

    layout = CityLayout(width=width, height=height)
    layout.light_times = {s: int(dictionary[s]) for s in LIGHT_SYMBOLS if s in dictionary}

    for r, row in enumerate(lines):
        for c, symbol in enumerate(row):
            cell = (c, height - r - 1)
            if symbol in ROAD_SYMBOLS:
                layout.roads[cell] = dictionary[symbol]
            elif symbol in LIGHT_SYMBOLS:
                layout.lights[cell] = symbol
            elif symbol == "#":
                layout.obstacles.add(cell)
            elif symbol == "D":
                layout.destinations.add(cell)
            else:
                raise ValueError(f"símbolo desconocido {symbol!r} en fila {r}, columna {c}")
            

    _infer_light_directions(layout)
    return layout



#Un semáforo ocupa una celda de calle, pero el mapa no dice su sentido.
def _infer_light_directions(layout: CityLayout) -> None:
    
    pending = set(layout.lights)
    while pending:
        resolved: dict[Coord, str] = {}
        for light in pending:
            direction = _direction_from_neighbors(light, layout.roads) #Se repite hasta resolver semáforos encadenados 

            if direction is not None:
                resolved[light] = direction
        if not resolved:

            raise ValueError(f"No se pudo deducir el sentido de los semáforos {sorted(pending)}")
        
        layout.roads.update(resolved)
        pending -= set(resolved)



def _direction_from_neighbors(light: Coord, roads: dict[Coord, str]) -> str | None:
    # una calle que entra al semáforo: la celda de atrás apunta hacia él.
    for direction, vector in DIRECTION_VECTORS.items():
        behind = (light[0] - vector[0], light[1] - vector[1])
        if roads.get(behind) == direction:
            return direction
    # una calle que sale del semáforo: la celda de enfrente sigue en el mismo sentido.
    for direction, vector in DIRECTION_VECTORS.items():
        ahead = add(light, vector)
        if roads.get(ahead) == direction:
            return direction
    return None


#arma el grafo de la ciudad, cada celda es un nodo y cada flecha es un movimiento que el coche puede hacer en un step
def build_road_graph(layout: CityLayout) -> nx.DiGraph:
    graph = nx.DiGraph()
    roads = layout.roads

    #primero se meten las calles y los destinos como nodos
    for cell, direction in roads.items():
        graph.add_node(cell, kind="light" if cell in layout.lights else "road", direction=direction)
    #a los destinos no les sale ninguna flecha porque ahi termina la ruta
    for cell in layout.destinations:
        graph.add_node(cell, kind="destination", direction=None)

    #luego para cada calle se revisa a donde se puede mover el coche
    for cell, direction in roads.items():
        #avanzar a la celda de enfrente, solo si esa calle no viene en sentido contrario
        #esto tambien cubre las vueltas en las esquinas porque la celda de enfrente puede ser otra calle
        forward = add(cell, DIRECTION_VECTORS[direction])
        target_direction = roads.get(forward)
        if target_direction is not None and target_direction != OPPOSITE[direction]:
            graph.add_edge(cell, forward, kind="forward", weight=FORWARD_COST)

        #en cada lado se revisa si puede dar vuelta, cambiarse de carril o estacionarse
        for side in perpendiculars(direction):
            _add_turn(graph, layout, cell, side)
            _add_lane_change(graph, layout, cell, direction, side, forward)
            _add_parking(graph, layout, cell, side)
        #tambien se puede estacionar en un destino que esta justo enfrente
        if forward in layout.destinations:
            graph.add_edge(cell, forward, kind="park", weight=PARK_COST)

    return graph


#dar vuelta, pasar a la celda de al lado si esa calle va hacia ese mismo lado
def _add_turn(graph: nx.DiGraph, layout: CityLayout, cell: Coord, side: Coord) -> None:
    neighbor = add(cell, side)
    neighbor_direction = layout.roads.get(neighbor)
    #sin esta regla hay calles a las que nunca se puede entrar y destinos a los que no se llega
    if neighbor_direction is not None and DIRECTION_VECTORS[neighbor_direction] == side:
        graph.add_edge(cell, neighbor, kind="turn", weight=FORWARD_COST)


#cambio de carril, el coche avanza en diagonal al carril de al lado
def _add_lane_change(
    graph: nx.DiGraph, layout: CityLayout, cell: Coord, direction: str, side: Coord, forward: Coord
) -> None:
    roads = layout.roads
    side_cell = add(cell, side)
    diagonal = add(forward, side)
    #se revisan tres celdas, la actual, la de al lado y la diagonal
    cells = (cell, side_cell, diagonal)
    #las tres tienen que ir en el mismo sentido para que sean carriles paralelos
    same_direction = all(roads.get(c) == direction for c in cells)
    #y ninguna puede ser semaforo, para que no se cambie de carril en el cruce
    no_lights = not any(c in layout.lights for c in cells)
    if same_direction and no_lights:
        graph.add_edge(cell, diagonal, kind="lane_change", weight=LANE_CHANGE_COST)


#estacionarse, entrar a un destino que esta a un lado de la calle
def _add_parking(graph: nx.DiGraph, layout: CityLayout, cell: Coord, side: Coord) -> None:
    neighbor = add(cell, side)
    if neighbor in layout.destinations:
        graph.add_edge(cell, neighbor, kind="park", weight=PARK_COST)


#regresa las celdas de cruce, que son a las que llegan coches desde dos sentidos o mas
#sirven para que un coche no se quede parado dentro del cruce
def crossing_cells(graph: nx.DiGraph) -> set[Coord]:
    crossings: set[Coord] = set()
    for node in graph.nodes:
        #se guarda desde que sentido llega cada flecha que entra a la celda
        #solo cuentan avanzar y dar vuelta, cambiarse de carril no hace un cruce
        incoming = {
            (node[0] - u[0], node[1] - u[1])
            for u, _, data in graph.in_edges(node, data=True)
            if data["kind"] in ("forward", "turn")
        }
        #si llegan coches desde dos sentidos distintos o mas es un cruce
        if len(incoming) >= 2:
            crossings.add(node)
    return crossings


#junta los semaforos que estan pegados y van en el mismo sentido, como los dos de una calle de dos carriles
#cada grupo cambia de color al mismo tiempo
def light_groups(layout: CityLayout) -> list[list[Coord]]:
    remaining = set(layout.lights)
    groups: list[list[Coord]] = []
    #mientras queden semaforos sin grupo se agarra uno y se empieza un grupo nuevo con el
    while remaining:
        start = remaining.pop()
        direction = layout.roads[start]
        group, frontier = [start], [start]
        #se buscan sus vecinos con el mismo sentido, luego los vecinos de esos, hasta que ya no haya mas
        while frontier:
            current = frontier.pop()
            for vector in DIRECTION_VECTORS.values():
                neighbor = add(current, vector)
                if neighbor in remaining and layout.roads[neighbor] == direction:
                    remaining.remove(neighbor)
                    group.append(neighbor)
                    frontier.append(neighbor)
        groups.append(sorted(group))
    return sorted(groups)


#junta en un mismo cruce los grupos de semaforos que estan cerca, a reach celdas o menos
#regresa una lista por cruce con los numeros de sus grupos
def intersections(groups: list[list[Coord]], reach: int = 2) -> list[list[int]]:
    #al inicio cada grupo es su propio cruce, parent dice con que grupo se junto cada uno
    parent = list(range(len(groups)))

    #busca el grupo que representa al cruce, y de paso acorta el camino para la proxima vez
    def find(i: int) -> int:
        while parent[i] != i:
            parent[i] = parent[parent[i]]
            i = parent[i]
        return i

    #se compara cada par de grupos
    for i, a in enumerate(groups):
        for j in range(i + 1, len(groups)):
            b = groups[j]
            #la distancia es la diferencia mas grande entre x y y, asi una celda en diagonal cuenta como 1
            close = any(
                max(abs(p[0] - q[0]), abs(p[1] - q[1])) <= reach for p in a for q in b
            )
            #si estan cerca se juntan en el mismo cruce
            if close:
                parent[find(i)] = find(j)

    #al final se arma la lista con los grupos de cada cruce
    clusters: dict[int, list[int]] = {}
    for i in range(len(groups)):
        clusters.setdefault(find(i), []).append(i)
    return sorted(clusters.values())
