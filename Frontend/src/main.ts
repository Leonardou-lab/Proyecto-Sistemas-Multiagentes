/*
 * Escena de prueba del shader de la ciudad (G03): un cubo que gira, iluminado
 * por la luna y por una luz puntual verde. En G04 se cambia por la escena real.
 */

import * as twgl from 'twgl-base.js';
import { M4, V3 } from '../libs/3d-lib.ts';
import vsGLSL from '../assets/shaders/vs_city.glsl?raw';
import fsGLSL from '../assets/shaders/fs_city.glsl?raw';

const CUBE_SIZE = 2;
const ROTATION_SPEED = 0.0006;   // radianes por milisegundo

// Cubo con 4 vértices por cara, para que cada cara tenga su propia normal.
function cubeArrays(size: number): twgl.Arrays {
    const h = size / 2;
    const faces = [
        { normal: [1, 0, 0], corners: [[h, -h, h], [h, -h, -h], [h, h, -h], [h, h, h]] },
        { normal: [-1, 0, 0], corners: [[-h, -h, -h], [-h, -h, h], [-h, h, h], [-h, h, -h]] },
        { normal: [0, 1, 0], corners: [[-h, h, h], [h, h, h], [h, h, -h], [-h, h, -h]] },
        { normal: [0, -1, 0], corners: [[-h, -h, -h], [h, -h, -h], [h, -h, h], [-h, -h, h]] },
        { normal: [0, 0, 1], corners: [[-h, -h, h], [h, -h, h], [h, h, h], [-h, h, h]] },
        { normal: [0, 0, -1], corners: [[h, -h, -h], [-h, -h, -h], [-h, h, -h], [h, h, -h]] },
    ];
    const position: number[] = [];
    const normal: number[] = [];
    const color: number[] = [];
    const indices: number[] = [];
    faces.forEach((face, i) => {
        face.corners.forEach((corner) => {
            position.push(...corner);
            normal.push(...face.normal);
            color.push(0.75, 0.75, 0.8, 1);   // alfa 1.0 = material normal
        });
        const first = i * 4;
        indices.push(first, first + 1, first + 2, first, first + 2, first + 3);
    });
    return {
        a_position: { numComponents: 3, data: position },
        a_normal: { numComponents: 3, data: normal },
        a_color: { numComponents: 4, data: color },
        indices: { numComponents: 3, data: indices },
    };
}

function main(): void {
    const canvas = document.querySelector<HTMLCanvasElement>('#canvas');
    if (!canvas) throw new Error('No se encontró el canvas');
    const gl = canvas.getContext('webgl2');
    if (!gl) throw new Error('Este navegador no soporta WebGL2');

    const programInfo = twgl.createProgramInfo(gl, [vsGLSL, fsGLSL]);
    const cube = twgl.createBufferInfoFromArrays(gl, cubeArrays(CUBE_SIZE));

    const eye = V3.create(0, 2.5, 5);
    const target = V3.create(0, 0, 0);
    const up = V3.create(0, 1, 0);

    const render = (time: number): void => {
        twgl.resizeCanvasToDisplaySize(canvas);
        gl.viewport(0, 0, gl.canvas.width, gl.canvas.height);
        gl.enable(gl.DEPTH_TEST);
        gl.enable(gl.CULL_FACE);
        gl.clearColor(0.05, 0.07, 0.12, 1);
        gl.clear(gl.COLOR_BUFFER_BIT | gl.DEPTH_BUFFER_BIT);

        const aspect = gl.canvas.width / gl.canvas.height;
        const projection = M4.perspective(Math.PI / 4, aspect, 0.1, 100);
        const view = M4.inverse(M4.lookAt(eye, target, up));
        const viewProjection = M4.multiply(projection, view);
        const world = M4.multiply(M4.rotationY(time * ROTATION_SPEED), M4.rotationX(0.35));

        gl.useProgram(programInfo.program);
        twgl.setBuffersAndAttributes(gl, programInfo, cube);
        twgl.setUniforms(programInfo, {
            // Escena
            u_viewWorldPosition: eye,
            u_ambientLight: [0.15, 0.15, 0.17, 1],
            u_moonDirection: [-0.4, -1.0, -0.55],
            u_moonColor: [0.6, 0.63, 0.7, 1],
            u_numPointLights: 1,
            u_pointLightPosition: [2, 1.2, 1.5],
            u_pointLightColor: [0.2, 1.0, 0.3, 1],
            u_pointLightRange: 4,
            u_night: 0.5,
            u_fogColor: [0.05, 0.07, 0.12, 1],
            // Objeto
            u_world: world,
            u_worldViewProjection: M4.multiply(viewProjection, world),
            u_worldInverseTransform: M4.transpose(M4.inverse(world)),
            u_tint: [1, 1, 1, 1],
            u_lampState: 0,
            u_shininess: 60,
            u_specularStrength: 0.6,
            u_emissive: [0, 0, 0, 0],
            u_windows: 0,
        });
        twgl.drawBufferInfo(gl, cube);
        requestAnimationFrame(render);
    };
    requestAnimationFrame(render);
}

main();
