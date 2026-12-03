// Crea la escena de la ciudad y arranca el loop de dibujo

import GUI from 'lil-gui';
import { getCity, initModel, setSpawnInterval, update, type InitOptions, type Stats } from './api.ts';
import { CityScene } from './city_scene.ts';
import { attachMouseControls } from './controls.ts';

const PAUSE_CHECK_MS = 100;
const MIN_SPEED = 0.5;
const MAX_SPEED = 12;
const SPEED_STEP = 0.5;
const options: InitOptions = { seed: 42, spawnInterval: 10, smartLights: true };
const simulation = { paused: false, generation: 0 };
const shown = { status: 'conectando', step: 0, active: 0, arrived: 0 };

const sleep = (ms: number): Promise<void> => new Promise((resolve) => setTimeout(resolve, ms));

//solo lo que sirve para ver un requisito del reto, el step para ver que salen coches cada 10,
//los coches en la calle, los que llegaron y desaparecieron, y si ya se detuvo porque no caben mas coches,
//desde la pagina la simulacion solo se detiene por eso, el tope de steps solo lo usa el experimento,
//abajo van la velocidad y cada cuantos steps salen coches, se cambian en vivo sin reiniciar para subir o bajar los agentes
function setupDataPanel(scene: CityScene): void {
    const panel = new GUI({ title: 'Datos', autoPlace: false });
    panel.domElement.classList.add('data-panel');
    document.body.appendChild(panel.domElement);
    panel.add(shown, 'status').name('Estado').disable().listen();
    panel.add(shown, 'step').name('Step').disable().listen();
    panel.add(shown, 'active').name('En la calle').disable().listen();
    panel.add(shown, 'arrived').name('Llegaron').disable().listen();
    const speed = { stepsPerSecond: 1000 / scene.stepDuration };
    panel.add(speed, 'stepsPerSecond', MIN_SPEED, MAX_SPEED, SPEED_STEP).name('Velocidad (steps/s)')
        .onChange((value: number) => { scene.stepDuration = 1000 / value; });
    panel.add(options, 'spawnInterval', 1, 20, 1).name('Coches cada (steps)')
        .onFinishChange((value: number) => { setSpawnInterval(value).catch(console.error); });
}

function showStats(stats: Stats): void {
    shown.status = stats.running ? 'corriendo' : 'no caben más coches';
    shown.step = stats.step;
    shown.active = stats.active;
    shown.arrived = stats.arrived;
}

// pide un step al servidor, lo anima y espera lo que falte para el siguiente, hasta que la simulacion se detenga
//si se reinicia la simulacion este ciclo se sale solo, porque el reinicio arranca otro con un numero de generacion nuevo
async function runSimulation(scene: CityScene, generation: number): Promise<void> {
    let running = true;
    while (running && generation === simulation.generation) {
        if (simulation.paused) {
            await sleep(PAUSE_CHECK_MS);
            continue;
        }
        const started = performance.now();
        const data = await update();
        if (generation !== simulation.generation) return;
        scene.applyUpdate(data, performance.now());
        showStats(data.stats);
        running = data.running;
        await sleep(Math.max(0, scene.stepDuration - (performance.now() - started)));
    }
}

async function startSimulation(scene: CityScene, firstTime: boolean): Promise<void> {
    simulation.generation += 1;
    const generation = simulation.generation;
    try {
        await initModel(options);
        if (firstTime) {
            scene.setCity(await getCity());
        }
        scene.clearCars();
        await runSimulation(scene, generation);
    } catch (error) {
        console.error(error);
        shown.status = 'sin servidor';
    }
}

function setupSimulationUI(scene: CityScene): void {
    if (!scene.gui) return;
    const folder = scene.gui.addFolder('Simulación');
    folder.add(simulation, 'paused').name('Pausa');
    folder.add(options, 'smartLights').name('Semáforos inteligentes');
    folder.add(options, 'seed', 0, 999, 1).name('Semilla');
    folder.add({ restart: () => void startSimulation(scene, false) }, 'restart').name('Reiniciar con estos valores');
}

function main(): void {
    const canvas = document.querySelector<HTMLCanvasElement>('#canvas');
    if (!canvas) throw new Error('No se encontró el canvas');
    const gl = canvas.getContext('webgl2');
    if (!gl) throw new Error('Este navegador no soporta WebGL2');

    const scene = new CityScene(gl);
    scene.setupUI();
    setupSimulationUI(scene);
    setupDataPanel(scene);
    attachMouseControls(canvas, scene.camera);
    requestAnimationFrame(scene.draw);
    startSimulation(scene, true);
}

main();
