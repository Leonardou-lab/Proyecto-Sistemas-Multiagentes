// Escena de la ciudad. Por ahora solo carga el coche, la rueda y el semaforo
// para probarlos, despues aqui se dibuja lo que manda el servidor.

import * as twgl from 'twgl-base.js';
import GUI from 'lil-gui';
import { M4, V3, type Mat4 } from '../libs/3d-lib.ts';
import { Camera3D } from '../libs/camera3d.ts';
import { Light3D } from '../libs/light3d.ts';
import type { Color } from '../libs/color.ts';
import { ObjLoader, type ObjArrays } from '../libs/obj_loader.ts';
import { Scene } from '../libs/scene_multi_shader.ts';
import { MATERIAL, tagMaterial, toTwglArrays, type RGB, type Vec3Tuple } from './geometry.ts';
import type { CityData, LightState, UpdateData } from './api.ts';
import { buildCity, CityFrame, type StoplightPlacement } from './city_builder.ts';
import { CarFleet } from './car_visual.ts';

import vsCityGLSL from '../assets/shaders/vs_city.glsl?raw';
import fsCityGLSL from '../assets/shaders/fs_city.glsl?raw';
import carObj from '../assets/models/car-2024-301.obj?raw';
import carMtl from '../assets/models/car-2024-301.mtl?raw';
import wheelObj from '../assets/models/wheel.obj?raw';
import stoplightObj from '../assets/models/stoplight_1.obj?raw';
import stoplightMtl from '../assets/models/stoplight_1.mtl?raw';
import sphereObj from '../assets/models/sphere_smooth.obj?raw';

// Kd de los materiales, sacados de los .mtl
const CAR_BODY_KD: RGB = [0.800016, 0.044041, 0.088279];     // CarBodyMat
const CAR_LIGHTS_KD: RGB = [0.8, 0.8, 0.0];                  // CarLightsMat
const RED_LAMP_KD: RGB = [0.800133, 0.0, 0.001273];          // RedLightMat
const AMBER_LAMP_KD: RGB = [0.800007, 0.585838, 0.077558];   // AmberLightMat
const GREEN_LAMP_KD: RGB = [0.042027, 0.800212, 0.246501];   // GreenLightMat

const HEADLIGHT: RGB = [1.0, 0.92, 0.7];
const TAILLIGHT: RGB = [0.9, 0.05, 0.04];
const TIRE: RGB = [0.07, 0.07, 0.08];
const RIM_LIGHT: RGB = [0.75, 0.76, 0.78];
const RIM_DARK: RGB = [0.3, 0.31, 0.33];
const RIM_SLICES = 8;

// el cielo va de la tarde a la noche segun el control de noche, a la mitad queda [0.12, 0.15, 0.22]
const DUSK_SKY: Color = [0.21, 0.26, 0.36, 1];
const NIGHT_SKY: Color = [0.03, 0.04, 0.08, 1];
const NIGHT = 0.5;                  // 0 tarde, 1 noche

// color de la luz de cada semaforo y el numero de lampara que prende el shader (1 rojo, 2 ambar, 3 verde)
const LIGHT_COLORS: Record<LightState, Color> = {
    green: [0.15, 1.0, 0.4, 1],
    yellow: [1.0, 0.62, 0.08, 1],
    red: [1.0, 0.1, 0.06, 1],
};
const LAMP_CODE: Record<LightState, number> = { red: 1, yellow: 2, green: 3 };

interface StoplightVisual extends StoplightPlacement {
    state: LightState;
    light: Light3D;
}
const CITY_CAMERA_DISTANCE = 42;
const CITY_CAMERA_ELEVATION = 0.95;
const MARKER_COLOR: RGB = [0.2, 0.85, 0.9];
const MARKER_SCALE = 0.13;
const MARKER_BOB = 0.06;
const MARKER_BOB_MS = 450;

// Valores de la escena de prueba
const PREVIEW_CAR_TINT: Color = [0.1, 0.32, 0.72, 1];
const PREVIEW_WHEEL_POSITION = V3.create(-6, 1, 5);      // y = 1 para que quede sobre el piso
const PREVIEW_STOPLIGHT_POSITION = V3.create(9, 0, -2);
const PREVIEW_STOPLIGHT_SCALE = 2.5;
const WHEEL_SPEED = 0.002;          // rad por ms
const LAMP_PERIOD_MS = 1000;

