#hace la lectura del mapa de la ciudad y cnvención de coordenadas 

from __future__ import annotations

import json
from dataclasses import dataclass, field
from pathlib import Path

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


def add(a: Coord, b: Coord) -> Coord:
    return (a[0] + b[0], a[1] + b[1])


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