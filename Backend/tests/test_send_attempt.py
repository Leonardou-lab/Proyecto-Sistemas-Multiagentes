#pruebas del envio a la competencia, con nuestro servidor de verdad y uno falso que valida como el del profe
import contextlib
import io
import json
import logging
import threading
import unittest
from http.server import BaseHTTPRequestHandler, HTTPServer

from werkzeug.serving import make_server

import city_server
import send_attempt

TEAM = ["--salon", "301", "--equipo", "Equipo de prueba", "--anio", "2026"]


#mismas reglas que validateAttempt del sitio de la competencia (CompetitionSite)
class FakeCompetition(BaseHTTPRequestHandler):
    received = []

    def do_POST(self):
        body = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
        FakeCompetition.received.append((self.path, body))
        types = {"year": int, "classroom": int, "name": str, "current_cars": int, "total_arrived": int}
        valid = all(isinstance(body.get(key), kind) for key, kind in types.items())
        self.send_response(200 if valid else 400)
        self.send_header("Content-Type", "application/json")
        self.end_headers()
        self.wfile.write(json.dumps({"message": "Attempt is valid" if valid else "Invalid parameters"}).encode())

    def log_message(self, *args):
        pass


class SendAttemptTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        logging.getLogger("werkzeug").setLevel(logging.ERROR)
        cls.simulation = make_server("127.0.0.1", 0, city_server.app)
        cls.competition = HTTPServer(("127.0.0.1", 0), FakeCompetition)
        for server in (cls.simulation, cls.competition):
            threading.Thread(target=server.serve_forever, daemon=True).start()
        cls.urls = ["--simulacion", f"http://127.0.0.1:{cls.simulation.server_port}/",
                    "--api", f"http://127.0.0.1:{cls.competition.server_port}/api/"]

    @classmethod
    def tearDownClass(cls):
        for server in (cls.simulation, cls.competition):
            server.shutdown()
            server.server_close()

    def setUp(self):
        city_server.model = None
        FakeCompetition.received = []

    def run_script(self, *extra):
        with contextlib.redirect_stdout(io.StringIO()) as printed:
            code = send_attempt.main([*TEAM, *self.urls, *extra])
        return code, printed.getvalue()

    def start_simulation(self, steps):
        client = city_server.app.test_client()
        client.post("/init", json={"seed": 3, "spawnInterval": 2})
        for _ in range(steps):
            client.get("/update")

    def test_build_attempt_uses_cars_in_the_city_arrived_and_spawned(self):
        stats = {"active": 12, "arrived": 30, "spawned": 42, "step": 80}
        self.assertEqual(send_attempt.build_attempt(stats, 2026, 301, "Equipo"), {
            "year": 2026, "classroom": 301, "name": "Equipo",
            "current_cars": 12, "total_arrived": 30, "total_spawned": 42,
        })

    def test_sends_the_running_simulation_to_validate_attempt(self):
        self.start_simulation(60)
        stats = city_server.model.stats()
        code, printed = self.run_script()
        self.assertEqual(code, 0)
        self.assertIn("Envío exitoso", printed)
        self.assertEqual(FakeCompetition.received, [("/api/validate_attempt", {
            "year": 2026, "classroom": 301, "name": "Equipo de prueba",
            "current_cars": stats["active"], "total_arrived": stats["arrived"], "total_spawned": stats["spawned"],
        })])
        self.assertGreater(stats["arrived"], 0)

    def test_subir_sends_to_attempt(self):
        self.start_simulation(5)
        code, _ = self.run_script("--subir")
        self.assertEqual(code, 0)
        self.assertEqual([path for path, _ in FakeCompetition.received], ["/api/attempt"])

    def test_does_not_send_anything_before_the_simulation_starts(self):
        code, printed = self.run_script()
        self.assertEqual(code, 1)
        self.assertIn("todavía no empieza", printed)
        self.assertEqual(FakeCompetition.received, [])

    def test_asks_for_the_team_before_sending(self):
        self.start_simulation(5)
        with contextlib.redirect_stdout(io.StringIO()) as printed:
            code = send_attempt.main(self.urls)
        self.assertEqual(code, 1)
        self.assertIn("Falta el salón", printed.getvalue())
        self.assertEqual(FakeCompetition.received, [])

    def test_reports_when_the_simulation_server_is_off(self):
        with contextlib.redirect_stdout(io.StringIO()) as printed:
            code = send_attempt.main([*TEAM, "--simulacion", "http://127.0.0.1:9/", "--api", self.urls[3]])
        self.assertEqual(code, 1)
        self.assertIn("¿Está corriendo city_server.py?", printed.getvalue())


if __name__ == "__main__":
    unittest.main()
