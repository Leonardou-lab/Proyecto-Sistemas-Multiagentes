"""
Pruebas de los semaforos y del controlador de cada cruce.
Desde Backend/: python -m unittest discover -s tests -t . -v
"""

import unittest

from traffic_base.agent import IntersectionController, LightState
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
        model = CityModel(seed=1)
        for _ in range(STEPS):
            for controller in model.controllers:
                # siempre hay un solo eje abierto, ni dos ni ninguno
                self.assertEqual(len(open_phases(controller)), 1, f"step {model.steps}")
            model.step()

    def test_lights_of_a_group_always_share_their_color(self):
        model = CityModel(seed=1)
        for _ in range(STEPS):
            for group in model.groups:
                self.assertEqual(len({light.state for light in group.lights}), 1, f"step {model.steps}")
            model.step()

    def test_green_lasts_its_dictionary_time_then_two_yellow_steps(self):
        model = CityModel(seed=1)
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
        controller = IntersectionController(model, groups)
        horizontal, vertical = controller.phases
        self.assertTrue(all(group.state == GREEN for group in vertical))
        self.assertTrue(all(group.state == RED for group in horizontal))


if __name__ == "__main__":
    unittest.main()
