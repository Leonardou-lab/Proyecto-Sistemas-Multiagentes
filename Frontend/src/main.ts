const canvas = document.querySelector<HTMLCanvasElement>('#canvas');
if (!canvas) throw new Error('No se encontró el canvas');
const gl = canvas.getContext('webgl2');
if (!gl) throw new Error('Este navegador no soporta WebGL2');
gl.clearColor(0.05, 0.07, 0.12, 1);
gl.clear(gl.COLOR_BUFFER_BIT);
