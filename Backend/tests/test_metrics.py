#pruebas de las metricas del modelo y de stats en el servidor
import json
import unittest

import city_server
from traffic_base.agent import Car, CarState
from traffic_base.model import CityModel

STATS_KEYS = {
    "step", "running", "stopReason", "spawned", "arrived", "active", "waiting",
    "averageTripSteps", "averageWaitSteps", "laneChanges", "reroutes", "smartLights",
}


def mean(values):
    return round(sum(values) / len(values), 2) if values else 0.0


class MetricsTest(unittest.TestCase):
    def test_a_car_alone_takes_its_route_without_waiting(self):
        model = CityModel(seed=1, spawn_interval=1000)
        for car in list(model.occupancy.values()):
            car.remove()
        model.occupancy.clear()
        model.occupancy[(0, 34)] = Car(model, model.grid[(0, 34)], (3, 10))
        for _ in range(25):
            model.step()
        self.assertEqual(model.trip_steps, [25])
        self.assertEqual(model.trip_waits, [0])

    def test_each_arrival_saves_its_trip_and_its_wait(self):
        model = CityModel(seed=2, spawn_interval=3)
        for _ in range(200):
            model.step()
        self.assertGreater(model.arrived, 0)
        self.assertEqual(len(model.trip_steps), model.arrived)
        self.assertEqual(len(model.trip_waits), model.arrived)
        self.assertTrue(all(wait < trip for wait, trip in zip(model.trip_waits, model.trip_steps)))
        self.assertGreater(sum(model.trip_waits), 0)

    def test_stats_start_at_zero_before_any_arrival(self):
        stats = CityModel(seed=1).stats()
        self.assertEqual(set(stats), STATS_KEYS)
        self.assertEqual((stats["step"], stats["arrived"], stats["active"], stats["spawned"]), (0, 0, 4, 4))
        self.assertEqual((stats["averageTripSteps"], stats["averageWaitSteps"]), (0.0, 0.0))
        self.assertTrue(stats["running"])
        self.assertIsNone(stats["stopReason"])

    def test_stats_describe_the_model_after_some_steps(self):
        model = CityModel(seed=3, spawn_interval=2, smart_lights=False)
        for _ in range(150):
            model.step()
        stats = model.stats()
        cars = model.cars()
        self.assertEqual(stats["step"], model.steps)
        self.assertEqual(stats["spawned"], model.spawned)
        self.assertEqual(stats["arrived"], model.arrived)
        self.assertEqual(stats["active"], len(cars))
        self.assertEqual(stats["waiting"], sum(car.state != CarState.DRIVING for car in cars))
        self.assertGreater(stats["waiting"], 0)
        self.assertEqual(stats["averageTripSteps"], mean(model.trip_steps))
        self.assertEqual(stats["averageWaitSteps"], mean(model.trip_waits))
        self.assertEqual(stats["laneChanges"], sum(car.lane_changes for car in cars))
        self.assertEqual(stats["reroutes"], sum(car.reroutes for car in cars))
        self.assertFalse(stats["smartLights"])
        json.dumps(stats)

    def test_stats_say_why_the_simulation_stopped(self):
        model = CityModel(seed=1, max_steps=5)
        for _ in range(5):
            model.step()
        stats = model.stats()
        self.assertFalse(stats["running"])
        self.assertIn("5", stats["stopReason"])

    def test_datacollector_saves_one_row_per_step(self):
        model = CityModel(seed=1, spawn_interval=3)
        for _ in range(40):
            model.step()
        table = model.datacollector.get_model_vars_dataframe()
        self.assertEqual(list(table.columns), ["Activos", "Llegaron", "Esperando", "ViajePromedio"])
        self.assertEqual(len(table), 41)
        last = table.iloc[-1]
        stats = model.stats()
        self.assertEqual(last["Activos"], stats["active"])
        self.assertEqual(last["Llegaron"], stats["arrived"])
        self.assertEqual(last["Esperando"], stats["waiting"])
        self.assertEqual(last["ViajePromedio"], stats["averageTripSteps"])
        self.assertEqual(table.iloc[0]["Activos"], 4)


class ServerStatsTest(unittest.TestCase):
    def setUp(self):
        city_server.model = None
        self.client = city_server.app.test_client()

    def test_get_stats_asks_for_init_first(self):
        answer = self.client.get("/getStats")
        self.assertEqual(answer.status_code, 409)

    def test_update_sends_the_stats_of_the_model(self):
        self.client.post("/init", json={"seed": 3})
        for _ in range(12):
            data = self.client.get("/update").get_json()
        self.assertEqual(data["stats"], city_server.model.stats())
        self.assertEqual(data["stats"]["step"], data["currentStep"])

    def test_get_stats_does_not_advance_the_model(self):
        self.client.post("/init", json={"seed": 3})
        self.client.get("/update")
        stats = self.client.get("/getStats").get_json()
        self.assertEqual(stats, city_server.model.stats())
        self.assertEqual(city_server.model.steps, 1)


if __name__ == "__main__":
    unittest.main()
