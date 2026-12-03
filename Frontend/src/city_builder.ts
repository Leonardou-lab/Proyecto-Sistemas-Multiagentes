import type { Mat4 } from '../libs/3d-lib.ts';
import type { CityData, Direction, GridCell, RoadCell } from './api.ts';
import { MeshBuilder, placement, transformPoint, type MeshArrays, type RGB, type Vec3Tuple } from './geometry.ts';

export const ROAD_Y = 0.02;
export const SIDEWALK_Y = 0.07;
const MARK_Y = ROAD_Y + 0.002;
const GROUND_MARGIN = 2.5;
const ARROW_EVERY = 4;

export const CITY_COLORS = {
    ground: [0.16, 0.2, 0.17] as RGB,
    asphalt: [0.15, 0.155, 0.17] as RGB,
    asphaltLight: [0.18, 0.185, 0.2] as RGB,
    laneDash: [0.85, 0.85, 0.8] as RGB,
    median: [0.92, 0.72, 0.2] as RGB,
    stopLine: [0.95, 0.95, 0.92] as RGB,
    arrow: [0.55, 0.56, 0.6] as RGB,
    sidewalk: [0.5, 0.5, 0.49] as RGB,
};

const OPPOSITE: Record<Direction, Direction> = { Up: 'Down', Down: 'Up', Left: 'Right', Right: 'Left' };

export interface BuiltCity {
    base: MeshArrays;
    center: Vec3Tuple;
}

export class CityFrame {
    readonly width: number;
    readonly height: number;

    constructor(width: number, height: number) {
        this.width = width;
        this.height = height;
    }

    toWorld(cell: GridCell, y = 0): Vec3Tuple {
        return [cell.x, y, this.height - 1 - cell.z];
    }

    static direction(direction: Direction): Vec3Tuple {
        switch (direction) {
            case 'Right': return [1, 0, 0];
            case 'Left': return [-1, 0, 0];
            case 'Up': return [0, 0, -1];
            case 'Down': return [0, 0, 1];
        }
    }

    static yaw(forward: Vec3Tuple): number {
        return Math.atan2(-forward[2], forward[0]);
    }
}

const key = (x: number, z: number): string => `${x},${z}`;

export function buildCity(city: CityData): BuiltCity {
    const frame = new CityFrame(city.width, city.height);
    const roads = new Map(city.roads.map((road) => [key(road.x, road.z), road]));
    const mesh = new MeshBuilder();
    addGround(mesh, frame);
    for (const road of city.roads) addRoadCell(mesh, frame, road, roads);
    for (const cell of [...city.obstacles, ...city.destinations]) addSidewalk(mesh, frame, cell);
    return {
        base: mesh.toArrays(),
        center: [(city.width - 1) / 2, 0, (city.height - 1) / 2],
    };
}

function addGround(mesh: MeshBuilder, frame: CityFrame): void {
    const low = -0.5 - GROUND_MARGIN;
    mesh.box([low, -0.3, low], [frame.width - 0.5 + GROUND_MARGIN, 0, frame.height - 0.5 + GROUND_MARGIN], CITY_COLORS.ground);
}

//una celda de calle, el asfalto y sus marcas,
//la raya va en la orilla derecha del carril, blanca punteada si el de al lado va igual y amarilla si va al reves,
//en los semaforos va la linea de alto en la orilla por donde entran los coches,
//y en los tramos rectos una flecha cada cuatro celdas, girada hacia donde va la calle
function addRoadCell(mesh: MeshBuilder, frame: CityFrame, road: RoadCell, roads: Map<string, RoadCell>): void {
    const [x, , z] = frame.toWorld(road);
    const shade = (road.x + road.z) % 2 === 0 ? CITY_COLORS.asphalt : CITY_COLORS.asphaltLight;
    mesh.quad([x - 0.5, ROAD_Y, z - 0.5], [x + 0.5, ROAD_Y, z - 0.5], [x + 0.5, ROAD_Y, z + 0.5], [x - 0.5, ROAD_Y, z + 0.5], [0, 1, 0], shade);

    const forward = CityFrame.direction(road.direction);
    const right: Vec3Tuple = [-forward[2], 0, forward[0]];
    const yaw = CityFrame.yaw(forward);

    const neighbor = roads.get(key(road.x + right[0], road.z - right[2]));
    if (neighbor?.direction === road.direction) {
        addFlatRect(mesh, placement(x + right[0] * 0.5, MARK_Y, z + right[2] * 0.5, yaw), 0.42, 0.035, CITY_COLORS.laneDash);
    } else if (neighbor && neighbor.direction === OPPOSITE[road.direction]) {
        addFlatRect(mesh, placement(x + right[0] * 0.5, MARK_Y, z + right[2] * 0.5, yaw), 1.0, 0.05, CITY_COLORS.median);
    }

    if (road.isLight) {
        addFlatRect(mesh, placement(x - forward[0] * 0.44, MARK_Y, z - forward[2] * 0.44, yaw), 0.07, 0.92, CITY_COLORS.stopLine);
        return;
    }

    const behind = roads.get(key(road.x - forward[0], road.z + forward[2]));
    const ahead = roads.get(key(road.x + forward[0], road.z - forward[2]));
    const straight = behind?.direction === road.direction && ahead?.direction === road.direction;
    if (straight && (road.x + road.z) % ARROW_EVERY === 0) {
        addArrow(mesh, placement(x, MARK_Y, z, yaw));
    }
}

function addFlatRect(mesh: MeshBuilder, world: Mat4, length: number, width: number, color: RGB): void {
    const corners: Vec3Tuple[] = [[-length / 2, 0, -width / 2], [length / 2, 0, -width / 2], [length / 2, 0, width / 2], [-length / 2, 0, width / 2]];
    const [a, b, c, d] = corners.map((corner) => transformPoint(world, corner));
    mesh.quad(a, b, c, d, [0, 1, 0], color);
}

function addArrow(mesh: MeshBuilder, world: Mat4): void {
    const local: Vec3Tuple[] = [
        [-0.28, 0, -0.045], [0.06, 0, -0.045], [0.06, 0, 0.045], [-0.28, 0, 0.045],
        [0.06, 0, -0.14], [0.3, 0, 0], [0.06, 0, 0.14],
    ];
    const p = local.map((point) => transformPoint(world, point));
    mesh.quad(p[0], p[1], p[2], p[3], [0, 1, 0], CITY_COLORS.arrow);
    mesh.triangle(p[4], p[5], p[6], [0, 1, 0], CITY_COLORS.arrow);
}

function addSidewalk(mesh: MeshBuilder, frame: CityFrame, cell: GridCell): void {
    const [x, , z] = frame.toWorld(cell);
    mesh.box([x - 0.5, 0, z - 0.5], [x + 0.5, SIDEWALK_Y, z + 0.5], CITY_COLORS.sidewalk);
}
