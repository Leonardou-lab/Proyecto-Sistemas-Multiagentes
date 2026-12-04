#pruebas del envio al contest site, con un servidor falso que valida como el del profe
import contextlib
import io
import json
import threading
import unittest
from http.server import BaseHTTPRequestHandler, HTTPServer
from unittest import mock

import city_server
from traffic_base import model as model_module
from traffic_base.model import CityModel


#mismas reglas que validateAttempt del sitio de la competencia (CompetitionSite)
class FakeContest(BaseHTTPRequestHandler):
    received = []
    status = None

    def do_POST(self):
        body = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
        FakeContest.received.append((self.path, body))
        types = {"year": int, "classroom": int, "name": str, "current_cars": int, "total_arrived": int}
        valid = all(isinstance(body.get(key), kind) for key, kind in types.items())
        self.send_response(FakeContest.status or (200 if valid else 400))
        self.send_header("Content-Type", "application/json")
        self.end_headers()
        self.wfile.write(json.dumps({"message": "Attempt is valid" if valid else "Invalid parameters"}).encode())

    def log_message(self, *args):
        pass


class ContestTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.server = HTTPServer(("127.0.0.1", 0), FakeContest)
        threading.Thread(target=cls.server.serve_forever, daemon=True).start()
        cls.url = f"http://127.0.0.1:{cls.server.server_port}/api/"

    @classmethod
    def tearDownClass(cls):
        cls.server.shutdown()
        cls.server.server_close()

    def setUp(self):
        FakeContest.received = []
        FakeContest.status = None

    def send(self, stats, url=None):
        with contextlib.redirect_stdout(io.StringIO()):
            return model_module.send_attempt(stats, url or self.url)

    def test_sends_the_real_numbers_validating_first(self):
        stats = {"active": 21, "arrived": 527, "spawned": 548}
        self.assertTrue(self.send(stats))
        self.assertEqual([path for path, _ in FakeContest.received], ["/api/validate_attempt", "/api/attempt"])
        body = FakeContest.received[1][1]
        self.assertEqual((body["current_cars"], body["total_arrived"], body["total_spawned"]), (21, 527, 548))
        self.assertEqual((body["classroom"], body["name"]), (model_module.CONTEST_CLASSROOM, model_module.CONTEST_TEAM))
        self.assertIsInstance(body["year"], int)

    def test_does_not_upload_if_the_validation_fails(self):
        FakeContest.status = 400
        self.assertFalse(self.send({"active": 1, "arrived": 2, "spawned": 3}))
        self.assertEqual([path for path, _ in FakeContest.received], ["/api/validate_attempt"])

    def test_does_not_crash_when_the_contest_site_is_off(self):
        self.assertFalse(self.send({"active": 1, "arrived": 2, "spawned": 3}, "http://127.0.0.1:9/api/"))

    def test_model_sends_once_when_the_simulation_stops(self):
        with mock.patch.object(model_module, "send_attempt") as sender:
            city = CityModel(seed=42, spawn_interval=1, report_attempt=True)
            while city.running:
                city.step()
            city.attempt_thread.join(5)
            final = city.stats()
            city.step()
        sender.assert_called_once_with(final)
        self.assertGreater(final["arrived"], 0)

    def test_model_does_not_send_unless_asked(self):
        with mock.patch.object(model_module, "send_attempt") as sender:
            city = CityModel(seed=1, max_steps=3)
            while city.running:
                city.step()
        sender.assert_not_called()
        self.assertIsNone(city.attempt_thread)

    def test_server_only_reports_when_it_runs_as_a_script(self):
        city_server.model = None
        city_server.app.test_client().post("/init", json={})
        self.assertFalse(city_server.REPORT_ATTEMPTS)
        self.assertFalse(city_server.model.report_attempt)
        with mock.patch.object(city_server, "REPORT_ATTEMPTS", True):
            city_server.app.test_client().post("/init", json={})
        self.assertTrue(city_server.model.report_attempt)


if __name__ == "__main__":
    unittest.main()