// El frente del coche es +X, ahi van los faros blancos y atras las calaveras rojas
function loadCar(): ObjArrays {
    const loader = new ObjLoader();
    loader.loadMtl(carMtl);
    const arrays = loader.loadObj(carObj);
    tagMaterial(arrays, CAR_BODY_KD, MATERIAL.tint);
    tagMaterial(arrays, CAR_LIGHTS_KD, MATERIAL.glow, ([x]) => (x > 0 ? HEADLIGHT : TAILLIGHT));
    return arrays;
}

// La rueda no tiene .mtl, asi que la pintamos aqui.
// El rin va en rebanadas claras y oscuras para que se note que gira.
function loadWheel(): ObjArrays {
    const arrays = new ObjLoader().loadObj(wheelObj);
    const positions = arrays.a_position.data;
    const normals = arrays.a_normal.data;
    const colors = arrays.a_color.data;
    const triangleCount = positions.length / 9;
    for (let t = 0; t < triangleCount; t++) {
        const first = t * 3;
        // el eje es X, asi que los triangulos del rin apuntan a +X o -X
        const isRim = Math.abs(normals[first * 3]) > 0.9;
        let rgb = TIRE;
        if (isRim) {
            // se usa el angulo del triangulo para saber en que rebanada cae
            // (alternar triangulos no sirve porque vienen mezclados de los dos lados)
            let y = 0;
            let z = 0;
            for (let k = 0; k < 3; k++) {
                y += positions[(first + k) * 3 + 1] / 3;
                z += positions[(first + k) * 3 + 2] / 3;
            }
            const angle = Math.atan2(z, y) + Math.PI;
            const slice = Math.floor((angle / (2 * Math.PI)) * RIM_SLICES);
            rgb = slice % 2 === 0 ? RIM_LIGHT : RIM_DARK;
        }
        for (let k = 0; k < 3; k++) {
            colors.splice((first + k) * 4, 3, ...rgb);
        }
    }
    return arrays;
}

// Se marca cada lampara para que el shader prenda solo una
function loadStoplight(): ObjArrays {
    const loader = new ObjLoader();
    loader.loadMtl(stoplightMtl);
    const arrays = loader.loadObj(stoplightObj);
    tagMaterial(arrays, RED_LAMP_KD, MATERIAL.redLamp);
    tagMaterial(arrays, AMBER_LAMP_KD, MATERIAL.amberLamp);
    tagMaterial(arrays, GREEN_LAMP_KD, MATERIAL.greenLamp);
    return arrays;
}

function loadMarker(): ObjArrays {
    const arrays = new ObjLoader().loadObj(sphereObj);
    const colors = arrays.a_color.data;
    for (let i = 0; i < colors.length; i += 4) {
        colors.splice(i, 4, ...MARKER_COLOR, MATERIAL.glow);
    }
    return arrays;
}

export class CityScene extends Scene {
    camera: Camera3D;
    stepDuration = 400;         // ms que tarda en animarse cada step
    // se cambian desde el panel de Escena
    readonly settings = { night: NIGHT, lightIntensity: 1.7, lightRange: 2.8 };
    gui: GUI | null = null;
    private time = 0;
    private hasCity = false;
    private markers: Vec3Tuple[] = [];
    private frame: CityFrame | null = null;
    private readonly fleet = new CarFleet();
    private stoplights: StoplightVisual[] = [];

    constructor(gl: WebGL2RenderingContext) {
        super(gl, { city: { vs: vsCityGLSL, fs: fsCityGLSL } });

        // id, distancia, giro, elevacion, posicion y objetivo
        this.camera = new Camera3D(0, 16, 0.6, 0.3, [0, 0, 0], [1, 1.5, 0]);
        this.camera.setupControls();

        this.addObject('car', 'city', toTwglArrays(loadCar()), [1, 1, 1, 1]);
        this.addObject('wheel', 'city', toTwglArrays(loadWheel()), [1, 1, 1, 1]);
        this.addObject('stoplight', 'city', toTwglArrays(loadStoplight()), [1, 1, 1, 1]);
        this.addObject('marker', 'city', toTwglArrays(loadMarker()), [1, 1, 1, 1]);
    }

