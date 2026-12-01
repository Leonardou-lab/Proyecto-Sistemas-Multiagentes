#version 300 es
// Vertex shader de la ciudad: transforma posiciones y normales al mundo
// para que el fragment shader calcule la iluminación Phong.
in vec4 a_position;
in vec3 a_normal;
in vec4 a_color;

uniform mat4 u_world;
uniform mat4 u_worldInverseTransform;   // transpuesta de la inversa de u_world
uniform mat4 u_worldViewProjection;

out vec3 v_normal;
out vec3 v_worldPosition;
out vec4 v_color;

void main() {
    gl_Position = u_worldViewProjection * a_position;
    v_worldPosition = (u_world * a_position).xyz;
    v_normal = mat3(u_worldInverseTransform) * a_normal;
    v_color = a_color;
}
