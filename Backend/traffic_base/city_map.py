#hace la lectura del mapa de la ciudad y cnvención de coordenadas 

from __future__ import annotations

import json
from dataclasses import dataclass, field
from pathlib import Path

Coord = tuple[int, int]

ROAD_SYMBOLS = {">", "<", "^", "v"}
LIGHT_SYMBOLS = {"S", "s"}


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

    return layout