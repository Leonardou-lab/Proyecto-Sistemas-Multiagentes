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
    car.step(final=True)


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


class ActivationTest(unittest.TestCase):
    def test_a_queue_moves_together_every_step(self):
        model = empty_city()
        route = model.navigator.route((0, 34), (3, 10))
        cars = []
        for index in range(13, 18):
            car = place(model, route[index], (3, 10))
            car.path = route[index + 1:]
            cars.append(car)
        model.step()
        model.step()
        self.assertEqual([car.position for car in cars], route[15:20])

    def test_waits_for_the_car_after_the_crossing_to_act(self):
        for seed in range(1, 11):
            model = CityModel(seed=seed, spawn_interval=1000)
            free = list(model.occupancy.values())
            for car in free:
                car.remove()
            model.occupancy.clear()
            route = model.navigator.route((0, 34), (3, 10))
            self.assertIn(route[7], model.crossings)
            first = place(model, route[6], (3, 10))
            first.path = route[7:]
            second = place(model, route[8], (3, 10))
            second.path = route[9:]
            model.step()
            self.assertEqual((first.position, second.position), (route[7], route[9]), f"semilla {seed}")

    def test_cars_act_in_random_order(self):
        model = CityModel(seed=1, spawn_interval=2)
        for _ in range(20):
            model.step()
        listed = [car.unique_id for car in model.cars]
        first_tries = []
        real_step = Car.step

        def spy(car, final=False):
            if car.unique_id not in first_tries:
                first_tries.append(car.unique_id)
            return real_step(car, final)

        Car.step = spy
        try:
            model.step()
        finally:
            Car.step = real_step
        self.assertGreater(len(listed), 10)
        self.assertNotEqual(first_tries[:len(listed)], listed)

    def test_each_car_acts_once_per_step(self):
        model = CityModel(seed=1, spawn_interval=2)
        for _ in range(200):
            ages = {car.unique_id: car.age for car in model.cars}
            model.step()
            for car in model.cars:
                if car.unique_id in ages:
                    self.assertEqual(car.age, ages[car.unique_id] + 1)

    def test_cars_waiting_for_each_other_do_not_hang_the_step(self):
        model = empty_city()
        first = place(model, (0, 34), (3, 10))
        second = place(model, (0, 33), (3, 10))
        first.path, second.path = [(0, 33)], [(0, 34)]
        model.step()
        self.assertEqual((first.position, second.position), ((0, 34), (0, 33)))
        self.assertEqual((first.state, second.state), (CarState.WAITING_CAR, CarState.WAITING_CAR))
        self.assertEqual((first.age, second.age), (1, 1))



class FluidityTest(unittest.TestCase):
    def test_overtakes_a_stopped_car_through_the_next_lane(self):
        model = empty_city()
        car = place(model, (3, 33), (3, 10))
        place(model, (2, 33), (3, 10))
        act(car)
        self.assertEqual(car.position, (3, 33))
        act(car)
        self.assertEqual(car.position, (2, 34))
        self.assertEqual(car.lane_changes, 1)
        self.assertEqual(car.state, CarState.DRIVING)
        self.assertEqual(car.path[-1], (3, 10))

    def test_does_not_overtake_if_the_next_lane_is_busy(self):
        for busy in ((3, 34), (2, 34)):
            model = empty_city()
            car = place(model, (3, 33), (3, 10))
            place(model, (2, 33), (3, 10))
            place(model, busy, (3, 10))
            for _ in range(3):
                act(car)
            self.assertEqual(car.position, (3, 33), f"ocupada {busy}")
            self.assertEqual(car.lane_changes, 0)

    def test_does_not_overtake_into_a_crossing_it_cannot_leave(self):
        for exits_busy in (False, True):
            model = empty_city()
            car = place(model, (13, 31), (17, 25))
            place(model, (13, 30), (17, 25))
            self.assertIn((12, 30), model.crossings)
            if exits_busy:
                for cell in model.graph.successors((12, 30)):
                    place(model, cell, (17, 25))
            for _ in range(3):
                act(car)
            self.assertEqual(car.lane_changes, 0 if exits_busy else 1)
            if exits_busy:
                self.assertEqual(car.position, (13, 31))

    def test_takes_another_route_after_waiting_four_steps(self):
        model = empty_city()
        car = place(model, (4, 30), (6, 26))
        place(model, (5, 30), (6, 26))
        for _ in range(4):
            act(car)
        self.assertEqual(car.position, (4, 30))
        act(car)
        self.assertEqual(car.position, (4, 29))
        self.assertEqual(car.reroutes, 1)

    def test_another_route_does_not_enter_a_crossing_it_cannot_leave(self):
        for exit_busy in (False, True):
            model = empty_city()
            car = place(model, (5, 11), (3, 10))
            place(model, (4, 11), (3, 10))
            self.assertIn((4, 12), model.crossings)
            if exit_busy:
                place(model, (3, 11), (3, 10))
            for _ in range(5):
                if car.cell is None:
                    break
                act(car)
            left_its_cell = car.cell is None or car.position != (5, 11)
            self.assertEqual(left_its_cell, not exit_busy)

    def test_heavy_traffic_uses_lane_changes_and_reroutes(self):
        model = CityModel(seed=1, spawn_interval=2)
        lane_changes = reroutes = 0
        for _ in range(300):
            model.step()
            lane_changes = max(lane_changes, sum(car.lane_changes for car in model.cars))
            reroutes = max(reroutes, sum(car.reroutes for car in model.cars))
        self.assertGreater(lane_changes, 0)
        self.assertGreater(reroutes, 0)

    def test_without_traffic_aware_routing_new_cars_ignore_traffic(self):
        for aware in (True, False):
            model = CityModel(seed=1, spawn_interval=1000, traffic_aware_routing=aware)
            for other in list(model.occupancy.values()):
                other.remove()
            model.occupancy.clear()
            plain = model.navigator.route((0, 34), (3, 10))
            for cell in plain[3:8]:
                place(model, cell, (3, 10))
            car = Car(model, model.grid[(0, 34)], (3, 10))
            self.assertEqual(car.path == plain[1:], not aware)


if __name__ == "__main__":
    unittest.main()
