// Crea la escena de la ciudad y arranca el loop de dibujo

import { getCity, initModel, update } from './api.ts';
import { CityScene } from './city_scene.ts';

const sleep = (ms: number): Promise<void> => new Promise((resolve) => setTimeout(resolve, ms));

// pide un step al servidor, lo anima y espera lo que falte para el siguiente, hasta que la simulacion se detenga
async function runSimulation(scene: CityScene): Promise<void> {
    let running = true;
    while (running) {
        const started = performance.now();
        const data = await update();
        scene.applyUpdate(data, performance.now());
        running = data.running;
        await sleep(Math.max(0, scene.stepDuration - (performance.now() - started)));
    }
}

async function loadCity(scene: CityScene): Promise<void> {
    try {
        await initModel();
        scene.setCity(await getCity());
        await runSimulation(scene);
    } catch (error) {
        console.error(error);
    }
}

function main(): void {
    const canvas = document.querySelector<HTMLCanvasElement>('#canvas');
    if (!canvas) throw new Error('No se encontró el canvas');
    const gl = canvas.getContext('webgl2');
    if (!gl) throw new Error('Este navegador no soporta WebGL2');

    const scene = new CityScene(gl);
    scene.setupUI();
    requestAnimationFrame(scene.draw);
    loadCity(scene);
}

main();
