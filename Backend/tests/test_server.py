"""
Pruebas del servidor contra el contrato de docs/api.md.
Desde Backend/: python -m unittest discover -s tests -t . -v
"""

import unittest

import city_server

DIRECTIONS = {"Up", "Down", "Left", "Right"}
CAR_STATES = {"driving", "waiting_light", "waiting_car", "waiting_crossing"}
LIGHT_STATES = {"green", "yellow", "red"}
INVALID = "Parámetros inválidos"


class ServerTest(unittest.TestCase):
    def setUp(self):
        city_server.model = None
        self.client = city_server.app.test_client()

    def init(self, body=None):
        return self.client.post("/init", json=body if body is not None else {})

    def test_routes_ask_for_init_first(self):
        for route in ("/getCity", "/update", "/getCars", "/getLights"):
            answer = self.client.get(route)
            self.assertEqual(answer.status_code, 409, route)
            self.assertEqual(answer.get_json(), {"message": "Primero llama a /init"})

    def test_init_without_body_uses_the_contract_defaults(self):
        answer = self.client.post("/init")
        self.assertEqual(answer.status_code, 200)
        data = answer.get_json()
        self.assertEqual(data["message"], "Modelo creado")
        self.assertEqual((data["width"], data["height"]), (36, 35))
        self.assertEqual(data["options"], {
            "seed": 42, "spawn_interval": 10, "smart_lights": True,
            "traffic_aware_routing": True, "max_steps": None,
        })

    def test_init_passes_the_options_to_the_model(self):
        body = {"seed": 3, "spawnInterval": 2, "smartLights": False, "trafficAwareRouting": False, "maxSteps": 50}
        self.assertEqual(self.init(body).status_code, 200)
        model = city_server.model
        self.assertEqual(model.spawn_interval, 2)
        self.assertFalse(model.smart_lights)
        self.assertFalse(model.traffic_aware_routing)
        self.assertEqual(model.max_steps, 50)

    def test_init_with_a_new_seed_replaces_the_model(self):
        self.init({"seed": 1})
        first = city_server.model
        self.init({"seed": 1})
        self.assertIsNot(city_server.model, first)

    def test_invalid_parameters_answer_400_and_keep_the_old_model(self):
        self.init()
        old = city_server.model
        for body in ({"seed": "abc"}, {"seed": None}, {"spawnInterval": 0}, {"smartLights": "false"},
                     {"trafficAwareRouting": 1}, {"maxSteps": "x"}, {"maxSteps": 0}):
            answer = self.init(body)
            self.assertEqual(answer.status_code, 400, body)
            self.assertEqual(answer.get_json(), {"message": INVALID})
            self.assertIs(city_server.model, old)

    def test_get_city_follows_the_contract(self):
        self.init()
        data = self.client.get("/getCity").get_json()
        self.assertEqual((data["width"], data["height"]), (36, 35))
        self.assertEqual(len(data["roads"]), 820)
        self.assertEqual(sum(road["isLight"] for road in data["roads"]), 48)
        self.assertTrue(all(road["direction"] in DIRECTIONS for road in data["roads"]))
        self.assertEqual(len(data["obstacles"]), 414)
        self.assertEqual(len(data["destinations"]), 26)
        self.assertEqual({(c["x"], c["z"]) for c in data["spawnPoints"]}, {(0, 0), (35, 0), (35, 34), (0, 34)})
        groups = data["lightGroups"]
        self.assertEqual(sorted(group["id"] for group in groups), list(range(24)))
        lights = {(road["x"], road["z"]) for road in data["roads"] if road["isLight"]}
        self.assertEqual({(c["x"], c["z"]) for group in groups for c in group["cells"]}, lights)
        for group in groups:
            self.assertIn(group["direction"], DIRECTIONS)
            self.assertIn(group["state"], LIGHT_STATES)

    def test_update_advances_one_step_and_sends_cars_and_lights(self):
        self.init({"seed": 3})
        model = city_server.model
        for step in (1, 2, 3):
            data = self.client.get("/update").get_json()
            self.assertEqual(data["currentStep"], step)
            self.assertTrue(data["running"])
        self.assertEqual(len(data["cars"]), len(model.cars))
        self.assertEqual(len({car["id"] for car in data["cars"]}), len(data["cars"]))
        for car in data["cars"]:
            self.assertIsInstance(car["id"], str)
            self.assertIn(car["state"], CAR_STATES)
            self.assertEqual(car["direction"], model.layout.roads[(car["x"], car["z"])])
            self.assertIn((car["destination"]["x"], car["destination"]["z"]), model.layout.destinations)
        self.assertEqual(len(data["lights"]), 24)
        states = {group.group_id: group.state.value for group in model.groups}
        self.assertEqual({light["id"]: light["state"] for light in data["lights"]}, states)

    def test_each_car_points_the_way_of_its_street(self):
        self.init({"seed": 3})
        roads = city_server.model.layout.roads
        for _ in range(60):
            for car in self.client.get("/update").get_json()["cars"]:
                self.assertEqual(car["direction"], roads[(car["x"], car["z"])], f"coche {car['id']}")

    def test_a_car_keeps_its_id_while_it_moves(self):
        self.init({"seed": 3})
        first = {car["id"]: (car["x"], car["z"]) for car in self.client.get("/update").get_json()["cars"]}
        second = {car["id"]: (car["x"], car["z"]) for car in self.client.get("/update").get_json()["cars"]}
        moved = [car_id for car_id in first if car_id in second and first[car_id] != second[car_id]]
        self.assertTrue(moved)
        graph = city_server.model.graph
        self.assertTrue(all(graph.has_edge(first[car_id], second[car_id]) for car_id in moved))

    def test_get_cars_and_lights_do_not_advance_the_model(self):
        self.init({"seed": 3})
        last = self.client.get("/update").get_json()
        self.assertEqual(self.client.get("/getCars").get_json(), {"cars": last["cars"]})
        self.assertEqual(self.client.get("/getLights").get_json(), {"lights": last["lights"]})
        self.assertEqual(city_server.model.steps, 1)

    def test_update_stops_advancing_after_max_steps(self):
        self.init({"maxSteps": 3})
        steps = [self.client.get("/update").get_json() for _ in range(5)]
        self.assertEqual([data["currentStep"] for data in steps], [1, 2, 3, 3, 3])
        self.assertEqual([data["running"] for data in steps], [True, True, False, False, False])
        self.assertIn("3", city_server.model.stop_reason)

    def test_config_changes_the_spawn_interval_without_restarting(self):
        self.init({"spawnInterval": 10})
        model = city_server.model
        for _ in range(3):
            self.client.get("/update")
        spawned = model.spawned
        answer = self.client.post("/config", json={"spawnInterval": 1})
        self.assertEqual(answer.status_code, 200)
        self.assertEqual(answer.get_json(), {"spawnInterval": 1})
        self.assertIs(city_server.model, model)
        self.assertEqual(model.steps, 3)
        self.client.get("/update")
        self.assertGreater(model.spawned, spawned)

    def test_config_asks_for_init_first(self):
        answer = self.client.post("/config", json={"spawnInterval": 3})
        self.assertEqual(answer.status_code, 409)
        self.assertEqual(answer.get_json(), {"message": "Primero llama a /init"})

    def test_config_with_an_invalid_interval_answers_400_and_keeps_the_old_one(self):
        self.init({"spawnInterval": 4})
        for body in ({}, {"spawnInterval": 0}, {"spawnInterval": "abc"}, {"spawnInterval": None}, []):
            answer = self.client.post("/config", json=body)
            self.assertEqual(answer.status_code, 400, body)
            self.assertEqual(answer.get_json(), {"message": INVALID})
            self.assertEqual(city_server.model.spawn_interval, 4)

    def test_cors_only_allows_the_vite_page(self):
        self.init()
        allowed = self.client.get("/getCity", headers={"Origin": "http://localhost:5173"})
        self.assertEqual(allowed.headers.get("Access-Control-Allow-Origin"), "http://localhost:5173")
        other = self.client.get("/getCity", headers={"Origin": "http://example.com"})
        self.assertIsNone(other.headers.get("Access-Control-Allow-Origin"))


if __name__ == "__main__":
    unittest.main()
