# Servidor Flask que une el modelo de Mesa con la visualizacion en WebGL
# Basado en el servidor del proyecto base de Octavio Navarro (2024)
# Las rutas estan explicadas en el informe, seccion 5.2
# Se corre desde Backend/: python city_server.py

import os
from threading import Lock

from flask import Flask, jsonify, request
from flask_cors import CORS

from traffic_base.model import CityModel

app = Flask("Traffic simulation")
CORS(app, origins=["http://localhost:5173", "http://127.0.0.1:5173/api"])

model = None
# solo se prende al correr este archivo, asi las pruebas no le mandan nada al contest site
REPORT_ATTEMPTS = False
# para que dos peticiones no muevan el modelo al mismo tiempo
model_lock = Lock()


def parse_options(params):
    """Pasa el cuerpo de /init a los parametros de CityModel, truena con ValueError si algo no sirve."""
    if not isinstance(params, dict):
        raise ValueError("el cuerpo no es un objeto")
    options = {
        "seed": int(params.get("seed", 42)),
        "spawn_interval": int(params.get("spawnInterval", 10)),
        "smart_lights": params.get("smartLights", True),
        "traffic_aware_routing": params.get("trafficAwareRouting", True),
        "max_steps": None if params.get("maxSteps") is None else int(params["maxSteps"]),
    }
    if options["spawn_interval"] < 1 or (options["max_steps"] is not None and options["max_steps"] < 1):
        raise ValueError("spawnInterval y maxSteps tienen que ser 1 o mas")
    if not isinstance(options["smart_lights"], bool) or not isinstance(options["traffic_aware_routing"], bool):
        raise ValueError("smartLights y trafficAwareRouting tienen que ser true o false")
    return options


def model_missing():
    return jsonify({"message": "Primero llama a /init"}), 409


def cars_payload():
    return [
        {
            "id": str(car.unique_id),
            "x": car.position[0],
            "z": car.position[1],
            "direction": car.direction,
            "state": car.state.value,
            "destination": {"x": car.destination[0], "z": car.destination[1]},
        }
        for car in model.cars
    ]


def lights_payload():
    return [{"id": group.group_id, "state": group.state.value} for group in model.groups]


@app.route("/init", methods=["POST"])
def init_model():
    global model
    try:
        options = parse_options(request.get_json(silent=True) or {})
    except (TypeError, ValueError):
        return jsonify({"message": "Parámetros inválidos"}), 400
    with model_lock:
        model = CityModel(**options, report_attempt=REPORT_ATTEMPTS)
    return jsonify({"message": "Modelo creado", "width": model.width, "height": model.height, "options": options})


# cambia cada cuantos steps salen coches sin reiniciar, cuenta desde el siguiente step
@app.route("/config", methods=["POST"])
def config_model():
    if model is None:
        return model_missing()
    try:
        spawn_interval = int(request.get_json(silent=True)["spawnInterval"])
    except (TypeError, KeyError, ValueError):
        return jsonify({"message": "Parámetros inválidos"}), 400
    if spawn_interval < 1:
        return jsonify({"message": "Parámetros inválidos"}), 400
    with model_lock:
        model.spawn_interval = spawn_interval
    return jsonify({"spawnInterval": spawn_interval})


@app.route("/getCity", methods=["GET"])
def get_city():
    if model is None:
        return model_missing()
    layout = model.layout
    return jsonify({
        "width": model.width,
        "height": model.height,
        "roads": [
            {"x": x, "z": z, "direction": direction, "isLight": (x, z) in layout.lights}
            for (x, z), direction in sorted(layout.roads.items())
        ],
        "obstacles": [{"x": x, "z": z} for x, z in sorted(layout.obstacles)],
        "destinations": [{"x": x, "z": z} for x, z in sorted(layout.destinations)],
        "spawnPoints": [{"x": x, "z": z} for x, z in layout.spawn_points],
        "lightGroups": [
            {
                "id": group.group_id,
                "direction": group.direction,
                "cells": [{"x": light.cell.coordinate[0], "z": light.cell.coordinate[1]} for light in group.lights],
                "state": group.state.value,
            }
            for group in model.groups
        ],
    })


@app.route("/update", methods=["GET"])
def update_model():
    if model is None:
        return model_missing()
    with model_lock:
        if model.running:
            model.step()
        return jsonify({
            "currentStep": model.steps,
            "running": model.running,
            "cars": cars_payload(),
            "lights": lights_payload(),
            "stats": model.stats(),
        })


@app.route("/getCars", methods=["GET"])
def get_cars():
    if model is None:
        return model_missing()
    with model_lock:
        return jsonify({"cars": cars_payload()})


@app.route("/getLights", methods=["GET"])
def get_lights():
    if model is None:
        return model_missing()
    with model_lock:
        return jsonify({"lights": lights_payload()})



@app.route("/getStats", methods=["GET"])
def get_stats():
    if model is None:
        return model_missing()
    with model_lock:
        return jsonify(model.stats())

if __name__ == "__main__":
    REPORT_ATTEMPTS = True
    host = os.environ.get("FLASK_HOST", "localhost")
    port = int(os.environ.get("FLASK_PORT", "8585"))
    debug = os.environ.get("FLASK_DEBUG", "false").lower() in ("1", "true", "yes")
    app.run(host=host, port=port, debug=debug)
