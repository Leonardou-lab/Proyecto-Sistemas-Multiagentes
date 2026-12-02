"""
Pruebas de los semaforos y del controlador de cada cruce.
Desde Backend/: python -m unittest discover -s tests -t . -v
"""

import random
import unittest

from traffic_base.agent import Car, IntersectionController, LightState
from traffic_base.model import CityModel

GREEN, YELLOW, RED = LightState.GREEN, LightState.YELLOW, LightState.RED
STEPS = 120


def open_phases(controller: IntersectionController) -> list[int]:
    """Fases del cruce que no estan en rojo."""
    return [
        index for index, phase in enumerate(controller.phases)
        if any(group.state != RED for group in phase)
    ]


def run_lengths(states: list[LightState]) -> list[tuple[LightState, int]]:
    """Junta los colores repetidos: [verde, verde, amarillo] -> [(verde, 2), (amarillo, 1)]."""
    runs: list[list] = []
    for state in states:
        if runs and runs[-1][0] == state:
            runs[-1][1] += 1
        else:
            runs.append([state, 1])
    return [(state, count) for state, count in runs]


def put_cars(model: CityModel, cells: list) -> None:
    """Pone coches parados en esas celdas y quita los demas."""
    for car in list(model.occupancy.values()):
        car.remove()
    model.occupancy.clear()
    for cell in cells:
        model.occupancy[cell] = Car(model, model.grid[cell], model.destinations[0])


def step_lights(model: CityModel, steps: int) -> None:
    for _ in range(steps):
        for controller in model.controllers:
            controller.step()


def controller_of(model: CityModel, light_cell: tuple) -> IntersectionController:
    group = model.groups[model.light_at(light_cell).group_id]
    return next(controller for controller in model.controllers if group in controller.groups)


class TrafficLightTest(unittest.TestCase):
    def test_every_light_knows_its_street_symbol_and_group(self):
        model = CityModel(seed=1)
        for coord, symbol in model.layout.lights.items():
            light = model.light_at(coord)
            self.assertEqual(light.direction, model.layout.roads[coord], f"semaforo {coord}")
            self.assertEqual(light.symbol, symbol, f"semaforo {coord}")
            self.assertIn(light, model.groups[light.group_id].lights, f"semaforo {coord}")

    def test_one_controller_per_intersection_with_one_phase_per_axis(self):
        model = CityModel(seed=1)
        self.assertEqual(len(model.groups), 24)
        self.assertEqual(len(model.controllers), 12)
        for controller in model.controllers:
            horizontal, vertical = controller.phases
            self.assertTrue(all(group.direction in ("Left", "Right") for group in horizontal))
            self.assertTrue(all(group.direction in ("Up", "Down") for group in vertical))

    def test_never_two_axes_open_in_the_same_intersection(self):
        model = CityModel(seed=1, smart_lights=False)
        for _ in range(STEPS):
            for controller in model.controllers:
                # siempre hay un solo eje abierto, ni dos ni ninguno
                self.assertEqual(len(open_phases(controller)), 1, f"step {model.steps}")
            model.step()

    def test_lights_of_a_group_always_share_their_color(self):
        model = CityModel(seed=1, smart_lights=False)
        for _ in range(STEPS):
            for group in model.groups:
                self.assertEqual(len({light.state for light in group.lights}), 1, f"step {model.steps}")
            model.step()

    def test_green_lasts_its_dictionary_time_then_two_yellow_steps(self):
        model = CityModel(seed=1, smart_lights=False)
        history = {id(controller): ([], []) for controller in model.controllers}
        for _ in range(60):
            for controller in model.controllers:
                horizontal, vertical = controller.phases
                history[id(controller)][0].append(horizontal[0].state)
                history[id(controller)][1].append(vertical[0].state)
            model.step()

        for horizontal, vertical in history.values():
            # horizontal (s): verde 7, amarillo 2 y rojo mientras el otro eje hace 15 + 2
            self.assertEqual(run_lengths(horizontal)[:4], [(GREEN, 7), (YELLOW, 2), (RED, 17), (GREEN, 7)])
            # vertical (S): rojo 9, verde 15, amarillo 2 y otra vez rojo 9
            self.assertEqual(run_lengths(vertical)[:4], [(RED, 9), (GREEN, 15), (YELLOW, 2), (RED, 9)])

    def test_the_axis_with_lowercase_s_starts_green_wherever_it_is(self):
        model = CityModel(seed=1)
        groups = model.controllers[0].groups
        # se cambian los simbolos para que la s quede en el eje vertical
        for group in groups:
            for light in group.lights:
                light.symbol = "s" if group.direction in ("Up", "Down") else "S"
        controller = IntersectionController(model, groups, smart=False)
        horizontal, vertical = controller.phases
        self.assertTrue(all(group.state == GREEN for group in vertical))
        self.assertTrue(all(group.state == RED for group in horizontal))


