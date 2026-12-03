#manda el estado de la simulacion al servidor de la competencia del profe,
#los numeros salen de nuestro servidor (city_server.py) mientras la pagina corre la simulacion
#se corre desde Backend/:
#   python send_attempt.py            solo valida el intento (validate_attempt)
#   python send_attempt.py --subir    lo guarda en la competencia (attempt)
import argparse
import datetime
import json
import urllib.error
import urllib.request

SIMULATION_URL = "http://localhost:8585/"
COMPETITION_URL = "http://localhost:5000/api/"
CLASSROOM = None
TEAM_NAME = None
TIMEOUT_SECONDS = 10


def request_json(url, data=None):
    body = None if data is None else json.dumps(data).encode("utf-8")
    request = urllib.request.Request(url, data=body, headers={"Content-Type": "application/json"},
                                     method="GET" if data is None else "POST")
    try:
        with urllib.request.urlopen(request, timeout=TIMEOUT_SECONDS) as response:
            return response.status, json.loads(response.read() or b"null")
    except urllib.error.HTTPError as error:
        with error:
            try:
                return error.code, json.loads(error.read() or b"null")
            except ValueError:
                return error.code, None


def build_attempt(stats, year, classroom, name):
    return {
        "year": year,
        "classroom": classroom,
        "name": name,
        "current_cars": stats["active"],
        "total_arrived": stats["arrived"],
        "total_spawned": stats["spawned"],
    }


#pide las metricas a nuestro servidor, arma el intento y lo manda al api del profe,
#regresa 0 si la competencia contesto 200 y 1 si algo fallo, con un mensaje que dice que hacer
def main(argv=None):
    parser = argparse.ArgumentParser(description="Manda el estado de la simulación al servidor de la competencia")
    parser.add_argument("--salon", type=int, default=CLASSROOM, help="número del salón")
    parser.add_argument("--equipo", default=TEAM_NAME, help="nombre del equipo")
    parser.add_argument("--anio", type=int, default=datetime.date.today().year)
    parser.add_argument("--simulacion", default=SIMULATION_URL, help="dirección de city_server.py")
    parser.add_argument("--api", default=COMPETITION_URL, help="dirección del api de la competencia")
    parser.add_argument("--subir", action="store_true", help="guardar el intento y no solo validarlo")
    args = parser.parse_args(argv)

    if args.salon is None or not args.equipo:
        print("Falta el salón o el nombre del equipo: llena CLASSROOM y TEAM_NAME o usa --salon y --equipo")
        return 1

    try:
        status, stats = request_json(args.simulacion + "getStats")
    except urllib.error.URLError:
        print(f"No se pudo conectar con la simulación en {args.simulacion}. ¿Está corriendo city_server.py?")
        return 1
    if status != 200:
        print("La simulación todavía no empieza: abre la página para que cree el modelo con /init")
        return 1

    attempt = build_attempt(stats, args.anio, args.salon, args.equipo)
    endpoint = "attempt" if args.subir else "validate_attempt"
    print(f"Step {stats['step']}: se manda a {endpoint}", attempt)
    try:
        status, response = request_json(args.api + endpoint, attempt)
    except urllib.error.URLError:
        print(f"No se pudo conectar con el servidor de la competencia en {args.api}")
        return 1

    print("Envío " + ("exitoso" if status == 200 else "fallido") + ", código:", status)
    print("Respuesta:", response)
    return 0 if status == 200 else 1


if __name__ == "__main__":
    raise SystemExit(main())
