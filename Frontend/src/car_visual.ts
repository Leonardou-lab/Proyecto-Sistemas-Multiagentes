// Los coches de la visualizacion. El servidor solo dice en que celda esta cada coche en cada step,
// aqui se anima el paso de una celda a la otra.

import { M4, V3, type Mat4 } from '../libs/3d-lib.ts';
import type { Color } from '../libs/color.ts';
import type { CarData } from './api.ts';
import { CityFrame, ROAD_Y } from './city_builder.ts';
import type { Vec3Tuple } from './geometry.ts';

// el coche del OBJ mide 9.4 de largo, con esta escala ocupa 0.8 de una celda
export const CAR_SCALE = 0.085;
// el rumbo termina de girar antes que la posicion, asi la vuelta se ve natural
const TURN_LEAD = 1.6;
// ruedas, en unidades del modelo del coche
const WHEEL_RADIUS = 0.78;
const WHEEL_WIDTH = 0.9;
const WHEEL_OFFSETS: Vec3Tuple[] = [
    [2.95, WHEEL_RADIUS, 2.05],     // delantera izquierda
    [2.95, WHEEL_RADIUS, -2.05],    // delantera derecha
    [-2.75, WHEEL_RADIUS, 2.05],    // trasera izquierda
    [-2.75, WHEEL_RADIUS, -2.05],   // trasera derecha
];
// cuanto pueden voltear las delanteras en una vuelta
const MAX_STEER = 0.55;
const STEER_GAIN = 2.5;

const CAR_COLORS: Color[] = [
    [0.78, 0.1, 0.12, 1], [0.1, 0.32, 0.72, 1], [0.92, 0.92, 0.9, 1], [0.12, 0.12, 0.14, 1],
    [0.95, 0.68, 0.1, 1], [0.15, 0.55, 0.35, 1], [0.55, 0.57, 0.6, 1], [0.45, 0.15, 0.55, 1],
];

const lerp = (a: number, b: number, t: number): number => a + (b - a) * t;

// diferencia entre dos angulos por el camino corto, entre -pi y pi
function shortestAngle(from: number, to: number): number {
    let delta = (to - from) % (Math.PI * 2);
    if (delta > Math.PI) delta -= Math.PI * 2;
    if (delta < -Math.PI) delta += Math.PI * 2;
    return delta;
}

export class CarVisual {
    readonly id: string;
    readonly color: Color;
    position: Vec3Tuple;
    heading: number;
    scale = 0;
    leaving = false;
    wheelAngle = 0;
    steer = 0;

    private from: Vec3Tuple;
    private to: Vec3Tuple;
    private headingFrom: number;
    private headingTo: number;
    private scaleFrom = 0;
    private scaleTo = 1;
    private start: number;
    private duration: number;

    constructor(id: string, position: Vec3Tuple, heading: number, color: Color, now: number, duration: number) {
        this.id = id;
        this.color = color;
        this.position = [...position];
        this.from = [...position];
        this.to = [...position];
        this.heading = heading;
        this.headingFrom = heading;
        this.headingTo = heading;
        this.start = now;
        this.duration = duration;
    }

    // la celda nueva que mando el servidor, se anima desde donde va ahorita
    moveTo(target: Vec3Tuple, now: number, duration: number): void {
        this.from = [...this.position];
        this.to = [...target];
        this.headingFrom = this.heading;
        const dx = target[0] - this.position[0];
        const dz = target[2] - this.position[2];
        if (Math.hypot(dx, dz) > 1e-3) {
            this.headingTo = this.heading + shortestAngle(this.heading, Math.atan2(-dz, dx));
        }
        this.scaleFrom = this.scale;
        this.scaleTo = 1;
        this.start = now;
        this.duration = duration;
    }

    // llego a su destino: se mete al destino y se encoge
    leave(destination: Vec3Tuple, now: number, duration: number): void {
        this.moveTo(destination, now, duration);
        this.scaleTo = 0;
        this.leaving = true;
    }

    get finishedLeaving(): boolean {
        return this.leaving && this.scale <= 0.001;
    }

