"""
Pruebas de las capas del coche.
Desde Backend/: python -m unittest discover -s tests -t . -v
"""

import unittest

from traffic_base.agent import Car, CarState, LightState
from traffic_base.model import CityModel

STEPS = 400
SEEDS = (1, 2, 3)
GREEN, YELLOW, RED = LightState.GREEN, LightState.YELLOW, LightState.RED


def empty_city() -> CityModel:
    """Ciudad sin coches y sin coches nuevos, para armar cada caso a mano."""
    model = CityModel(seed=1, spawn_interval=1000)
    for car in list(model.occupancy.values()):
        car.remove()
    model.occupancy.clear()
    return model


def place(model: CityModel, cell: tuple, destination: tuple) -> Car:
    car = Car(model, model.grid[cell], destination)
    model.occupancy[cell] = car
    return car


def act(car: Car) -> None:
    car.step()


def set_light(model: CityModel, cell: tuple, state: LightState) -> None:
    model.groups[model.light_at(cell).group_id].set_state(state)


def run_and_check(test: unittest.TestCase, model: CityModel, steps: int) -> None:
    """Corre el modelo y revisa las reglas del reto despues de cada step."""
    for _ in range(steps):
        before = {car.unique_id: car.position for car in model.cars}
        model.step()
        test.assertEqual(sorted(model.occupancy), sorted(car.position for car in model.cars))
        for car in model.cars:
            test.assertIs(model.occupancy[car.position], car, "dos coches en la misma celda")
            old = before.get(car.unique_id)
            if old is None or old == car.position:
                continue
            test.assertTrue(model.graph.has_edge(old, car.position), f"movimiento ilegal {old} -> {car.position}")
            entered = model.light_at(car.position)
            if entered is not None:
                test.assertEqual(entered.state, GREEN, f"entro en {entered.state.value} a {car.position}")
            left = model.light_at(old)
            if left is not None and entered is None:
                test.assertNotEqual(left.state, RED, f"salio con rojo de {old}")


class CarLayersTest(unittest.TestCase):
    def test_enters_its_destination_and_leaves(self):
        model = empty_city()
        car = place(model, (3, 11), (3, 10))
        act(car)
        self.assertEqual(car.state, CarState.ARRIVED)
        self.assertEqual(model.arrived, 1)
        self.assertNotIn(car, model.agents)

    def test_waits_on_red_and_yellow_and_enters_on_green(self):
        model = empty_city()
        car = place(model, (15, 31), (3, 10))
        self.assertEqual(car.path[0], (15, 32))
        for state in (RED, YELLOW):
            set_light(model, (15, 32), state)
            act(car)
            self.assertEqual(car.position, (15, 31), state.value)
            self.assertEqual(car.state, CarState.WAITING_LIGHT)
        set_light(model, (15, 32), GREEN)
        act(car)
        self.assertEqual(car.position, (15, 32))
        self.assertEqual(car.state, CarState.DRIVING)

    def test_leaves_the_light_on_green_or_yellow_but_never_on_red(self):
        for state, leaves in ((RED, False), (YELLOW, True), (GREEN, True)):
            model = empty_city()
            car = place(model, (15, 32), (3, 10))
            set_light(model, (15, 32), state)
            act(car)
            self.assertEqual(car.position != (15, 32), leaves, state.value)

    def test_stops_behind_another_car(self):
        model = empty_city()
        car = place(model, (0, 34), (3, 10))
        place(model, car.path[0], (3, 10))
        act(car)
        self.assertEqual(car.position, (0, 34))
        self.assertEqual(car.state, CarState.WAITING_CAR)

    def test_does_not_enter_a_crossing_it_cannot_leave(self):
        model = empty_city()
        car = place(model, (15, 32), (3, 10))
        set_light(model, (15, 32), GREEN)
        self.assertIn(car.path[0], model.crossings)
        blocker = place(model, car.path[1], (3, 10))
        act(car)
        self.assertEqual(car.position, (15, 32))
        self.assertEqual(car.state, CarState.WAITING_CROSSING)
        model.occupancy.pop(blocker.position)
        blocker.remove()
        act(car)
        self.assertEqual(car.position, (15, 33))

    def test_waits_if_someone_is_in_its_destination(self):
        model = empty_city()
        car = place(model, (3, 11), (3, 10))
        place(model, (3, 10), (3, 10))
        act(car)
        self.assertEqual(car.position, (3, 11))
        self.assertEqual(car.state, CarState.WAITING_CAR)

    def test_outside_a_crossing_it_does_not_look_two_cells_ahead(self):
        model = empty_city()
        car = place(model, (0, 34), (3, 10))
        self.assertNotIn(car.path[0], model.crossings)
        place(model, car.path[1], (3, 10))
        act(car)
        self.assertEqual(car.position, (0, 33))

    def test_red_light_comes_before_the_car_ahead(self):
        model = empty_city()
        car = place(model, (15, 31), (3, 10))
        place(model, (15, 32), (3, 10))
        set_light(model, (15, 32), RED)
        act(car)
        self.assertEqual(car.state, CarState.WAITING_LIGHT)

    def test_counts_how_long_it_waits(self):
        model = empty_city()
        car = place(model, (0, 34), (3, 10))
        blocker = place(model, car.path[0], (3, 10))
        act(car)
        act(car)
        self.assertEqual((car.waiting_steps, car.consecutive_wait), (2, 2))
        model.occupancy.pop(blocker.position)
        blocker.remove()
        act(car)
        self.assertEqual((car.waiting_steps, car.consecutive_wait), (2, 0))


class RulesTest(unittest.TestCase):
    def test_rules_hold_with_normal_traffic(self):
        for seed in SEEDS:
            with self.subTest(seed=seed):
                run_and_check(self, CityModel(seed=seed), STEPS)

    def test_rules_hold_with_heavy_traffic_and_fixed_lights(self):
        for seed in SEEDS:
            with self.subTest(seed=seed):
                run_and_check(self, CityModel(seed=seed, spawn_interval=2, smart_lights=False), STEPS)


if __name__ == "__main__":
    unittest.main()