class SmartLightTest(unittest.TestCase):
    def setUp(self):
        self.model = CityModel(seed=1)
        put_cars(self.model, [])
        self.use(self.model)

    def use(self, model):
        self.controller = controller_of(model, (15, 32))
        self.horizontal, self.vertical = self.controller.phases
        self.h_queue = [cell for group in self.horizontal for cell in group.approach]
        self.v_queue = [cell for group in self.vertical for cell in group.approach]

    def history(self, model, steps):
        states = [self.horizontal[0].state]
        for _ in range(steps):
            step_lights(model, 1)
            states.append(self.horizontal[0].state)
        return states

    def test_smart_lights_is_a_model_parameter(self):
        self.assertTrue(all(c.smart for c in CityModel(seed=1).controllers))
        self.assertFalse(any(c.smart for c in CityModel(seed=1, smart_lights=False).controllers))

    def test_queue_is_the_light_and_up_to_five_cells_behind_each_lane(self):
        model = self.model
        up = model.groups[model.light_at((15, 32)).group_id]
        self.assertEqual(set(up.approach), {(x, y) for x in (15, 16) for y in range(27, 33)})
        down = model.groups[model.light_at((21, 24)).group_id]
        self.assertEqual(set(down.approach), {(x, y) for x in (21, 22) for y in range(24, 27)})
        for group in model.groups:
            own = {light.cell.coordinate for light in group.lights}
            self.assertTrue(own <= set(group.approach))
            self.assertFalse((set(group.approach) - own) & set(model.layout.lights))
            self.assertTrue(all(model.layout.roads[cell] == group.direction for cell in group.approach))

    def test_demand_counts_the_cars_in_the_queue_of_each_phase(self):
        put_cars(self.model, self.h_queue[:3] + self.v_queue[:1] + [(15, 26)])
        h_index, v_index = self.controller.phases.index(self.horizontal), self.controller.phases.index(self.vertical)
        self.assertEqual(self.controller.demand(h_index), 3)
        self.assertEqual(self.controller.demand(v_index), 1)

    def test_stays_green_while_nobody_waits_on_the_other_side(self):
        put_cars(self.model, self.h_queue[:2])
        self.assertEqual(self.history(self.model, 40), [GREEN] * 41)

    def test_ends_green_early_when_its_side_is_empty_and_the_other_waits(self):
        put_cars(self.model, self.v_queue[:1])
        self.assertEqual(run_lengths(self.history(self.model, 6)), [(GREEN, 3), (YELLOW, 2), (RED, 2)])

    def test_keeps_the_max_green_when_both_sides_have_cars(self):
        put_cars(self.model, self.h_queue[:1] + self.v_queue[:1])
        self.assertEqual(run_lengths(self.history(self.model, 10)), [(GREEN, 7), (YELLOW, 2), (RED, 2)])

    def test_waiting_side_gets_its_turn_right_after_a_long_green(self):
        put_cars(self.model, self.h_queue[:1])
        self.history(self.model, 20)
        put_cars(self.model, self.h_queue[:1] + self.v_queue[:1])
        self.assertEqual(self.history(self.model, 3), [GREEN, YELLOW, YELLOW, RED])

    def test_fixed_lights_ignore_the_demand(self):
        model = CityModel(seed=1, smart_lights=False)
        self.use(model)
        put_cars(model, self.v_queue[:1])
        self.assertEqual(run_lengths(self.history(model, 10)), [(GREEN, 7), (YELLOW, 2), (RED, 2)])

    def test_only_one_axis_is_open_with_random_traffic(self):
        rng = random.Random(7)
        cells = [cell for group in self.model.groups for cell in group.approach]
        for step in range(300):
            put_cars(self.model, rng.sample(cells, 15))
            step_lights(self.model, 1)
            for controller in self.model.controllers:
                self.assertEqual(len(open_phases(controller)), 1, f"step {step}")


if __name__ == "__main__":
    unittest.main()
