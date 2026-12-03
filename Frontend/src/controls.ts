import type { Camera3D } from '../libs/camera3d.ts';

export const MIN_DISTANCE = 4;
export const MAX_DISTANCE = 60;
const ROTATE_PER_PIXEL = 0.25;
const PAN_PER_PIXEL = 0.06;
const ZOOM_PER_PIXEL = 0.0007;

type OrbitCamera = Pick<Camera3D, 'azimuth' | 'distance' | 'target'>;

//mueve el punto al que ve la camara sobre el piso, el pan() del curso lo mueve hacia arriba y viendo desde arriba no sirve,
//el piso sigue al mouse por eso se resta, y mientras mas lejos esta la camara mas se mueve con el mismo arrastre
export function panOnGround(camera: OrbitCamera, dx: number, dy: number): void {
    const scale = PAN_PER_PIXEL * (camera.distance / 40);
    const s = Math.sin(camera.azimuth);
    const c = Math.cos(camera.azimuth);
    camera.target.x += (-c * dx - s * dy) * scale;
    camera.target.z += (s * dx - c * dy) * scale;
}

export function zoomCamera(camera: Pick<Camera3D, 'distance'>, deltaY: number): void {
    const factor = Math.exp(deltaY * ZOOM_PER_PIXEL);
    camera.distance = Math.min(MAX_DISTANCE, Math.max(MIN_DISTANCE, camera.distance * factor));
}

export function attachMouseControls(canvas: HTMLCanvasElement, camera: Camera3D): void {
    let dragging = false;
    let panning = false;
    let lastX = 0;
    let lastY = 0;

    canvas.addEventListener('contextmenu', (event) => event.preventDefault());

    canvas.addEventListener('pointerdown', (event) => {
        dragging = true;
        panning = event.button === 2 || event.shiftKey;
        lastX = event.clientX;
        lastY = event.clientY;
        canvas.setPointerCapture(event.pointerId);
    });

    canvas.addEventListener('pointermove', (event) => {
        if (!dragging) return;
        const dx = event.clientX - lastX;
        const dy = event.clientY - lastY;
        lastX = event.clientX;
        lastY = event.clientY;
        if (panning) {
            panOnGround(camera, dx, dy);
        } else {
            camera.rotate(-dx * ROTATE_PER_PIXEL, dy * ROTATE_PER_PIXEL);
        }
    });

    const stop = (event: PointerEvent): void => {
        dragging = false;
        if (canvas.hasPointerCapture(event.pointerId)) canvas.releasePointerCapture(event.pointerId);
    };
    canvas.addEventListener('pointerup', stop);
    canvas.addEventListener('pointercancel', stop);

    canvas.addEventListener('wheel', (event) => {
        event.preventDefault();
        zoomCamera(camera, event.deltaY);
    }, { passive: false });
}
