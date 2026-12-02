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
            fixed = [a for a in cell.agents if not isinstance(a, Car)]
            self.assertEqual(len(fixed), 1, f"celda {coord}")
            agent = fixed[0]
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

    def test_car_at_reads_the_occupancy(self):
        model = CityModel(seed=1)
        corner = model.layout.spawn_points[0]
        model.occupancy.pop(corner).remove()
        car = Car(model, model.grid[corner], model.destinations[0])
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


def free_corners(model):
    for car in list(model.occupancy.values()):
        car.remove()
    model.occupancy.clear()


class SpawnTest(unittest.TestCase):
    def test_four_cars_start_at_the_corners(self):
        model = CityModel(seed=1)
        self.assertEqual(set(model.occupancy), set(model.layout.spawn_points))
        self.assertEqual(model.spawned, 4)
        self.assertTrue(model.running)
        self.assertIsNone(model.stop_reason)
        for coord, car in model.occupancy.items():
            self.assertIsInstance(car, Car)
            self.assertEqual(car.cell.coordinate, coord)
            self.assertIn(car.destination, model.layout.destinations)
            self.assertIn(car, model.agents)

    def test_new_cars_appear_every_ten_steps(self):
        model = CityModel(seed=1)
        free_corners(model)
        for _ in range(9):
            model.step()
        self.assertEqual(model.spawned, 4)
        model.step()
        self.assertEqual(model.steps, 10)
        self.assertEqual(model.spawned, 8)
        self.assertEqual(set(model.occupancy), set(model.layout.spawn_points))
        self.assertTrue(model.running)

    def test_spawn_interval_is_a_parameter(self):
        model = CityModel(seed=1, spawn_interval=3)
        free_corners(model)
        model.step()
        model.step()
        self.assertEqual(model.spawned, 4)
        model.step()
        self.assertEqual(model.spawned, 8)

    def test_only_free_corners_get_a_new_car(self):
        model = CityModel(seed=1)
        corner = model.layout.spawn_points[0]
        others = {c: car for c, car in model.occupancy.items() if c != corner}
        model.occupancy.pop(corner).remove()
        self.assertEqual(model.spawn_cars(), 1)
        self.assertIn(corner, model.occupancy)
        for c, car in others.items():
            self.assertIs(model.occupancy[c], car)
        self.assertTrue(model.running)

    def test_simulation_stops_when_no_car_can_be_added(self):
        model = CityModel(seed=1)
        self.assertEqual(model.spawn_cars(), 0)
        self.assertFalse(model.running)
        self.assertIsNotNone(model.stop_reason)

    def test_heavy_traffic_eventually_stops_the_simulation(self):
        model = CityModel(seed=1, spawn_interval=1)
        for _ in range(1000):
            if not model.running:
                break
            model.step()
        self.assertFalse(model.running)
        self.assertIsNotNone(model.stop_reason)

    def test_destinations_are_random_but_repeat_with_the_same_seed(self):
        def destinations(seed):
            model = CityModel(seed=seed)
            return [model.occupancy[c].destination for c in model.layout.spawn_points]

        self.assertEqual(destinations(1), destinations(1))
        chosen = {d for seed in range(1, 6) for d in destinations(seed)}
        self.assertGreater(len(chosen), 1)


if __name__ == "__main__":
    unittest.main()
