#pruebas del modelo de la ciudad
import unittest
import warnings

from traffic_base.agent import Car, Destination, LightState, Obstacle, Road, TrafficLight
from traffic_base.city_map import build_road_graph, crossing_cells
from traffic_base.model import CityModel


class CityModelTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.model = CityModel(seed=1)

    def test_every_cell_has_one_fixed_agent_of_its_kind(self):
        model = self.model
        layout = model.layout
        #se revisa cada celda del grid, cada una debe tener un solo agente y del tipo que dice el mapa
        for cell in model.grid.all_cells:
            coord = cell.coordinate
            self.assertEqual(len(cell.agents), 1, f"celda {coord}")
            agent = cell.agents[0]
            if coord in layout.lights:
                self.assertIsInstance(agent, TrafficLight, f"celda {coord}")
            elif coord in layout.roads:
                self.assertIsInstance(agent, Road, f"celda {coord}")
                self.assertEqual(agent.direction, layout.roads[coord], f"celda {coord}")
            elif coord in layout.obstacles:
                self.assertIsInstance(agent, Obstacle, f"celda {coord}")
            else:
                self.assertIn(coord, layout.destinations)
                self.assertIsInstance(agent, Destination, f"celda {coord}")

    def test_lights_start_green_only_on_lowercase_s(self):
        layout = self.model.layout
        for coord, symbol in layout.lights.items():
            light = self.model.light_at(coord)
            self.assertEqual(light.state == LightState.GREEN, symbol == "s", f"semaforo {coord}")
            self.assertEqual(self.model.groups[light.group_id].green_steps, layout.light_times[symbol], f"semaforo {coord}")

    def test_light_at_finds_the_light_of_each_cell(self):
        model = self.model
        self.assertEqual(len(model.traffic_lights), len(model.layout.lights))
        for coord in model.layout.lights:
            light = model.light_at(coord)
            self.assertIsInstance(light, TrafficLight)
            self.assertEqual(light.cell.coordinate, coord)
        #en una calle sin semaforo no debe encontrar nada
        road = next(c for c in model.layout.roads if c not in model.layout.lights)
        self.assertIsNone(model.light_at(road))
        self.assertIsNone(model.light_at(None))

    def test_graph_and_crossings_come_from_the_map(self):
        model = self.model
        expected = build_road_graph(model.layout)
        self.assertEqual(set(model.graph.edges), set(expected.edges))
        self.assertEqual(model.crossings, crossing_cells(expected))
        self.assertTrue(model.crossings)

    def test_occupancy_starts_empty_and_car_at_reads_it(self):
        model = CityModel(seed=1)
        corner = model.layout.spawn_points[0]
        self.assertEqual(model.occupancy, {})
        car = Car(model, model.grid[corner])
        #car_at solo ve los coches que estan en occupancy, no busca en el grid
        self.assertIsNone(model.car_at(corner))
        model.occupancy[corner] = car
        self.assertIs(model.car_at(corner), car)
        self.assertIsNone(model.car_at(None))

    def test_same_seed_gives_the_same_random_numbers(self):
        first = CityModel(seed=7)
        second = CityModel(seed=7)
        self.assertEqual(first.random.random(), second.random.random())
        #el grid usa el mismo generador que el modelo, asi toda la corrida se repite con la semilla
        self.assertIs(first.grid.random, first.random)

    def test_model_does_not_use_the_deprecated_seed_argument(self):
        #si mesa avisa que algo esta deprecado la prueba truena
        with warnings.catch_warnings():
            warnings.simplefilter("error")
            CityModel(seed=1)


if __name__ == "__main__":
    unittest.main()