    protected render(deltaTime: number): void {
        const { gl } = this;
        this.time += deltaTime;
        twgl.resizeCanvasToDisplaySize(gl.canvas as HTMLCanvasElement);
        gl.viewport(0, 0, gl.canvas.width, gl.canvas.height);

        const sky = this.skyColor();
        gl.clearColor(sky[0], sky[1], sky[2], 1);
        gl.clear(gl.COLOR_BUFFER_BIT | gl.DEPTH_BUFFER_BIT);
        gl.enable(gl.CULL_FACE);
        gl.enable(gl.DEPTH_TEST);

        this.camera.checkKeys();
        const viewProjection = this.camera.setupViewProjection(gl);
        this.setSceneUniforms(sky);
        if (this.hasCity) {
            this.drawMesh('cityBase', M4.identity(), viewProjection, { u_shininess: 12, u_specularStrength: 0.15 });
            this.drawMesh('buildings', M4.identity(), viewProjection, { u_shininess: 20, u_specularStrength: 0.2, u_windows: 1 });
            this.drawMarkers(viewProjection);
            this.drawStoplights(viewProjection);
            this.drawCars(viewProjection);
        } else {
            this.drawPreview(viewProjection);
        }
    }

    setCity(city: CityData): void {
        const built = buildCity(city);
        this.addObject('cityBase', 'city', built.base, [1, 1, 1, 1]);
        this.addObject('buildings', 'city', built.buildings, [1, 1, 1, 1]);
        this.markers = built.destinationMarkers;
        this.frame = new CityFrame(city.width, city.height);
        const states = new Map(city.lightGroups.map((group) => [group.id, group.state]));
        this.stoplights = built.stoplights.map((placement) => {
            const state = states.get(placement.groupId) ?? 'red';
            const color = LIGHT_COLORS[state];
            return { ...placement, state, light: new Light3D(placement.groupId, placement.lightPosition, [0, 0, 0, 1], color, color) };
        });
        this.camera.target = { x: built.center[0], y: 0, z: built.center[2] };
        this.camera.distance = CITY_CAMERA_DISTANCE;
        this.camera.elevation = CITY_CAMERA_ELEVATION;
        this.camera.azimuth = 0;
        this.hasCity = true;
    }

    // crea, mueve o despide los coches segun lo que mando el servidor en este step
    applyUpdate(data: UpdateData, now: number): void {
        if (this.frame) {
            this.fleet.apply(data.cars, this.frame, now, this.stepDuration);
        }
        for (const { id, state } of data.lights) {
            const stoplight = this.stoplights.find((s) => s.groupId === id);
            if (stoplight) stoplight.state = state;
        }
    }

    private drawStoplights(viewProjection: Mat4): void {
        for (const stoplight of this.stoplights) {
            this.drawMesh('stoplight', stoplight.world, viewProjection, {
                u_lampState: LAMP_CODE[stoplight.state], u_shininess: 40, u_specularStrength: 0.4,
            });
        }
    }

    private drawCars(viewProjection: Mat4): void {
        for (const car of this.fleet.update(performance.now())) {
            const body = car.bodyMatrix();
            this.drawMesh('car', body, viewProjection, {
                u_tint: car.color, u_shininess: 90, u_specularStrength: 0.6,
            });
            for (const wheel of car.wheelMatrices(body)) {
                this.drawMesh('wheel', wheel, viewProjection, { u_shininess: 10, u_specularStrength: 0.1 });
            }
        }
    }

    private drawMarkers(viewProjection: Mat4): void {
        const bob = Math.sin(this.time / MARKER_BOB_MS) * MARKER_BOB;
        const scale = M4.scale(V3.create(MARKER_SCALE, MARKER_SCALE, MARKER_SCALE));
        for (const [x, y, z] of this.markers) {
            const world = M4.multiply(M4.translation(V3.create(x, y + bob, z)), scale);
            this.drawMesh('marker', world, viewProjection, { u_shininess: 60 });
        }
    }

