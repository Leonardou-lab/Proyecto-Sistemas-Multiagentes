#Pruebas
import tempfile
import unittest
from pathlib import Path

import networkx as nx

from traffic_base.city_map import load_layout
from traffic_base.city_map import (
    DIRECTION_VECTORS,
    OPPOSITE,
    build_road_graph,
    crossing_cells,
    intersections,
    light_groups,
)

CITY_FILES = Path(__file__).resolve().parent.parent / "city_files"
MAP_PATH = CITY_FILES / "2025_base.txt"
DICTIONARY_PATH = CITY_FILES / "mapDictionary.json"


#carga un mapa chico escrito dentro de la prueba, usa el diccionario real
def load_small_map(rows):
    with tempfile.TemporaryDirectory() as folder:
        map_path = Path(folder) / "mapa.txt"
        map_path.write_text("\n".join(rows), encoding="utf-8")
        return load_layout(map_path, DICTIONARY_PATH)


class CityMapTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.layout = load_layout(MAP_PATH, DICTIONARY_PATH)

    def test_map_has_expected_size_and_elements(self):
        layout = self.layout
        self.assertEqual((layout.width, layout.height), (36, 35))
        self.assertEqual(len(layout.lights), 48)
        self.assertEqual(len(layout.destinations), 26)

    def test_spawn_points_are_the_four_corners(self):
        self.assertEqual(
            {c: self.layout.roads[c] for c in self.layout.spawn_points},
            {(0, 0): "Right", (35, 0): "Up", (35, 34): "Left", (0, 34): "Down"},
        )

    def test_light_times_come_from_the_dictionary(self):
        self.assertEqual(self.layout.light_times, {"S": 15, "s": 7})

    def test_every_cell_of_the_map_is_classified(self):
        layout = self.layout
        total = (
            len(layout.roads)
            + len(layout.obstacles) + len(layout.destinations)
        )
        self.assertEqual(total, layout.width * layout.height)

    def test_every_traffic_light_gets_a_direction(self):
        for cell in self.layout.lights:
            self.assertIn(self.layout.roads.get(cell), DIRECTION_VECTORS, f"semáforo {cell} sin dirección")

    def test_traffic_lights_follow_their_street(self):
        expected = {
            (15, 32): "Up", (16, 32): "Up",
            (17, 34): "Left", (17, 33): "Left",
            (5, 18): "Right", (5, 17): "Right",
            (28, 13): "Down", (29, 13): "Down",
        }
        for cell, direction in expected.items():
            self.assertEqual(self.layout.roads[cell], direction, f"semáforo {cell}")

    def test_chained_lights_are_resolved_one_after_another(self):
        layout = load_small_map([">SSS#"])
        self.assertEqual(
            {cell: layout.roads[cell] for cell in layout.lights},
            {(1, 0): "Right", (2, 0): "Right", (3, 0): "Right"},
        )

    def test_light_is_resolved_with_a_street_from_a_lower_row(self):
        #el semaforo esta en la fila de arriba y su calle en la de abajo, solo funciona si primero se lee todo el mapa
        layout = load_small_map(["S", "^"])
        self.assertEqual(layout.roads[(0, 1)], "Up")

    def test_light_without_streets_around_raises_error(self):
        with self.assertRaises(ValueError):
            load_small_map(["#S#"])


class RoadGraphTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.layout = load_layout(MAP_PATH, DICTIONARY_PATH)
        cls.graph = build_road_graph(cls.layout)

    def test_every_destination_is_reachable_from_every_corner(self):
        #desde cada esquina donde salen coches se tiene que poder llegar a todos los destinos
        for start in self.layout.spawn_points:
            for goal in self.layout.destinations:
                self.assertTrue(nx.has_path(self.graph, start, goal), f"{start} -> {goal}")

    def test_no_move_goes_against_the_street(self):
        for u, v, data in self.graph.edges(data=True):
            #estacionarse no se revisa porque el destino no es calle
            if data["kind"] == "park":
                continue
            direction = self.layout.roads[u]
            dx, dy = DIRECTION_VECTORS[direction]
            move = (v[0] - u[0], v[1] - u[1])
            #si el producto punto del movimiento con la direccion da negativo, el coche iria hacia atras
            backwards = move[0] * dx + move[1] * dy < 0
            self.assertFalse(backwards, f"{u}->{v} va en contra de {direction}")
            self.assertNotEqual(self.layout.roads[v], OPPOSITE[direction], f"{u}->{v} entra en sentido contrario")

    def test_no_entry_into_a_street_that_comes_the_other_way(self):
        graph = build_road_graph(load_small_map(["><"]))
        self.assertFalse(graph.has_edge((0, 0), (1, 0)))
        self.assertFalse(graph.has_edge((1, 0), (0, 0)))

    def test_destinations_are_dead_ends(self):
        for goal in self.layout.destinations:
            self.assertEqual(self.graph.out_degree(goal), 0)

    def test_cars_park_in_destinations_beside_or_in_front(self):
        graph = build_road_graph(load_small_map(["#D#", ">>D"]))
        self.assertEqual(graph.edges[(1, 0), (1, 1)]["kind"], "park")
        self.assertEqual(graph.edges[(1, 0), (2, 0)]["kind"], "park")

    def test_lane_change_only_between_parallel_streets_without_lights(self):
        graph = build_road_graph(load_small_map([">>>", ">>>"]))
        self.assertEqual(graph.edges[(0, 1), (1, 0)]["kind"], "lane_change")
        self.assertEqual(graph.edges[(0, 0), (1, 1)]["kind"], "lane_change")

        with_lights = build_road_graph(load_small_map([">S>", ">S>"]))
        self.assertFalse(with_lights.has_edge((0, 1), (1, 0)))
        self.assertFalse(with_lights.has_edge((0, 0), (1, 1)))

        #si no hay carril al lado no hay cambio de carril, asi el coche no corta la esquina del edificio
        corner = build_road_graph(load_small_map([">>", "#>"]))
        self.assertFalse(corner.has_edge((0, 1), (1, 0)))

    def test_crossing_cells_are_where_two_flows_meet(self):
        graph = build_road_graph(load_small_map(["#v#", ">>>", "#v#"]))
        self.assertEqual(crossing_cells(graph), {(1, 1)})

        #dos carriles del mismo sentido no son un cruce aunque el coche se pueda cambiar de carril
        two_lanes = build_road_graph(load_small_map([">>>", ">>>"]))
        self.assertEqual(crossing_cells(two_lanes), set())

    def test_lights_are_grouped_only_with_neighbors_of_the_same_direction(self):
        layout = load_small_map([">S#", "#S#", "#^#"])
        self.assertEqual(light_groups(layout), [[(1, 1)], [(1, 2)]])

    def test_lights_form_24_groups_in_12_intersections(self):
        groups = light_groups(self.layout)
        self.assertEqual(len(groups), 24)
        self.assertEqual(sum(len(group) for group in groups), 48)
        self.assertEqual(len(intersections(groups)), 12)

    def test_each_intersection_mixes_one_horizontal_and_one_vertical_access(self):
        groups = light_groups(self.layout)
        for members in intersections(groups):
            #a cada grupo se le pone h si va a los lados o v si va arriba o abajo, cada cruce tiene que tener los dos
            axes = {
                "h" if self.layout.roads[groups[i][0]] in ("Left", "Right") else "v" for i in members
            }
            self.assertEqual(axes, {"h", "v"})


if __name__ == "__main__":
    unittest.main()