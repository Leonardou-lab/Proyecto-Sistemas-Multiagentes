export const AGENT_SERVER_URI = 'http://localhost:8585/';

export type Direction = 'Up' | 'Down' | 'Left' | 'Right';
export type LightState = 'green' | 'yellow' | 'red';
export type CarState = 'driving' | 'waiting_light' | 'waiting_car' | 'waiting_crossing';

export interface GridCell {
    x: number;
    z: number;
}

export interface RoadCell extends GridCell {
    direction: Direction;
    isLight: boolean;
}

export interface LightGroupData {
    id: number;
    direction: Direction;
    cells: GridCell[];
    state: LightState;
}

export interface CityData {
    width: number;
    height: number;
    roads: RoadCell[];
    obstacles: GridCell[];
    destinations: GridCell[];
    spawnPoints: GridCell[];
    lightGroups: LightGroupData[];
}

export interface CarData extends GridCell {
    id: string;
    direction: Direction;
    state: CarState;
    destination: GridCell;
}

export interface LightData {
    id: number;
    state: LightState;
}

export interface Stats {
    step: number;
    running: boolean;
    stopReason: string | null;
    spawned: number;
    arrived: number;
    active: number;
    waiting: number;
    averageTripSteps: number;
    averageWaitSteps: number;
    laneChanges: number;
    reroutes: number;
    smartLights: boolean;
}

export interface UpdateData {
    currentStep: number;
    running: boolean;
    cars: CarData[];
    lights: LightData[];
    stats: Stats;
}

export interface InitOptions {
    seed?: number;
    spawnInterval?: number;
    smartLights?: boolean;
    trafficAwareRouting?: boolean;
    maxSteps?: number | null;
}

export interface InitResponse {
    message: string;
    width: number;
    height: number;
    options: {
        seed: number;
        spawn_interval: number;
        smart_lights: boolean;
        traffic_aware_routing: boolean;
        max_steps: number | null;
    };
}

//hace la peticion y regresa el json, si algo falla lanza un error que dice la ruta y lo que contesto el servidor,
//asi en la consola se sabe que llamada fallo y por que
async function request<T>(path: string, init?: RequestInit): Promise<T> {
    const url = AGENT_SERVER_URI + path;
    let response: Response;
    try {
        response = await fetch(url, init);
    } catch {
        throw new Error(`No se pudo conectar con el servidor en ${url}. ¿Está corriendo city_server.py?`);
    }
    if (!response.ok) {
        const message = await serverMessage(response);
        throw new Error(`El servidor respondió ${response.status} en /${path}${message ? `: ${message}` : ''}`);
    }
    return response.json() as Promise<T>;
}

async function serverMessage(response: Response): Promise<string | null> {
    try {
        const body = await response.json();
        return typeof body?.message === 'string' ? body.message : null;
    } catch {
        return null;
    }
}

export function initModel(options: InitOptions = {}): Promise<InitResponse> {
    return request('init', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify(options),
    });
}

export function getCity(): Promise<CityData> {
    return request('getCity');
}

export function update(): Promise<UpdateData> {
    return request('update');
}

export function setSpawnInterval(spawnInterval: number): Promise<{ spawnInterval: number }> {
    return request('config', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ spawnInterval }),
    });
}
