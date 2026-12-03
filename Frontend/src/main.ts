// Crea la escena de la ciudad y arranca el loop de dibujo

import { getCity, initModel } from './api.ts';
import { CityScene } from './city_scene.ts';

async function loadCity(scene: CityScene): Promise<void> {
    try {
        await initModel();
        scene.setCity(await getCity());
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
    requestAnimationFrame(scene.draw);
    loadCity(scene);
}

main();