    update(now: number): void {
        const t = Math.min(Math.max((now - this.start) / this.duration, 0), 1);
        const previous = this.position;
        this.position = [lerp(this.from[0], this.to[0], t), ROAD_Y, lerp(this.from[2], this.to[2], t)];
        this.heading = lerp(this.headingFrom, this.headingTo, Math.min(t * TURN_LEAD, 1));
        this.scale = lerp(this.scaleFrom, this.scaleTo, t);
        const turnLeft = (this.headingTo - this.heading) * STEER_GAIN;
        this.steer = Math.max(-MAX_STEER, Math.min(MAX_STEER, turnLeft));
        // la rueda gira lo que avanzo el coche entre su radio (s = r * angulo)
        const travelled = Math.hypot(this.position[0] - previous[0], this.position[2] - previous[2]);
        this.wheelAngle += travelled / (WHEEL_RADIUS * CAR_SCALE);
    }

    // carroceria = T(posicion) * Ry(rumbo) * S(escala), se aplica de derecha a izquierda
    bodyMatrix(): Mat4 {
        const s = CAR_SCALE * this.scale;
        let world = M4.scale(V3.create(s, s, s));
        world = M4.multiply(M4.rotationY(this.heading), world);
        return M4.multiply(M4.translation(V3.create(...this.position)), world);
    }

    // rueda = carroceria * T(posicion de la rueda) * Ry(direccion) * Ry(90) * Rx(giro) * S(rueda),
    // asi la rueda hereda la posicion y el rumbo del coche,
    // Ry(90) pone el eje de la rueda a lo ancho del coche y Rx positivo la hace rodar hacia adelante,
    // Ry(direccion) solo va en las delanteras para que volteen en las vueltas
    wheelMatrices(body: Mat4): Mat4[] {
        return WHEEL_OFFSETS.map((offset, index) => {
            const isFront = index < 2;
            let local = M4.scale(V3.create(WHEEL_WIDTH * WHEEL_RADIUS, WHEEL_RADIUS, WHEEL_RADIUS));
            local = M4.multiply(M4.rotationX(this.wheelAngle), local);
            local = M4.multiply(M4.rotationY(Math.PI / 2), local);
            if (isFront) {
                local = M4.multiply(M4.rotationY(this.steer), local);
            }
            local = M4.multiply(M4.translation(V3.create(...offset)), local);
            return M4.multiply(body, local);
        });
    }
}

// Todos los coches que se dibujan, se crean, se mueven o se despiden segun el id que manda el servidor.
export class CarFleet {
    private readonly cars = new Map<string, CarVisual>();
    private readonly destinations = new Map<string, Vec3Tuple>();

    get size(): number {
        return this.cars.size;
    }

    clear(): void {
        this.cars.clear();
        this.destinations.clear();
    }

    apply(cars: CarData[], frame: CityFrame, now: number, duration: number): void {
        const seen = new Set<string>();
        for (const car of cars) {
            seen.add(car.id);
            const target = frame.toWorld(car, ROAD_Y);
            this.destinations.set(car.id, frame.toWorld(car.destination, ROAD_Y));
            const existing = this.cars.get(car.id);
            if (existing) {
                existing.moveTo(target, now, duration);
            } else {
                const heading = CityFrame.yaw(CityFrame.direction(car.direction));
                const color = CAR_COLORS[(Number(car.id) || 0) % CAR_COLORS.length];
                const visual = new CarVisual(car.id, target, heading, color, now, duration);
                visual.moveTo(target, now, duration);
                this.cars.set(car.id, visual);
            }
        }
        for (const [id, visual] of this.cars) {
            if (!seen.has(id) && !visual.leaving) {
                visual.leave(this.destinations.get(id) ?? visual.position, now, duration);
            }
        }
    }

    update(now: number): CarVisual[] {
        const visible: CarVisual[] = [];
        for (const [id, visual] of this.cars) {
            visual.update(now);
            if (visual.finishedLeaving) {
                this.cars.delete(id);
                this.destinations.delete(id);
            } else {
                visible.push(visual);
            }
        }
        return visible;
    }
}
