// Funciones para preparar los modelos OBJ antes de dibujarlos

import type * as twgl from 'twgl-base.js';
import type { ObjArrays } from '../libs/obj_loader.ts';
import { M4, V3, type Mat4 } from '../libs/3d-lib.ts';

export type RGB = [number, number, number];
export type Vec3Tuple = [number, number, number];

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

export type MeshArrays = {
    a_position: { numComponents: 3; data: number[] };
    a_normal: { numComponents: 3; data: number[] };
    a_color: { numComponents: 4; data: number[] };
};

export function transformPoint(m: Mat4, p: Vec3Tuple): Vec3Tuple {
    return [
        m[0] * p[0] + m[4] * p[1] + m[8] * p[2] + m[12],
        m[1] * p[0] + m[5] * p[1] + m[9] * p[2] + m[13],
        m[2] * p[0] + m[6] * p[1] + m[10] * p[2] + m[14],
    ];
}

export function placement(x: number, y: number, z: number, yaw: number): Mat4 {
    return M4.multiply(M4.translation(V3.create(x, y, z)), M4.rotationY(yaw));
}

//junta todos los triangulos en un solo arreglo, asi toda la ciudad se dibuja con una sola llamada,
//si los puntos de un triangulo vienen al reves se voltean para que su cara mire hacia la normal,
//si no webgl lo esconderia al quitar las caras de atras
export class MeshBuilder {
    private readonly positions: number[] = [];
    private readonly normals: number[] = [];
    private readonly colors: number[] = [];

    triangle(a: Vec3Tuple, b: Vec3Tuple, c: Vec3Tuple, normal: Vec3Tuple, color: RGB, material: number = MATERIAL.normal): void {
        const ab: Vec3Tuple = [b[0] - a[0], b[1] - a[1], b[2] - a[2]];
        const ac: Vec3Tuple = [c[0] - a[0], c[1] - a[1], c[2] - a[2]];
        const faceNormal: Vec3Tuple = [
            ab[1] * ac[2] - ab[2] * ac[1],
            ab[2] * ac[0] - ab[0] * ac[2],
            ab[0] * ac[1] - ab[1] * ac[0],
        ];
        const facesNormal = faceNormal[0] * normal[0] + faceNormal[1] * normal[1] + faceNormal[2] * normal[2] >= 0;
        for (const point of facesNormal ? [a, b, c] : [a, c, b]) {
            this.positions.push(...point);
            this.normals.push(...normal);
            this.colors.push(...color, material);
        }
    }

    quad(a: Vec3Tuple, b: Vec3Tuple, c: Vec3Tuple, d: Vec3Tuple, normal: Vec3Tuple, color: RGB, material: number = MATERIAL.normal): void {
        this.triangle(a, b, c, normal, color, material);
        this.triangle(a, c, d, normal, color, material);
    }

    box(min: Vec3Tuple, max: Vec3Tuple, color: RGB, material: number = MATERIAL.normal, bottom = false): void {
        const [x0, y0, z0] = min;
        const [x1, y1, z1] = max;
        this.quad([x0, y1, z0], [x1, y1, z0], [x1, y1, z1], [x0, y1, z1], [0, 1, 0], color, material);
        this.quad([x0, y0, z1], [x1, y0, z1], [x1, y1, z1], [x0, y1, z1], [0, 0, 1], color, material);
        this.quad([x0, y0, z0], [x1, y0, z0], [x1, y1, z0], [x0, y1, z0], [0, 0, -1], color, material);
        this.quad([x1, y0, z0], [x1, y0, z1], [x1, y1, z1], [x1, y1, z0], [1, 0, 0], color, material);
        this.quad([x0, y0, z0], [x0, y0, z1], [x0, y1, z1], [x0, y1, z0], [-1, 0, 0], color, material);
        if (bottom) {
            this.quad([x0, y0, z0], [x1, y0, z0], [x1, y0, z1], [x0, y0, z1], [0, -1, 0], color, material);
        }
    }

    toArrays(): MeshArrays {
        return {
            a_position: { numComponents: 3, data: this.positions },
            a_normal: { numComponents: 3, data: this.normals },
            a_color: { numComponents: 4, data: this.colors },
        };
    }
}