    private skyColor(): Color {
        const t = this.settings.night;
        return [0, 1, 2, 3].map((i) => DUSK_SKY[i] + (NIGHT_SKY[i] - DUSK_SKY[i]) * t) as Color;
    }

    // Uniforms que son iguales para todos los objetos,
    // cada semaforo manda una luz puntual del color de su estado, con el brillo y el alcance del panel
    private setSceneUniforms(sky: Color): void {
        const { night, lightIntensity, lightRange } = this.settings;
        const positions: number[] = [];
        const colors: number[] = [];
        for (const stoplight of this.stoplights) {
            const [r, g, b] = LIGHT_COLORS[stoplight.state];
            stoplight.light.setColor([r * lightIntensity, g * lightIntensity, b * lightIntensity, 1]);
            positions.push(...stoplight.light.posArray);
            colors.push(...stoplight.light.diffuse);
        }
        const ambient = 0.4 - 0.3 * night;
        const moon = 0.85 - 0.5 * night;
        const program = this.getProgram('city');
        this.gl.useProgram(program.program);
        twgl.setUniforms(program, {
            u_viewWorldPosition: this.camera.posArray,
            u_ambientLight: [ambient, ambient, ambient * 1.16, 1],
            u_moonDirection: [-0.4, -1.0, -0.55],
            u_moonColor: [moon, moon * 1.05, moon * 1.17, 1],
            u_numPointLights: this.stoplights.length,
            u_pointLightPosition: positions,
            u_pointLightColor: colors,
            u_pointLightRange: lightRange,
            u_night: night,
            u_fogColor: sky,
        });
    }

    // Dibuja un objeto con su matriz de mundo, en extra se cambian los valores default
    private drawMesh(name: string, world: Mat4, viewProjection: Mat4, extra: Record<string, unknown> = {}): void {
        this.drawObject(name, {
            u_world: world,
            u_worldViewProjection: M4.multiply(viewProjection, world),
            u_worldInverseTransform: M4.transpose(M4.inverse(world)),
            u_tint: [1, 1, 1, 1],
            u_lampState: 0,
            u_shininess: 30,
            u_specularStrength: 0.3,
            u_emissive: [0, 0, 0, 0],
            u_windows: 0,
            ...extra,
        });
    }

    // Escena de prueba, luego se cambia por los coches y semaforos de la simulacion
    private drawPreview(viewProjection: Mat4): void {
        // si el coche sale azul (en el mtl es rojo) quiere decir que el tint funciona
        this.drawMesh('car', M4.identity(), viewProjection, {
            u_tint: PREVIEW_CAR_TINT, u_shininess: 90, u_specularStrength: 0.6,
        });

        const wheel = M4.multiply(M4.translation(PREVIEW_WHEEL_POSITION), M4.rotationX(this.time * WHEEL_SPEED));
        this.drawMesh('wheel', wheel, viewProjection, { u_shininess: 10, u_specularStrength: 0.1 });

        // cambia de lampara cada segundo: 1 rojo, 2 ambar, 3 verde
        const lampState = 1 + (Math.floor(this.time / LAMP_PERIOD_MS) % 3);
        const scale = PREVIEW_STOPLIGHT_SCALE;
        const stoplight = M4.multiply(M4.translation(PREVIEW_STOPLIGHT_POSITION), M4.scale(V3.create(scale, scale, scale)));
        this.drawMesh('stoplight', stoplight, viewProjection, {
            u_lampState: lampState, u_shininess: 40, u_specularStrength: 0.4,
        });
    }

    setupUI(): void {
        this.gui = new GUI({ title: 'Controles' });
        const look = this.gui.addFolder('Escena');
        look.add(this.settings, 'night', 0, 1, 0.01).name('Noche');
        look.add(this.settings, 'lightIntensity', 0, 4, 0.1).name('Brillo de semáforos');
        look.add(this.settings, 'lightRange', 1, 6, 0.1).name('Alcance de la luz');
    }
}
