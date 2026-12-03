#version 300 es
// Fragment shader de la ciudad: modelo de Phong (ambiente + difusa + especular)
// con una luz direccional (la luna) y varias luces puntuales (los semáforos).
//
// El canal alfa del color de cada vértice indica el papel del material:
//   0.0 carrocería (se pinta con u_tint)   0.2 lámpara roja
//   0.4 lámpara ámbar                     0.6 lámpara verde
//   0.8 faro o calavera (emite de noche)  1.0 material normal
precision highp float;

#define MAX_POINT_LIGHTS 32

in vec3 v_normal;
in vec3 v_worldPosition;
in vec4 v_color;

// Escena
uniform vec3 u_viewWorldPosition;
uniform vec4 u_ambientLight;
uniform vec3 u_moonDirection;          // hacia dónde viaja la luz de la luna
uniform vec4 u_moonColor;
uniform int u_numPointLights;
uniform vec3 u_pointLightPosition[MAX_POINT_LIGHTS];
uniform vec4 u_pointLightColor[MAX_POINT_LIGHTS];
uniform float u_pointLightRange;
uniform float u_night;                 // 0 = tarde, 1 = noche cerrada
uniform vec4 u_fogColor;

// Objeto
uniform vec4 u_tint;
uniform int u_lampState;               // 1 rojo, 2 ámbar, 3 verde, 0 ninguno
uniform float u_shininess;
uniform float u_specularStrength;
uniform vec4 u_emissive;
uniform int u_windows;                 // 1 = dibujar ventanas (edificios)

out vec4 outColor;

float hash(vec3 p) {
    p = fract(p * 0.3183099 + 0.1);
    p *= 17.0;
    return fract(p.x * p.y * p.z * (p.x + p.y + p.z));
}

// Término difuso + especular de Phong para una luz (fórmulas de la actividad
// 07_phong del curso: R = 2(N*L)N - L).
vec3 phong(vec3 N, vec3 V, vec3 L, vec3 lightColor, vec3 albedo) {
    float lambert = max(dot(N, L), 0.0);
    vec3 R = 2.0 * dot(N, L) * N - L;
    float specular = lambert > 0.0 ? pow(max(dot(R, V), 0.0), u_shininess) : 0.0;
    return lambert * albedo * lightColor + specular * u_specularStrength * lightColor;
}

// Ventanas procedurales en las fachadas de los edificios.
vec3 windowColor(vec3 N, vec3 albedo, out float glow) {
    glow = 0.0;
    if (abs(N.y) > 0.5) {
        return albedo * 0.85;                       // azotea
    }
    float along = abs(N.x) > 0.5 ? v_worldPosition.z : v_worldPosition.x;
    vec2 grid = vec2(along * 4.0, v_worldPosition.y * 5.0);
    vec2 cell = fract(grid);
    bool isWindow = cell.x > 0.22 && cell.x < 0.78 && cell.y > 0.3 && cell.y < 0.8
        && v_worldPosition.y > 0.22;
    if (!isWindow) {
        return albedo;
    }
    float lit = hash(vec3(floor(grid), sign(N.x) + 2.0 * sign(N.z)));
    if (lit > 0.58) {
        glow = 0.35 + 0.65 * u_night;
        return vec3(1.0, 0.82, 0.52);
    }
    return vec3(0.10, 0.13, 0.18);                  // vidrio apagado
}

void main() {
    vec3 N = normalize(v_normal);
    vec3 V = normalize(u_viewWorldPosition - v_worldPosition);
    int code = int(floor(v_color.a * 5.0 + 0.5));

    vec3 albedo = code == 0 ? u_tint.rgb : v_color.rgb;
    float glow = 0.0;

    if (u_windows == 1) {
        albedo = windowColor(N, albedo, glow);
    }

    // Lámparas del semáforo: la del estado actual brilla, las demás se apagan.
    if (code >= 1 && code <= 3 && u_lampState > 0) {
        if (code == u_lampState) {
            outColor = vec4(v_color.rgb * 2.4 + 0.15, 1.0);
            return;
        }
        albedo = v_color.rgb * 0.18;
    }

    vec3 color = u_ambientLight.rgb * albedo;
    color += phong(N, V, normalize(-u_moonDirection), u_moonColor.rgb, albedo);

    for (int i = 0; i < MAX_POINT_LIGHTS; i++) {
        if (i >= u_numPointLights) break;
        vec3 toLight = u_pointLightPosition[i] - v_worldPosition;
        float distance = length(toLight);
        float attenuation = clamp(1.0 - distance / u_pointLightRange, 0.0, 1.0);
        attenuation *= attenuation;
        if (attenuation <= 0.0) continue;
        color += attenuation * phong(N, V, toLight / distance, u_pointLightColor[i].rgb, albedo);
    }

    // Faros y calaveras: emiten más mientras más oscuro está.
    if (code == 4) {
        color += v_color.rgb * (0.4 + 1.4 * u_night);
    }
    color += albedo * glow + u_emissive.rgb;

    // Niebla ligera para dar profundidad.
    float fogAmount = smoothstep(30.0, 85.0, length(u_viewWorldPosition - v_worldPosition));
    color = mix(color, u_fogColor.rgb, fogAmount * 0.6);

    outColor = vec4(color, 1.0);
}
