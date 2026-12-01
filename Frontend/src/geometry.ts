// Funciones para preparar los modelos OBJ antes de dibujarlos

import type * as twgl from 'twgl-base.js';
import type { ObjArrays } from '../libs/obj_loader.ts';

export type RGB = [number, number, number];
type Vec3Tuple = [number, number, number];

// El shader usa el alfa del color para saber qué parte del modelo está pintando
export const MATERIAL = {
    tint: 0.0,        // carroceria, se pinta con u_tint
    redLamp: 0.2,
    amberLamp: 0.4,
    greenLamp: 0.6,
    glow: 0.8,        // faros y calaveras
    normal: 1.0,
} as const;

// twgl no acepta la interfaz ObjArrays directo, copiandola ya jala
export function toTwglArrays(arrays: ObjArrays): twgl.Arrays {
    return { ...arrays };
}

// Le pone el material (en el alfa) a los vertices que tengan el color kd del .mtl.
// Con recolor tambien se les puede cambiar el color.
// Si no encuentra ninguno truena, casi siempre es porque el kd esta mal copiado.
export function tagMaterial(
    arrays: ObjArrays,
    kd: RGB,
    material: number,
    recolor?: (position: Vec3Tuple) => RGB,
): void {
    const colors = arrays.a_color.data;
    const positions = arrays.a_position.data;
    let tagged = 0;
    // color: 4 valores por vertice, posicion: 3
    for (let i = 0, v = 0; i < colors.length; i += 4, v += 3) {
        const same = Math.abs(colors[i] - kd[0]) < 1e-3
            && Math.abs(colors[i + 1] - kd[1]) < 1e-3
            && Math.abs(colors[i + 2] - kd[2]) < 1e-3;
        if (!same) continue;
        colors[i + 3] = material;
        if (recolor) {
            const [r, g, b] = recolor([positions[v], positions[v + 1], positions[v + 2]]);
            colors[i] = r;
            colors[i + 1] = g;
            colors[i + 2] = b;
        }
        tagged++;
    }
    if (tagged === 0) {
        throw new Error(`Ningún vértice tiene el color Kd ${kd.join(' ')}`);
    }
}
