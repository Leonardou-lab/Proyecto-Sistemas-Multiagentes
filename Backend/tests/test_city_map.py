#Pruebas
import unittest
from pathlib import Path

from traffic_base.city_map import load_layout

CITY_FILES = Path(__file__).resolve().parent.parent / "city_files"
MAP_PATH = CITY_FILES / "2025_base.txt"
DICTIONARY_PATH = CITY_FILES / "mapDictionary.json"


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
            len(layout.roads) + len(layout.lights)
            + len(layout.obstacles) + len(layout.destinations)
        )
        self.assertEqual(total, layout.width * layout.height)


if __name__ == "__main__":
    unittest.main()