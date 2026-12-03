#experimento, semaforos fijos contra inteligentes
#se corre desde Backend/ con: python experiments.py
#guarda la tabla en docs/resultados.md y las graficas en docs/img/
from __future__ import annotations

import argparse
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np

from traffic_base.agent import CarState
from traffic_base.model import CityModel

DOCS = Path(__file__).resolve().parent.parent / "docs"
SEEDS = (1, 2, 3, 4, 5)
STEPS = 1000
INTERVALS = (10, 5, 3, 2)
HEAT_INTERVAL = 3


def run_once(seed, interval, smart, steps, heat=None):
    model = CityModel(seed=seed, spawn_interval=interval, smart_lights=smart, max_steps=steps)
    while model.running:
        model.step()
        if heat is not None:
            #cada coche detenido suma 1 en su celda, la fila del mapa se invierte para que se vea como el archivo
            for car in model.cars:
                if car.state != CarState.DRIVING:
                    x, y = car.position
                    heat[model.height - 1 - y, x] += 1
    return model


def road_mask(model):
    mask = np.zeros((model.height, model.width), dtype=bool)
    for x, y in model.layout.roads:
        mask[model.height - 1 - y, x] = True
    return mask


#corre todas las combinaciones y promedia las semillas,
#del intervalo del mapa de calor tambien junta los coches detenidos por celda y guarda la serie del datacollector de la primera semilla
def run_experiment(seeds=SEEDS, steps=STEPS, intervals=INTERVALS, heat_interval=HEAT_INTERVAL):
    probe = CityModel(seed=seeds[0])
    rows, heat, series = [], {}, {}
    for interval in intervals:
        for smart in (False, True):
            if interval == heat_interval:
                heat[smart] = np.zeros((probe.height, probe.width))
            runs = []
            for seed in seeds:
                model = run_once(seed, interval, smart, steps, heat.get(smart) if interval == heat_interval else None)
                runs.append(model.stats())
                if interval == heat_interval and seed == seeds[0]:
                    series[smart] = model.datacollector.get_model_vars_dataframe()
            rows.append({
                "interval": interval,
                "smart": smart,
                "arrived": float(np.mean([s["arrived"] for s in runs])),
                "active": float(np.mean([s["active"] for s in runs])),
                "trip": float(np.mean([s["averageTripSteps"] for s in runs])),
                "wait": float(np.mean([s["averageWaitSteps"] for s in runs])),
                "stopped_early": sum(s["step"] < steps for s in runs),
            })
    return rows, heat, series


def markdown_table(rows):
    lines = [
        "| Coches cada | Semáforos | Llegaron | En la calle al final | Viaje | Espera | Se saturó |",
        "|---|---|---|---|---|---|---|",
    ]
    for row in rows:
        lights = "inteligentes" if row["smart"] else "fijos"
        lines.append(
            f"| {row['interval']} steps | {lights} | {row['arrived']:.1f} | {row['active']:.1f} "
            f"| {row['trip']:.1f} | {row['wait']:.1f} | {row['stopped_early']} |"
        )
    return "\n".join(lines) + "\n"


def save_heatmap(heat, roads, interval, path):
    top = max(heat[False].max(), heat[True].max())
    fig, axes = plt.subplots(1, 2, figsize=(12, 5.6), constrained_layout=True)
    cmap = plt.get_cmap("inferno").with_extremes(bad="#9a9a9a")
    for ax, smart in zip(axes, (False, True)):
        image = ax.imshow(np.ma.masked_where(~roads, heat[smart]), cmap=cmap, vmin=0, vmax=top, interpolation="nearest")
        ax.set_title(f"Semáforos {'inteligentes' if smart else 'fijos'}")
        ax.set_xticks([])
        ax.set_yticks([])
    fig.colorbar(image, ax=axes, shrink=0.85, label="steps con coches detenidos en la celda")
    fig.suptitle(f"Dónde se detienen los coches (un coche cada {interval} steps, suma de todas las semillas)")
    fig.savefig(path, dpi=150)
    plt.close(fig)


def save_series(series, interval, path):
    fig, ax = plt.subplots(figsize=(9, 4.5), constrained_layout=True)
    for smart, color in ((False, "#d1495b"), (True, "#2e86ab")):
        ax.plot(series[smart]["Esperando"].to_numpy(), color=color, label=f"semáforos {'inteligentes' if smart else 'fijos'}")
    ax.set_xlabel("step")
    ax.set_ylabel("coches detenidos")
    ax.set_title(f"Coches detenidos en cada step (un coche cada {interval} steps, primera semilla)")
    ax.legend()
    ax.grid(alpha=0.3)
    fig.savefig(path, dpi=150)
    plt.close(fig)


def main(argv=None):
    parser = argparse.ArgumentParser(description="Semáforos fijos contra inteligentes")
    parser.add_argument("--steps", type=int, default=STEPS)
    parser.add_argument("--seeds", type=int, default=len(SEEDS), help="cuántas semillas, empezando en 1")
    parser.add_argument("--out", type=Path, default=DOCS)
    args = parser.parse_args(argv)
    seeds = tuple(range(1, args.seeds + 1))

    rows, heat, series = run_experiment(seeds=seeds, steps=args.steps)
    table = markdown_table(rows)
    print(table)

    images = args.out / "img"
    images.mkdir(parents=True, exist_ok=True)
    save_heatmap(heat, road_mask(CityModel(seed=seeds[0])), HEAT_INTERVAL, images / "mapa_de_calor.png")
    save_series(series, HEAT_INTERVAL, images / "detenidos_por_step.png")
    (args.out / "resultados.md").write_text(
        "# Resultados del experimento\n\n"
        f"Generado con `python experiments.py`: {len(seeds)} semillas, {args.steps} steps por corrida. "
        "Llegaron y En la calle al final son promedios por corrida; Viaje y Espera son promedios en steps "
        "por coche que llegó; Se saturó dice en cuántas corridas ya no cupieron coches antes del final.\n\n"
        + table
        + f"\n![Coches detenidos en cada step](img/detenidos_por_step.png)\n\n"
        f"![Mapa de calor de dónde se detienen los coches](img/mapa_de_calor.png)\n",
        encoding="utf-8",
    )
    print(f"Tabla en {args.out / 'resultados.md'} y gráficas en {images}")


if __name__ == "__main__":
    main()
