#pruebas del experimento de semaforos fijos contra inteligentes
import contextlib
import io
import tempfile
import unittest
from pathlib import Path

import numpy as np

import experiments
from traffic_base.model import CityModel


class ExperimentTest(unittest.TestCase):
    def test_heatmap_counts_each_stopped_car_once_per_step(self):
        heat = np.zeros((35, 36))
        model = experiments.run_once(seed=1, interval=2, smart=False, steps=60, heat=heat)
        stopped = model.datacollector.get_model_vars_dataframe()["Esperando"].iloc[1:].sum()
        self.assertGreater(heat.sum(), 0)
        self.assertEqual(heat.sum(), stopped)

    def test_heatmap_only_marks_streets_and_looks_like_the_map(self):
        heat = np.zeros((35, 36))
        model = experiments.run_once(seed=1, interval=2, smart=False, steps=60, heat=heat)
        roads = experiments.road_mask(model)
        self.assertEqual(roads.shape, (35, 36))
        self.assertFalse((heat[~roads] > 0).any())
        first_line = Path(experiments.__file__).parent.joinpath("city_files", "2025_base.txt").read_text().splitlines()[0]
        self.assertEqual(roads[0].tolist(), [symbol not in "#D" for symbol in first_line])

    def test_each_row_averages_its_runs(self):
        rows, _, _ = experiments.run_experiment(seeds=(1, 2), steps=40, intervals=(5,), heat_interval=5)
        self.assertEqual([(row["interval"], row["smart"]) for row in rows], [(5, False), (5, True)])
        for row in rows:
            runs = [experiments.run_once(seed, 5, row["smart"], 40).stats() for seed in (1, 2)]
            self.assertAlmostEqual(row["arrived"], np.mean([s["arrived"] for s in runs]))
            self.assertAlmostEqual(row["active"], np.mean([s["active"] for s in runs]))
            self.assertAlmostEqual(row["trip"], np.mean([s["averageTripSteps"] for s in runs]))
            self.assertAlmostEqual(row["wait"], np.mean([s["averageWaitSteps"] for s in runs]))
            self.assertEqual(row["stopped_early"], sum(s["step"] < 40 for s in runs))

    def test_saturated_city_counts_as_stopped_early(self):
        rows, _, _ = experiments.run_experiment(seeds=(42,), steps=400, intervals=(1,), heat_interval=1)
        self.assertEqual([row["stopped_early"] for row in rows], [1, 1])

    def test_series_and_heat_come_from_the_heatmap_interval(self):
        _, heat, series = experiments.run_experiment(seeds=(1, 2), steps=80, intervals=(10, 3), heat_interval=3)
        self.assertEqual(set(heat), {False, True})
        self.assertEqual(set(series), {False, True})
        self.assertEqual(len(series[True]), 81)
        first_seed = experiments.run_once(1, 3, True, 80).datacollector.get_model_vars_dataframe()
        self.assertTrue(series[True].equals(first_seed))

    def test_markdown_table_has_one_line_per_row(self):
        rows = [
            {"interval": 10, "smart": False, "arrived": 379.0, "active": 24.6, "trip": 55.4, "wait": 9.5, "stopped_early": 0},
            {"interval": 10, "smart": True, "arrived": 383.0, "active": 21.0, "trip": 46.6, "wait": 1.25, "stopped_early": 0},
        ]
        table = experiments.markdown_table(rows)
        lines = table.strip().splitlines()
        self.assertEqual(len(lines), 4)
        self.assertIn("| 10 steps | fijos | 379.0 | 24.6 | 55.4 | 9.5 | 0 |", lines)
        self.assertIn("| 10 steps | inteligentes | 383.0 | 21.0 | 46.6 | 1.2 | 0 |", lines)

    def test_main_writes_the_table_and_the_two_images(self):
        with tempfile.TemporaryDirectory() as folder, contextlib.redirect_stdout(io.StringIO()) as printed:
            experiments.main(["--steps", "20", "--seeds", "1", "--out", folder])
            self.assertIn("| Coches cada |", printed.getvalue())
            out = Path(folder)
            self.assertIn("| Coches cada |", (out / "resultados.md").read_text())
            for image in ("mapa_de_calor.png", "detenidos_por_step.png"):
                self.assertGreater((out / "img" / image).stat().st_size, 1000)


if __name__ == "__main__":
    unittest.main()
