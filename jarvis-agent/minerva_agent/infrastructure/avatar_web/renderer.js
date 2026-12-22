// The Minerva orb: one WebGL2 fragment shader draws the core (8 visual families), the
// background, the glow and the rings; a second pass draws the particles. Our own code.
//
// The look comes from a preset (plain data, see minerva_agent/domain/avatar_preset.py) and
// the live picture from frames (state + voice amplitude). Every number eases toward its
// target, so state changes morph instead of jumping.

const FAMILIES = {
  holographic: 0, liquid_glass: 1, particles: 2, circuit: 3, membrane: 4, shards: 5,
  iris: 6, marble: 7, cat_iris: 8,
};
const BACKGROUNDS = { solid: 0, gradient: 1, grid: 2 };
// Speech pace: total level swing per second that counts as "full pace" (lively speech is
// ~5-6 syllables/s with deep peaks), how fast pace follows (1/s)
// and how much faster the orb then turns.
const PACE_FULL_SWING = 10;
const PACE_RATE = 1.2;
const PACE_SPEEDUP = 0.5;

const QUALITY = {
  low: { scale: 0.5, steps: 24, octaves: 3, strands: 110 },
  medium: { scale: 0.75, steps: 40, octaves: 4, strands: 180 },
  high: { scale: 1.0, steps: 64, octaves: 5, strands: 260 },
};
// Form ladder (Stage 10): how fast the form follows its target, in levels per second's
// easing rate. Instant is for daily use; cinematic plays the transformation in phases.
const FORM_RATE = { instant: 9, cinematic: 0.9 };
// States that lift an auto-ascending form one level; ordinary chat never does.
const ASCEND_STATES = new Set(["thinking", "executing", "error"]);
// Auto-reduce: below this share of the wanted frame rate for REDUCE_WINDOWS windows of
// REDUCE_WINDOW_S seconds, particles and bloom are cut one more step (up to 2 steps).
const REDUCE_SHARE = 0.75;
const REDUCE_WINDOW_S = 2;
const REDUCE_WINDOWS = 2;
// What each state does on top of the preset's own per-state speed/glow/scale.
const TRAITS = {
  idle: { hue: 0.0, red: 0, desat: 0, dim: 0, pupil: 0.34, rings: 0.0, shake: 0 },
  listening: { hue: 0.0, red: 0, desat: 0, dim: 0, pupil: 0.46, rings: 0.4, shake: 0 },
  thinking: { hue: 0.65, red: 0, desat: 0, dim: 0, pupil: 0.22, rings: 0.7, shake: 0 },
  speaking: { hue: 0.25, red: 0, desat: 0, dim: 0, pupil: 0.4, rings: 0.3, shake: 0 },
  executing: { hue: 0.4, red: 0, desat: 0, dim: 0, pupil: 0.3, rings: 1.0, shake: 0 },
  error: { hue: 0.0, red: 0.85, desat: 0, dim: 0, pupil: 0.26, rings: 0.2, shake: 1 },
  locked: { hue: 0.0, red: 0, desat: 0.75, dim: 0.45, pupil: 0.2, rings: 0.0, shake: 0 },
};

// The ascended body, shared by the orb pass (head, floor glow), the strand pass (the body
// itself) and the particle pass (particles riding the strands). Figure space: screen
// units / zoom, the core at the origin as the heart. The body is not a solid: it is a few
// hundred strands of light, each a cubic curve, that leave a thin neck, open over wide
// shoulders, fall as arms like a cloak, and gather below the waist into a twisting trail.
// Its shape comes from the preset's body group (uBody*, uRegion), as real geometry inputs.
const FIGURE = `
uniform vec4 uBody0, uBody1, uBody2;  // see bodyUniforms() in the renderer
uniform vec4 uRegion[5];  // per region: stretch, squeeze, twist, inflate
#define B_HEIGHT uBody0.x
#define B_WIDTH uBody0.y
#define B_SHOULDERS uBody0.z
#define B_NECK uBody0.w
#define B_HEAD uBody1.x
#define B_ARM_LEN uBody1.y
#define B_ARM_SPREAD uBody1.z
#define B_ARM_CURVE uBody1.w
#define B_WAIST uBody2.x
#define B_TRAIL_LEN uBody2.y
#define B_TRAIL_TWIST uBody2.z
#define B_HALO uBody2.w
const float FIGURE_SCALE = 0.97;
const float FLOOR_Y = -0.44;
// Regions (head/halo, shoulders/arms, chest, waist, trail): centre height and half span.
const float REGION_Y[5] = float[5](0.31, 0.17, 0.03, -0.17, -0.38);
const float REGION_SPAN[5] = float[5](0.14, 0.09, 0.1, 0.11, 0.16);
float headRadius() { return 0.04 * B_HEAD; }
float headY() { return 0.23 + 0.04 * B_NECK + headRadius(); }
// Regional deformations, blended smoothly between regions; z is a strand's depth, so a
// twist turns the strands around the body's axis and they cross like a rope.
vec2 shape(vec2 p, float z, float armWeight) {
  vec2 q = p;
  for (int i = 0; i < 5; i++) {
    float w = 1.0 - smoothstep(0.0, 1.0, abs(p.y - REGION_Y[i]) / REGION_SPAN[i]);
    if (i == 1) w = max(w, armWeight);
    vec4 r = uRegion[i] * w;
    float dy = p.y - REGION_Y[i];
    q.y += r.x * dy;
    q.x *= 1.0 - r.y;
    float turn = r.z * 0.6 * (dy / REGION_SPAN[i] + 1.0);  // grows upward: strands wind, never fold
    q.x = q.x * cos(turn) + z * sin(turn);
    q += r.w * vec2(q.x, dy) * 0.5;
  }
  return vec2(q.x * B_WIDTH, q.y * B_HEIGHT);
}
vec2 headCenter() { return shape(vec2(0.0, headY()), 0.0, 0.0); }
vec2 trailEnd() { return shape(vec2(0.0, FLOOR_Y * B_TRAIL_LEN + 0.02), 0.0, 0.0); }
// Roughly how wide the body is at height y (for masks only: the strands draw the shape).
float bodyWidth(float y) { return mix(0.06, 0.22, smoothstep(-0.3, 0.1, y)) * B_WIDTH * B_SHOULDERS; }
float strandHash(float u) { return fract(sin(u * 917.31 + 3.7) * 43758.5453); }
vec2 bezier(vec2 a, vec2 b, vec2 c, vec2 d, float t) {
  float s = 1.0 - t;
  return s * s * s * a + 3.0 * s * s * t * b + 3.0 * s * t * t * c + t * t * t * d;
}
// Strand u (0..1, its place in the body) at t (0 start .. 1 end): the point and its
// brightness. asc/full: how far the form has risen (ascended, full presence) 0..1; each
// strand draws itself from its root outward as they rise, and undraws as they fall.
vec3 strandPath(float u, float t, float asc, float full, float phase) {
  float h = strandHash(u);
  float side = u < 0.5 ? -1.0 : 1.0;
  float v = fract(u * 2.0);
  float z = (fract(h * 5.7) - 0.5) * 0.12;
  float flow = sin(t * 6.0 - phase * (0.5 + 0.4 * h) + h * 6.283) * (0.003 + 0.016 * t);
  // Neighbouring strands sway together, like a fabric of light in a slow current.
  flow += sin(t * 3.0 - phase * 0.4 + u * 9.0) * 0.014 * t;
  float neck = headY() - headRadius();
  float sh = B_SHOULDERS;
  float light, delay = h * 0.35, armWeight = 0.0;
  vec2 at;
  if (v < 0.58) {  // body: a neck of strands, rounded shoulders, a ribcage narrowing to the waist, the trail
    float s = v / 0.58;  // 0 centre .. 1 outer edge
    float x0 = side * mix(0.01, 0.25, s) * (0.92 + 0.16 * h) * sh;
    float nx = side * 0.018 * s;
    float top = 0.185 + 0.03 * h - 0.02 * s * s;  // varied, so the shoulder line is soft, not a wire
    vec2 cap = vec2(x0, top - 0.05 * s * s);  // where the strand turns down: outer ones lower, so the shoulder is round
    vec2 waist = vec2(side * (0.012 + 0.06 * s) * B_WAIST, -0.19 - 0.02 * h);
    float twist = sin(h * 6.283 + phase * 0.25) * 0.035 * B_TRAIL_TWIST;
    vec2 end = vec2(twist - side * 0.015 * s * B_TRAIL_TWIST, FLOOR_Y * B_TRAIL_LEN + 0.02);
    if (t < 0.24) {
      at = bezier(vec2(nx, neck), vec2(nx, top + 0.005), vec2(x0 * 0.75, top + 0.01), cap, t / 0.24);
    } else if (t < 0.62) {
      // A ribcage: the sides hold their width down the chest, then pinch into the waist.
      at = bezier(cap, cap + vec2(x0 * 0.06, -0.14), vec2(x0 * 0.72, -0.15), waist, (t - 0.24) / 0.38);
    } else {
      at = bezier(waist, waist + vec2(0.0, -0.07), vec2(end.x * 0.6, -0.32), end, (t - 0.62) / 0.38);
    }
    // The silhouette's own strands (outer) are brighter than the ones crossing the heart.
    light = mix(0.35, 1.0, pow(s, 1.5)) * (1.0 - smoothstep(0.8, 1.0, t) * 0.7);
  } else if (v < 0.86) {  // arms: bundles that curve over the shoulder, fall, and fan out like a cloak
    float s = (v - 0.58) / 0.28;  // 0 inner .. 1 outer strand of the bundle
    float open = (0.8 + 0.2 * full) * B_ARM_SPREAD;
    float outward = (sh - 1.0) * 0.22;
    vec2 a = vec2(side * (0.215 + 0.02 * h) * sh, 0.15 - 0.01 * h);
    vec2 b = vec2(side * (0.3 + outward), 0.1);
    vec2 c = vec2(side * (0.31 + outward + 0.04 * open * s), -0.1);
    vec2 d = vec2(side * (0.3 + outward + (0.06 + 0.3 * s) * open), -0.34 + 0.06 * s);
    b.x = a.x + (b.x - a.x) * B_ARM_CURVE;
    c = a + (c - a) * B_ARM_LEN;
    d = a + (d - a) * B_ARM_LEN;
    c.x += side * 0.05 * (B_ARM_CURVE - 1.0);
    at = bezier(a, b, c, d, t);
    light = 0.75 * (1.0 - smoothstep(0.55, 1.0, t));
    delay = 0.25 + h * 0.3;
    armWeight = 1.0;
  } else {  // halo: arcs of strands behind the head (full presence)
    float s = (v - 0.86) / 0.14;
    float r = (0.075 + 0.11 * s + 0.012 * h) * B_HALO + headRadius() - 0.04;
    float angle = side * mix(-0.12, 1.9 - 0.3 * s, t);
    vec2 arc = vec2(0.0, headY()) + vec2(sin(angle) * r, cos(angle) * r * 0.92 - 0.01);
    float shown = smoothstep(t, t + 0.15, full * 1.2 - h * 0.2) * step(0.01, B_HALO);
    return vec3(shape(arc + flow * 0.4, z, 0.0), 0.45 * shown * (1.0 - smoothstep(0.6, 1.0, t)));
  }
  float shown = smoothstep(t, t + 0.12, (asc - delay) / (1.0 - delay) * 1.15);
  return vec3(shape(vec2(at.x + flow * (side + 0.4), at.y), z * t, armWeight), light * shown);
}
`;

// Body shape controls (Studio + preset "body" group): key, label, min, max, default.
// Same limits and defaults as minerva_agent/domain/avatar_preset.py (the server clamps).
export const BODY_GROUPS = [
  { title: "Proporções", fields: [
    ["height", "Altura", 0.8, 1.2, 1], ["width", "Largura", 0.8, 1.35, 1],
    ["shoulders", "Ombros", 0.75, 1.4, 1], ["neck", "Pescoço", 0.3, 2.5, 1],
    ["head", "Tamanho da cabeça", 0.5, 2, 1], ["waist", "Cintura", 0.4, 2.5, 1],
  ] },
  { title: "Braços", fields: [
    ["armLength", "Comprimento", 0.4, 1.5, 1], ["armSpread", "Abertura", 0, 2, 1], ["armCurve", "Curva", 0, 2, 1],
  ] },
  { title: "Rastro e halo", fields: [
    ["trailLength", "Comprimento do rastro", 0.5, 1.2, 1], ["trailTwist", "Torção do rastro", 0, 3, 1],
    ["halo", "Tamanho do halo", 0, 2, 1],
  ] },
  { title: "Fios", fields: [["density", "Densidade de fios", 0.3, 1.5, 1], ["thickness", "Espessura dos fios", 0.4, 2.5, 1]] },
];
export const BODY_REGIONS = [["head", "Cabeça e halo"], ["shoulders", "Ombros e braços"], ["chest", "Peito"], ["waist", "Cintura"], ["trail", "Rastro"]];
export const REGION_FIELDS = [["stretch", "Esticar", -0.6, 0.6, 0], ["squeeze", "Apertar", -0.6, 0.6, 0], ["twist", "Torcer", -1, 1, 0], ["inflate", "Inflar", -0.6, 0.6, 0]];
const BODY_DEFAULTS = Object.fromEntries(BODY_GROUPS.flatMap((group) => group.fields.map((field) => [field[0], field[4]])));

/** Feeds the preset's body group to a program that includes FIGURE. */
function bodyUniforms(gl, u, body = {}) {
  const v = (key) => body[key] ?? BODY_DEFAULTS[key];
  gl.uniform4f(u.uBody0, v("height"), v("width"), v("shoulders"), v("neck"));
  gl.uniform4f(u.uBody1, v("head"), v("armLength"), v("armSpread"), v("armCurve"));
  gl.uniform4f(u.uBody2, v("waist"), v("trailLength"), v("trailTwist"), v("halo"));
  const regions = BODY_REGIONS.flatMap(([region]) => REGION_FIELDS.map(([key]) => body.regions?.[region]?.[key] ?? 0));
  gl.uniform4fv(u["uRegion[0]"], regions);
}

const VERTEX = `#version 300 es
void main() {
  vec2 corner = vec2(float((gl_VertexID << 1) & 2), float(gl_VertexID & 2));
  gl_Position = vec4(corner * 2.0 - 1.0, 0.0, 1.0);
}`;

const FRAGMENT = `#version 300 es
precision highp float;
uniform vec2 uRes;
uniform float uTime, uPhase, uZoom, uShake;
uniform int uFamily, uBgMode, uSteps, uOctaves, uRings;
uniform vec3 uC1, uC2, uC3, uBg;
uniform float uBright, uBloom, uOpacity, uSize, uWire, uDeform, uAmp, uGlow;
uniform float uDesat, uDim, uPupil, uRingSpin, uRingBoost;
uniform float uForm;  // 0 compact orb .. 3 full presence, eased (form level - 1)
uniform int uShells;
uniform mat3 uRot;
out vec4 outColor;

const float PI = 3.14159265;
const vec3 LIGHT = normalize(vec3(-0.45, 0.65, 0.62));

float hash(vec3 p) {
  p = fract(p * 0.3183099 + 0.1);
  p *= 17.0;
  return fract(p.x * p.y * p.z * (p.x + p.y + p.z));
}
vec3 hash3(vec3 p) { return vec3(hash(p), hash(p + 19.19), hash(p + 47.3)); }
float noise(vec3 x) {
  vec3 i = floor(x), f = fract(x);
  f = f * f * (3.0 - 2.0 * f);
  return mix(mix(mix(hash(i), hash(i + vec3(1, 0, 0)), f.x),
                 mix(hash(i + vec3(0, 1, 0)), hash(i + vec3(1, 1, 0)), f.x), f.y),
             mix(mix(hash(i + vec3(0, 0, 1)), hash(i + vec3(1, 0, 1)), f.x),
                 mix(hash(i + vec3(0, 1, 1)), hash(i + vec3(1, 1, 1)), f.x), f.y), f.z);
}
float fbm(vec3 p) {
  float amplitude = 0.5, sum = 0.0;
  for (int i = 0; i < 6; i++) {
    if (i >= uOctaves) break;
    sum += amplitude * noise(p);
    p = p * 2.03 + vec3(1.7, 9.2, 3.1);
    amplitude *= 0.5;
  }
  return sum;
}
float radius() { return uSize * 0.6 * (1.0 + 0.07 * uAmp); }
float map(vec3 p) {
  float d = length(p) - radius();
  if (uDeform > 0.001) {
    vec3 q = uRot * p;
    d -= uDeform * 0.13 * (fbm(q * 1.7 + vec3(0.0, 0.0, uPhase * 0.3)) - 0.45) * (1.0 + uAmp * 1.8);
  }
  return d;
}
vec3 normalAt(vec3 p) {
  const vec2 k = vec2(1.0, -1.0);
  const float e = 0.002;
  return normalize(k.xyy * map(p + k.xyy * e) + k.yyx * map(p + k.yyx * e) +
                   k.yxy * map(p + k.yxy * e) + k.xxx * map(p + k.xxx * e));
}
float gridLine(float x, float width) { return 1.0 - smoothstep(0.0, width, 0.5 - abs(fract(x) - 0.5)); }
${FIGURE}

// The ascended form, the parts this pass draws: the head orb, the glow on the floor under
// the trail and a barely-there grid. The body itself is the strand pass. Returns the light
// (rgb) and roughly how much body covers the pixel (a), so orbits can pass behind it.
vec4 ascension(vec2 uv, float e2, float e3) {
  vec2 p = uv / (uZoom * FIGURE_SCALE);
  vec3 edgeCol = mix(uC1, uC3, 0.3);
  vec3 hot = mix(uC3, vec3(1.0), 0.6);
  // Head: a small bright orb, white at its center, with a soft green-cyan glow.
  vec2 hp = p - headCenter();
  float hr = length(hp) / (headRadius() * (1.0 + uRegion[0].w * 0.8));
  float hz = sqrt(max(1.0 - hr * hr, 0.0));
  float headIn = 1.0 - smoothstep(0.85, 1.1, hr);
  vec3 head = (hot * (0.15 + 0.85 * pow(hz, 4.0)) + edgeCol * pow(1.0 - hz, 2.0) * 0.6) * headIn
            + edgeCol * exp(-max(hr - 1.0, 0.0) * 1.6) * 0.22 * (1.0 - headIn);
  // A pool of light where the trail meets the floor, like a reflection.
  vec2 f = (p - trailEnd()) * vec2(1.0, 6.0);
  float pool = exp(-length(f) * 6.0) * 0.9 + exp(-length(f) * 2.2) * 0.16;
  vec3 col = head * smoothstep(0.2, 0.7, e2) + edgeCol * pool * smoothstep(0.5, 1.0, e2) * (0.6 + 0.4 * e3);
  if (e3 > 0.0 && uv.y < -0.3) {
    float far = 0.32 / (-uv.y);
    vec2 g = vec2(uv.x * far, far + uPhase * 0.05);
    col += uC1 * max(gridLine(g.x * 3.0, 0.02), gridLine(g.y * 3.0, 0.02)) * 0.04 * e3 * exp(-far * 0.5);
  }
  float body = (1.0 - smoothstep(-0.03, 0.03, abs(p.x) - bodyWidth(p.y))) * smoothstep(trailEnd().y, 0.0, p.y)
             * step(p.y, 0.22);
  return vec4(col * (1.0 + uAmp * 0.6), body * e2);
}

vec3 background(vec2 uv) {
  vec3 base = uBg;
  if (uBgMode >= 1) {
    float r = length(uv);
    base = mix(uBg * 1.8 + uC1 * 0.035, uBg * 0.55, smoothstep(0.0, 1.1, r));
  }
  if (uBgMode == 2 && uv.y < -0.08) {
    float depth = 0.35 / (-uv.y);
    vec2 floorUv = vec2(uv.x * depth, depth + uPhase * 0.15);
    float lines = max(gridLine(floorUv.x * 2.0, 0.03), gridLine(floorUv.y * 2.0, 0.03));
    base += uC1 * lines * 0.22 * exp(-depth * 0.45) * (1.0 - 0.85 * clamp(uForm - 1.0, 0.0, 1.0));
  }
  // Ascended, the space around the figure turns dark navy with small, slowly twinkling stars.
  float asc = clamp(uForm - 1.0, 0.0, 1.0);
  if (asc > 0.0) {
    base = mix(base, vec3(0.006, 0.012, 0.03), 0.75 * asc);
    vec2 g = uv * 230.0;
    float seed = hash(vec3(floor(g), 3.0));
    float star = step(0.986, seed) * smoothstep(0.4, 0.0, length(fract(g) - 0.5));
    base += vec3(0.75, 0.9, 1.0) * star * (0.55 + 0.45 * sin(uTime * 1.5 + seed * 60.0)) * 0.4 * asc;
  }
  return base;
}

vec4 shadeSurface(vec3 p, vec3 n, vec3 rd, vec2 uv) {
  vec3 nq = uRot * n;
  vec3 q = uRot * p;
  float fres = pow(1.0 - max(dot(n, -rd), 0.0), 2.6);
  float diffuse = max(dot(n, LIGHT), 0.0);
  float spec = pow(max(dot(reflect(rd, n), LIGHT), 0.0), 48.0);
  vec3 col;
  float alpha = 1.0;
  if (uFamily == 0) {  // holographic orb
    float swirl = fbm(nq * 3.0 + vec3(0.0, uPhase * 0.4, 0.0));
    float bands = smoothstep(0.55, 0.9, fbm(nq * 6.0 - uPhase * 0.3));
    float scan = 0.65 + 0.35 * sin(p.y * 150.0 - uPhase * 6.0);
    col = mix(uC2, uC1, swirl) * 0.4 * scan + uC1 * bands * 0.7 + uC3 * fres * 1.7;
    alpha = clamp(0.28 + fres * 0.95 + bands * 0.3, 0.0, 1.0);
  } else if (uFamily == 1) {  // liquid glass
    vec2 bend = n.xy * 0.2 * (1.0 + uAmp);
    vec3 seen = vec3(background(uv + bend + vec2(0.006, 0.0)).r, background(uv + bend).g,
                     background(uv + bend - vec2(0.006, 0.0)).b);
    float caustic = pow(fbm(nq * 4.0 + uPhase * 0.35), 3.0) * 3.2;
    col = seen * mix(vec3(1.0), uC1, 0.4) * 1.3 + uC2 * caustic * 0.55 + uC3 * spec * 2.0 + uC1 * fres * 1.1;
    alpha = 0.93;
  } else if (uFamily == 2) {  // particle sphere: the points draw it, the core only glows
    col = uC1 * fres * 0.5 + uC2 * 0.06;
    alpha = 0.12 + fres * 0.35;
  } else if (uFamily == 3) {  // circuit
    vec2 sp = vec2(atan(nq.z, nq.x) / (2.0 * PI) + 0.5, acos(clamp(nq.y, -1.0, 1.0)) / PI);
    vec2 g = sp * vec2(48.0, 24.0);
    vec2 cell = floor(g), f = fract(g);
    float h = hash(vec3(cell, 1.0));
    float along = h > 0.45 ? 1.0 - smoothstep(0.0, 0.09, abs(f.y - 0.5)) : 0.0;
    float across = fract(h * 7.0) > 0.55 ? 1.0 - smoothstep(0.0, 0.09, abs(f.x - 0.5)) : 0.0;
    float trace = max(along, across);
    float node = (1.0 - smoothstep(0.12, 0.2, length(f - 0.5))) * step(0.82, fract(h * 13.0));
    float pulse = pow(fract(sp.x * 3.0 + sp.y * 2.0 - uPhase * 0.35 + h), 14.0);
    col = uC2 * 0.1 * (0.4 + diffuse) + uC1 * trace * 0.95 + uC3 * node * 1.5 + uC3 * trace * pulse * 2.4 + uC1 * fres * 0.8;
  } else if (uFamily == 4) {  // membrane
    float r = fbm(nq * 3.0 + vec3(uPhase * 0.15));
    float veins = pow(1.0 - abs(r * 2.0 - 1.0), 8.0);
    float inner = pow(1.0 - fres, 1.5);
    col = uC2 * 0.55 * inner + uC1 * veins * 1.4 + uC3 * pow(fres, 1.5) * 1.1 +
          uC1 * 0.12 * (0.5 + 0.5 * sin(uPhase * 2.0));
    alpha = 0.86 + fres * 0.14;
  } else if (uFamily == 5) {  // shards
    vec3 c = nq * 5.0, ic = floor(c), bestPoint = vec3(0.0);
    float best = 9.0, second = 9.0;
    for (int x = -1; x <= 1; x++) for (int y = -1; y <= 1; y++) for (int z = -1; z <= 1; z++) {
      vec3 point = ic + vec3(x, y, z) + hash3(ic + vec3(x, y, z));
      float d = length(c - point);
      if (d < best) { second = best; best = d; bestPoint = point; } else if (d < second) { second = d; }
    }
    float seam = smoothstep(0.02, 0.07 + uAmp * 0.12, second - best);
    vec3 facet = transpose(uRot) * normalize(bestPoint);
    float lit = max(dot(facet, LIGHT), 0.0);
    float shine = pow(max(dot(reflect(rd, facet), LIGHT), 0.0), 36.0);
    vec3 base = mix(uC2, uC1, hash(bestPoint));
    col = (base * (0.22 + 0.95 * lit) + uC3 * shine * 1.4) * seam + uC1 * (1.0 - seam) * 0.7 * (1.0 + uAmp * 2.0);
  } else if (uFamily == 6 || uFamily == 8) {  // iris; 8: the cat iris, same eye, slit pupil
    vec2 d2 = n.xy;
    float r = length(d2);
    float angle = atan(d2.y, d2.x) + uPhase * 0.04;
    float pupil = uPupil * (1.0 + uAmp * 0.3);
    float fibers = fbm(vec3(angle * 6.0, r * 6.0 - uPhase * 0.2, 0.0));
    float strands = noise(vec3(angle * 40.0, r * 3.0, 1.0));
    vec3 iris = mix(uC2, uC1, fibers) * (0.55 + 0.7 * strands);
    iris *= 1.0 - smoothstep(0.72, 1.0, r) * 0.85;
    // The cat iris changes only the pupil: a vertical slit that widens as the state opens it.
    // Measured on the undeformed sphere, so voice ripples never tear the slit.
    vec2 flat2 = p.xy / radius();
    float pr = uFamily == 8 ? length(vec2(flat2.x / (pupil * 0.36), flat2.y / 0.8)) * pupil : r;
    float hole = 1.0 - smoothstep(pupil - 0.02, pupil + 0.02, pr);
    col = mix(iris, uBg * 0.3 + uC3 * 0.05, hole);
    col += uC1 * exp(-abs(pr - pupil) * 40.0) * 0.7;
    col += uC3 * (1.0 - smoothstep(0.0, 0.06, length(d2 - vec2(-0.3, 0.33)))) * 0.9;
  } else {  // marble
    vec3 w = nq * 2.0;
    float warp = fbm(w + fbm(w * 1.5 + uPhase * 0.05) * 1.8);
    float vein = 1.0 - smoothstep(0.0, 0.07, abs(sin(warp * 14.0)));
    vec3 base = mix(uC2 * 0.82, uC2, warp);
    col = mix(base, uC1, vein * 0.75) * (0.35 + 0.65 * diffuse) + spec * 0.35 + uC3 * pow(fres, 4.0) * 0.5;
  }
  if (uWire > 0.0) {
    float theta = acos(clamp(nq.y, -1.0, 1.0)) / PI * 10.0;
    float phi = atan(nq.z, nq.x) / (2.0 * PI) * 20.0;
    float wire = max(gridLine(theta, 0.05), gridLine(phi, 0.05)) * uWire;
    col += uC3 * wire * 0.9;
    alpha = max(alpha, wire);
  }
  col += uC1 * fres * 0.25 * uGlow;
  return vec4(col * uBright, alpha * (1.0 - uOpacity));
}

void main() {
  vec2 uv = (gl_FragCoord.xy - 0.5 * uRes) / uRes.y;
  uv += uShake * 0.006 * vec2(sin(uTime * 61.0), cos(uTime * 53.0));
  vec3 ro = vec3(0.0, 0.0, 3.0);
  vec3 rd = normalize(vec3(uv / uZoom, -1.8));
  vec3 col = background(uv);

  float R = radius();
  float b = dot(-ro, rd);
  float closest = length(ro + rd * b);
  float hitT = 1e9;
  vec4 surface = vec4(0.0);
  float bound = R * (1.0 + 0.35 * uDeform) + 0.05;
  if (closest < bound) {
    float t = max(b - sqrt(max(bound * bound - closest * closest, 0.0)), 0.0);
    for (int i = 0; i < 96; i++) {
      if (i >= uSteps) break;
      float d = map(ro + rd * t);
      if (d < 0.001) { hitT = t; break; }
      t += d * 0.8;
      if (t > b + bound) break;
    }
  }
  if (hitT < 1e8) {
    vec3 p = ro + rd * hitT;
    surface = shadeSurface(p, normalAt(p), rd, uv);
    col = mix(col, surface.rgb, surface.a);
  }

  float e1 = clamp(uForm, 0.0, 1.0), e2 = clamp(uForm - 1.0, 0.0, 1.0), e3 = clamp(uForm - 2.0, 0.0, 1.0);
  // Bloom stays controlled as the figure grows; the core gets a near-white heart instead.
  float halo = exp(-max(closest - R, 0.0) * 6.0 / (0.25 + uBloom)) * 0.5 * uBloom * uGlow * (1.0 - 0.45 * e2);
  col += mix(uC1, uC2, 0.3) * halo * (uFamily == 2 ? 1.4 : 1.0);
  // Ascended, the core is the heart: a near-white centre and spirals of light inside it.
  if (e2 > 0.0 && closest < R * 1.2) {
    float cr = closest / R;
    float spin = atan(uv.y, uv.x);
    float spiral = pow(0.5 + 0.5 * sin(spin * 3.0 + log(max(cr, 0.02)) * 7.0 - uPhase * 1.6), 6.0) * (1.0 - smoothstep(0.55, 1.0, cr));
    col += mix(uC3, vec3(1.0), 0.75) * (exp(-cr * 5.0) * 0.9 + spiral * 0.35) * e2 * uGlow * uBright;
  }

  vec4 figure = e2 > 0.0 ? ascension(uv, e2, e3) : vec4(0.0);
  col += figure.rgb * uBright;

  // Shells: glassy spheres around the core; the expanded form adds two and pulls them apart.
  // Ascended, they fade back to faint glass so the chest never reads as a speaker cone.
  for (int i = 0; i < 3; i++) {
    float fi = float(i);
    float amount = (i < uShells ? 1.0 : (i < 2 ? e1 : 0.0)) * (1.0 - 0.5 * e2);
    float Rs = R * (1.14 + 0.05 * e1 + (0.1 + 0.06 * e1) * fi);
    if (amount <= 0.0 || closest >= Rs) continue;
    vec3 n = normalize(ro + rd * (b - sqrt(Rs * Rs - closest * closest)));
    float rim = pow(1.0 - abs(dot(n, rd)), 3.0);
    float bands = smoothstep(0.85, 1.0, 0.5 + 0.5 * sin(dot(uRot * n, vec3(9.0, 5.0, 7.0)) * (1.0 + fi) + uPhase * (0.5 + fi * 0.3)));
    col += mix(uC1, uC3, 0.4) * (rim * 0.4 + bands * 0.05) * amount * uBright * (1.0 + uAmp * 0.5);
  }

  // Orbits with nodes: the chest orbit ignites node by node as the form expands; full
  // presence adds a second one at the waist. Their far half passes behind the body.
  for (int j = 0; j < 2; j++) {
    float on = j == 0 ? e1 : e3;
    if (on <= 0.0) continue;
    vec2 center = vec2(0.0, j == 0 ? 0.0 : -0.21) * uZoom;
    vec2 radii = (j == 0 ? vec2(0.52, 0.14) * mix(1.0, 0.88, e2) : vec2(0.37, 0.075)) * uZoom;
    vec2 e = (uv - center) / radii;
    float hidden = 1.0 - 0.7 * figure.a;
    float orbit = exp(-abs(length(e) - 1.0) * 60.0) * 0.12 * on * (e.y > 0.0 ? 0.35 * hidden : 1.0);
    int count = j == 0 ? 8 : 5;
    float nodes = 0.0;
    for (int i = 0; i < 8; i++) {
      if (i >= count) break;
      float fi = float(i);
      float a = fi * 2.0 * PI / float(count) + uPhase * (j == 0 ? 0.25 : -0.18);
      vec2 at = center + vec2(cos(a), sin(a)) * radii;
      float behind = sin(a) > 0.0 ? (length(at) < R * 0.6 ? 0.25 : 0.6 * hidden) : 1.0;
      nodes += exp(-length(uv - at) * 110.0) * smoothstep(fi * 0.075, fi * 0.075 + 0.4, on) * behind;
    }
    col += (uC1 * orbit + uC3 * nodes * 1.6) * uBright;
  }

  for (int i = 0; i < 4; i++) {
    // Ascended, the heart always keeps two tilted rings of its own.
    if (i >= (e2 > 0.0 ? max(uRings, 2) : uRings)) break;
    float own = i < uRings ? 1.0 : e2;
    float fi = float(i);
    float tilt = 1.05 + 0.32 * fi + sin(uPhase * 0.25 + fi) * 0.08;
    float turn = fi * 1.3;
    vec3 axis = vec3(sin(tilt) * cos(turn), cos(tilt), sin(tilt) * sin(turn));
    float denom = dot(rd, axis);
    if (abs(denom) < 1e-4) continue;
    float t = -dot(ro, axis) / denom;
    if (t <= 0.0) continue;
    vec3 hp = ro + rd * t;
    // The expanded form unlocks the rings outward; ascended, they stay tilted around the
    // chest core instead of framing the figure (a big outer ring reads as an icon).
    float ringR = R * (1.45 + 0.24 * fi) * (1.0 + uRingBoost * 0.06 + uAmp * 0.05) * (1.0 + 0.25 * e1 + 0.35 * e2);
    float r = length(hp);
    vec3 side = normalize(cross(axis, vec3(0.0, 0.0, 1.0) + vec3(0.001)));
    vec3 up = cross(axis, side);
    float angle = atan(dot(hp, up), dot(hp, side)) + uRingSpin * (1.0 + fi * 0.4) * (mod(fi, 2.0) < 1.0 ? 1.0 : -1.0);
    float dash = smoothstep(0.25, 0.32, fract(angle * (2.0 + fi * 2.0) / (2.0 * PI)));
    // Only the thin line is dashed: a dashed soft glow shows as hard-edged blocks.
    float ring = exp(-abs(r - ringR) * 110.0) * mix(0.35, 1.0, dash) + exp(-abs(r - ringR) * 20.0) * 0.12;
    if (t > hitT) ring *= 0.15 * (1.0 - surface.a);
    if (hp.z < 0.0) ring *= 1.0 - 0.6 * e2;  // the far half passes behind the body
    ring *= own;
    col += mix(uC1, uC3, 0.35) * ring * (0.55 + uRingBoost * 0.9) * (1.0 - 0.3 * e2) * uBright;
    // Ascended, small spheres ride the tilted rings, passing in front of and behind the core.
    for (int k = 0; k < 2; k++) {
      if (e2 <= 0.0) break;
      float a = float(k) * PI + fi * 0.9 - uRingSpin * (1.0 + fi * 0.4) * (mod(fi, 2.0) < 1.0 ? 1.0 : -1.0);
      vec3 at = (side * cos(a) + up * sin(a)) * ringR;
      vec2 seen = uZoom * 1.8 * at.xy / (3.0 - at.z);
      float depth = at.z < 0.0 ? (length(at.xy) < R ? 0.12 : 0.35) : 1.0;  // dim behind, bright in front
      col += mix(uC3, vec3(1.0), 0.4) * exp(-length(uv - seen) * 150.0) * 1.5 * e2 * depth * own * uBright;
    }
  }

  float luma = dot(col, vec3(0.299, 0.587, 0.114));
  col = mix(col, vec3(luma), uDesat) * (1.0 - uDim);
  col = 1.0 - exp(-col * 1.25);
  col += (hash(vec3(gl_FragCoord.xy, uTime)) - 0.5) / 255.0;
  outColor = vec4(col, 1.0);
}`;

const PARTICLE_VERTEX = `#version 300 es
uniform float uCount, uRadius, uPhase, uAmp, uDeform, uAspect, uZoom, uPointPx, uSurface, uSpin;
uniform float uAsc, uFull, uFig, uStrands;  // ascended 0..1, full presence 0..1, figure scale
uniform mat3 uRot;
out float vLight;
${FIGURE}
mat3 turnY(float a) { float c = cos(a), s = sin(a); return mat3(c, 0.0, -s, 0.0, 1.0, 0.0, s, 0.0, c); }
// Where free particle h sits on the ascended figure (xy, figure space) and how bright it
// is there (z); z < 0 keeps it orbiting the core.
vec3 figurePoint(float h) {
  float k = fract(h * 5.13 + 0.37), u = fract(h * 91.7), v = fract(h * 13.31);
  if (k < 0.22) {  // the trail dissolving into particles that drift down to the floor glow
    float t = fract(u + uPhase * 0.03);
    float y = mix(-0.12, FLOOR_Y * B_TRAIL_LEN, t);
    float x = (v * 2.0 - 1.0) * (0.03 + 0.09 * t) * (1.0 + 1.5 * uFull * step(0.6, fract(h * 17.0)));
    return vec3(shape(vec2(x, y), 0.0, 0.0), sin(t * 3.1416) * 0.9 * smoothstep(0.0, 0.5, uAsc));
  }
  if (k < 0.85) {  // riding along a strand, toward its end
    float strand = (floor(v * uStrands) + 0.5) / uStrands;
    float t = fract(u + uPhase * 0.04 * (0.5 + h));
    vec3 at = strandPath(strand, t, uAsc, uFull, uPhase);
    return vec3(at.xy, at.z * 1.1);
  }
  return vec3(0.0, 0.0, -1.0);
}
void main() {
  float i = float(gl_VertexID);
  float k = (i + 0.5) / uCount;
  float phi = acos(1.0 - 2.0 * k);
  float theta = 2.39996323 * i;
  vec3 p = vec3(cos(theta) * sin(phi), cos(phi), sin(theta) * sin(phi));
  float h = fract(sin(i * 12.9898) * 43758.5453);
  float shell = uSurface > 0.5 ? 1.0 + (h - 0.5) * 0.05 : 1.3 + h * 0.95;
  float wobble = sin(uPhase * 0.8 + h * 6.283 + p.y * 4.0) * 0.05 * uDeform
               + uAmp * 0.14 * sin(h * 40.0 + uPhase * 3.0);
  p *= uRadius * (shell + wobble);
  p = uSurface > 0.5 ? transpose(uRot) * p : turnY(uSpin * (0.35 + h * 0.6)) * p;
  vec3 c = p - vec3(0.0, 0.0, 3.0);
  vec2 screen = 1.8 * uZoom * c.xy / (-c.z);
  float size = uPointPx * (3.0 / -c.z) * (0.55 + h * 0.9);
  float behind = (p.z < 0.0 && length(p.xy) < uRadius * 0.98) ? 0.2 : 1.0;
  float light = behind * (0.45 + 0.55 * sin(uPhase * 2.0 + h * 30.0) * 0.5 + 0.5) * (uSurface > 0.5 ? 1.0 : 0.55);
  // Ascending, most free particles leave the core one by one to trace the silhouette
  // (before the volume fills it); descending, they fly back.
  if (uAsc > 0.0) {
    vec3 f = figurePoint(h);
    if (f.z >= 0.0) {
      float m = smoothstep(0.0, 0.3, uAsc - fract(h * 3.7) * 0.45);
      screen = mix(screen, f.xy * uFig * FIGURE_SCALE, m);
      light = mix(light, f.z, m);
      size *= 1.0 - 0.25 * m;
    }
  }
  gl_Position = vec4(screen.x * 2.0 / uAspect, screen.y * 2.0, 0.0, 1.0);
  gl_PointSize = size;
  vLight = light;
}`;

const PARTICLE_FRAGMENT = `#version 300 es
precision mediump float;
uniform vec3 uColor;
in float vLight;
out vec4 outColor;
void main() {
  float d = length(gl_PointCoord - 0.5);
  float a = smoothstep(0.5, 0.0, d) * vLight;
  outColor = vec4(uColor * a, a);
}`;

// The ascended body: each strand is a ribbon of SEGMENTS quads following strandPath,
// drawn additively with a soft falloff across it and beads of light running along it.
const STRAND_SEGMENTS = 64;
const STRAND_VERTEX = `#version 300 es
uniform float uStrands, uPhase, uAspect, uFig, uAsc, uFull, uAmp, uCore, uThick;
out float vAcross, vLight, vT, vH;
${FIGURE}
const float SEGMENTS = ${STRAND_SEGMENTS}.0;
void main() {
  int id = gl_VertexID;
  int per = ${STRAND_SEGMENTS * 6};
  float strand = float(id / per);
  int local = id - (id / per) * per;
  int corner = local - (local / 6) * 6;
  float along = (corner == 2 || corner == 3 || corner == 5) ? 1.0 : 0.0;
  float across = (corner == 1 || corner == 4 || corner == 5) ? 1.0 : -1.0;
  float u = (strand + 0.5) / uStrands;
  float t = (float(local / 6) + along) / SEGMENTS;
  vec3 at = strandPath(u, t, uAsc, uFull, uPhase);
  vec2 dir = strandPath(u, t + 0.01, uAsc, uFull, uPhase).xy - strandPath(u, t - 0.01, uAsc, uFull, uPhase).xy;
  dir = normalize(dir + vec2(0.0, 1e-5));
  float h = strandHash(u);
  float width = (0.003 + 0.006 * fract(h * 7.7)) * (1.0 + uAmp * 0.4) * uThick;
  vec2 pos = (at.xy + vec2(-dir.y, dir.x) * across * width) * uFig * FIGURE_SCALE;
  gl_Position = vec4(pos.x * 2.0 / uAspect, pos.y * 2.0, 0.0, 1.0);
  vAcross = across;
  // Strands crossing the heart fade there, so the core stays readable through the body.
  vLight = at.z * (0.55 + 0.45 * fract(h * 3.1)) * mix(0.25, 1.0, smoothstep(uCore, uCore * 1.7, length(at.xy)));
  vT = t;
  vH = h;
}`;

const STRAND_FRAGMENT = `#version 300 es
precision highp float;
uniform vec3 uC1, uC3;
uniform float uPhase, uBright;
in float vAcross, vLight, vT, vH;
out vec4 outColor;
void main() {
  float x = vAcross * vAcross;
  float core = exp(-x * 30.0);
  float glow = exp(-x * 3.0) * 0.05;
  float bead = pow(0.5 + 0.5 * sin(vT * 50.0 - uPhase * (2.0 + vH * 2.0) + vH * 40.0), 40.0);
  vec3 tint = mix(uC1, mix(uC1, uC3, 0.6), fract(vH * 3.3));
  float a = (core * 0.2 + glow + bead * core * 0.9) * vLight * uBright;
  outColor = vec4(tint * a + vec3(bead * core * 0.25 * vLight), a);
}`;

function hexToRgb(hex) {
  const value = parseInt(hex.slice(1), 16);
  return [((value >> 16) & 255) / 255, ((value >> 8) & 255) / 255, (value & 255) / 255];
}
const mixRgb = (a, b, t) => a.map((v, i) => v + (b[i] - v) * t);
const RED = [1.0, 0.22, 0.2];

function compile(gl, type, source) {
  const shader = gl.createShader(type);
  gl.shaderSource(shader, source);
  gl.compileShader(shader);
  if (!gl.getShaderParameter(shader, gl.COMPILE_STATUS)) {
    throw new Error(gl.getShaderInfoLog(shader) || "shader error");
  }
  return shader;
}
function link(gl, vertex, fragment) {
  const program = gl.createProgram();
  gl.attachShader(program, compile(gl, gl.VERTEX_SHADER, vertex));
  gl.attachShader(program, compile(gl, gl.FRAGMENT_SHADER, fragment));
  gl.linkProgram(program);
  if (!gl.getProgramParameter(program, gl.LINK_STATUS)) {
    throw new Error(gl.getProgramInfoLog(program) || "link error");
  }
  const uniforms = {};
  const count = gl.getProgramParameter(program, gl.ACTIVE_UNIFORMS);
  for (let i = 0; i < count; i++) {
    const name = gl.getActiveUniform(program, i).name;
    uniforms[name] = gl.getUniformLocation(program, name);
  }
  return { program, uniforms };
}
function rotation(yaw, pitch) {
  const cy = Math.cos(yaw), sy = Math.sin(yaw), cp = Math.cos(pitch), sp = Math.sin(pitch);
  // column-major mat3 of rotX(pitch) * rotY(yaw)
  return new Float32Array([cy, sp * sy, -cp * sy, 0, cp, sp, sy, -sp * cy, cp * cy]);
}

export const IDLE_FPS = 15;

export class OrbRenderer {
  constructor(canvas, { onFailure, keepPixels = false } = {}) {
    this.canvas = canvas;
    this.keepPixels = keepPixels;  // only a snapshot reads the pixels back
    this.onFailure = onFailure || (() => {});
    this.preset = null;
    this.state = "idle";
    this.amplitude = 0;
    this.current = null;
    this.yaw = 0;
    this.phase = 0;
    this.ringSpin = 0;
    this.kickValue = 0;
    this.running = false;
    this.lastTick = 0;
    this.lastDraw = 0;
    this.form = 0;  // eased form, 0 compact orb .. 3 full presence
    this.formOverride = 0;  // a form asked for by voice (frame.form_level), 0: the preset's
    this.dragYaw = 0;
    this.dragPitch = 0;
    this.userZoom = 1;
    this.reduce = 0;  // auto-reduce steps taken (0..2)
    this.fps = 0;  // measured, for the Studio's readout
    canvas.addEventListener("webglcontextlost", (event) => {
      event.preventDefault();
      this.gl = null;
      this.onFailure("o contexto gráfico caiu");
    });
    canvas.addEventListener("webglcontextrestored", () => this.init());
    this.init();
  }

  init() {
    const gl = this.canvas.getContext("webgl2", { antialias: false, alpha: false, preserveDrawingBuffer: this.keepPixels });
    if (!gl) {
      this.onFailure("WebGL2 indisponível");
      return;
    }
    try {
      this.orb = link(gl, VERTEX, FRAGMENT);
      this.points = link(gl, PARTICLE_VERTEX, PARTICLE_FRAGMENT);
      this.strands = link(gl, STRAND_VERTEX, STRAND_FRAGMENT);
    } catch (error) {
      this.onFailure(String(error));
      return;
    }
    this.gl = gl;
    this.vao = gl.createVertexArray();
  }

  get ok() { return Boolean(this.gl); }

  setPreset(preset) {
    this.preset = preset;
    if (!this.current) this.current = this.targets(0);
  }

  setFrame(frame) {
    if (frame.state !== this.state) this.state = frame.state;
    this.amplitude = frame.amplitude || 0;
    this.formOverride = frame.form_level || 0;
  }

  /** The form level (1..4) the avatar should be in right now. */
  formTarget() {
    if (this.state === "locked") return 1;  // locked looks contained, never more powerful
    const form = this.preset.form;
    const base = this.formOverride || form.level;
    return form.autoAscend && !this.formOverride && ASCEND_STATES.has(this.state) ? Math.min(base + 1, 4) : base;
  }

  /** Mouse/touch: drag turns the orb, the wheel zooms, a double click puts it back. */
  enablePointer() {
    const canvas = this.canvas;
    canvas.style.touchAction = "none";
    let last = null;
    canvas.addEventListener("pointerdown", (event) => { last = event; canvas.setPointerCapture(event.pointerId); });
    canvas.addEventListener("pointermove", (event) => {
      if (!last) return;
      this.dragYaw += (event.clientX - last.clientX) * 0.01;
      this.dragPitch = Math.min(Math.max(this.dragPitch + (event.clientY - last.clientY) * 0.01, -1.2), 1.2);
      last = event;
    });
    const release = () => { last = null; };
    canvas.addEventListener("pointerup", release);
    canvas.addEventListener("pointercancel", release);
    canvas.addEventListener("wheel", (event) => {
      event.preventDefault();
      this.userZoom = Math.min(Math.max(this.userZoom * Math.exp(-event.deltaY * 0.001), 0.6), 1.8);
    }, { passive: false });
    canvas.addEventListener("dblclick", () => { this.dragYaw = 0; this.dragPitch = 0; this.userZoom = 1; });
  }

  /**
   * How lively the speech is, 0..1: how much the voice level swings per second, averaged
   * over about a second. Fast speech with sharp syllable peaks swings more than a slow
   * monotone; silence decays it back to 0.
   */
  trackPace(dt) {
    if (!dt) return;
    const swing = Math.abs(this.amplitude - (this.paceLast ?? this.amplitude)) / dt;
    this.paceLast = this.amplitude;
    this.pace = this.pace || 0;
    this.pace += (swing / PACE_FULL_SWING - this.pace) * (1 - Math.exp(-dt * PACE_RATE));
  }

  /** The activation zoom: the orb leans toward the viewer, then settles. */
  kick() { this.kickValue = 1; }

  targets(amplitude) {
    const p = this.preset;
    const per = p.states[this.state] || { speed: 1, glow: 1, scale: 1 };
    const trait = TRAITS[this.state] || TRAITS.idle;
    const reaction = p.motion.voiceReaction;
    return {
      // Livelier speech turns the orb a little faster (up to +PACE_SPEEDUP at full pace).
      speed: per.speed * (1 + Math.min(this.pace || 0, 1) * PACE_SPEEDUP * reaction),
      glow: per.glow * (1 + amplitude * 0.8 * reaction),
      size: p.look.size * per.scale * (1 + amplitude * 0.12 * reaction),
      deform: p.motion.deformation + amplitude * 0.6 * reaction,
      bright: p.look.brightness,
      bloom: p.look.bloom * 0.6 ** this.reduce,
      opacity: p.look.transparency,
      wire: p.look.wireframe,
      hue: trait.hue,
      red: trait.red,
      desat: trait.desat,
      dim: trait.dim,
      pupil: trait.pupil,
      ringBoost: trait.rings,
      shake: trait.shake,
      zoom: (1 + this.kickValue * 0.3) * this.userZoom,
      amp: amplitude * reaction,
    };
  }

  resize() {
    const quality = QUALITY[this.preset.performance.quality] || QUALITY.high;
    const ratio = Math.min(window.devicePixelRatio || 1, 2) * quality.scale;
    const width = Math.max(1, Math.round(this.canvas.clientWidth * ratio));
    const height = Math.max(1, Math.round(this.canvas.clientHeight * ratio));
    if (this.canvas.width !== width || this.canvas.height !== height) {
      this.canvas.width = width;
      this.canvas.height = height;
    }
  }

  start() {
    if (this.running) return;
    this.running = true;
    const loop = (now) => {
      if (!this.running) return;
      requestAnimationFrame(loop);
      const wanted = this.preset ? this.preset.performance.fps : 60;
      // Idle and silent, nothing moves fast: a lower rate spares the GPU.
      const fps = this.state === "idle" && !this.amplitude ? Math.min(wanted || 60, IDLE_FPS) : wanted;
      if (fps && now - this.lastDraw < 1000 / fps - 2) return;
      this.lastDraw = now;
      this.frame(now / 1000);
      this.measure(now, fps || 60);
    };
    requestAnimationFrame(loop);
  }

  /** Counts frames; when the rate stays low, cuts particles and bloom (autoReduce). */
  measure(now, wanted) {
    if (!this.preset) return;
    const meter = this.meter || (this.meter = { start: now, frames: 0, last: now, slow: 0 });
    // A hidden or paused page draws nothing for a while: that is not slowness.
    if (document.hidden || now - meter.last > 500) Object.assign(meter, { start: now, frames: 0 });
    meter.last = now;
    meter.frames += 1;
    if (now - meter.start < REDUCE_WINDOW_S * 1000) return;
    this.fps = Math.round((meter.frames * 1000) / (now - meter.start));
    Object.assign(meter, { start: now, frames: 0 });
    meter.slow = this.fps < wanted * REDUCE_SHARE ? meter.slow + 1 : 0;
    if (meter.slow >= REDUCE_WINDOWS && this.reduce < 2 && this.preset.performance.autoReduce) {
      this.reduce += 1;
      meter.slow = 0;
    }
    if (!this.preset.performance.autoReduce) this.reduce = 0;
  }

  stop() { this.running = false; }

  /** Advances the animation to `seconds` and draws once. */
  frame(seconds) {
    if (!this.gl || !this.preset) return;
    const dt = Math.min(Math.max(seconds - (this.lastTick || seconds), 0), 0.1);
    this.lastTick = seconds;
    this.trackPace(dt);
    const rising = this.amplitude > (this.current ? this.current.amp : 0);
    this.smoothAmp = this.smoothAmp || 0;
    this.smoothAmp += (this.amplitude - this.smoothAmp) * (1 - Math.exp(-dt * (rising ? 28 : 5)));
    this.kickValue *= Math.exp(-dt * 2.2);
    const target = this.targets(this.smoothAmp);
    // The form follows its own, slower clock; while it moves the core flares (phase one
    // of the transformation), then settles back to its breathing.
    const formGoal = this.formTarget() - 1;
    const rate = this.state === "locked" ? FORM_RATE.instant : FORM_RATE[this.preset.form.transition] || FORM_RATE.instant;
    const step = (formGoal - this.form) * (1 - Math.exp(-dt * rate));
    this.form = Math.abs(formGoal - this.form) < 0.002 ? formGoal : this.form + step;
    const flare = Math.min(Math.abs(formGoal - this.form), 1);
    target.glow *= 1 + flare * 0.8;
    target.bright *= 1 + flare * 0.25;
    const ease = 1 - Math.exp(-dt * 5);
    for (const key of Object.keys(target)) this.current[key] += (target[key] - this.current[key]) * ease;
    const c = this.current;
    const motion = this.preset.motion;
    this.yaw += dt * motion.rotation * 0.35 * c.speed;
    this.phase += dt * c.speed;
    this.ringSpin += dt * (0.25 + c.ringBoost * 1.4) * c.speed;
    this.draw(seconds);
  }

  draw(seconds) {
    const gl = this.gl;
    const p = this.preset;
    const c = this.current;
    this.resize();
    const quality = QUALITY[p.performance.quality] || QUALITY.high;
    gl.viewport(0, 0, this.canvas.width, this.canvas.height);
    gl.bindVertexArray(this.vao);

    let primary = hexToRgb(p.colors.primary);
    let secondary = hexToRgb(p.colors.secondary);
    let accent = hexToRgb(p.colors.accent);
    primary = mixRgb(mixRgb(primary, secondary, c.hue * 0.6), RED, c.red);
    secondary = mixRgb(secondary, [0.35, 0.02, 0.03], c.red);
    accent = mixRgb(accent, [1, 0.75, 0.7], c.red);
    const rot = rotation(this.yaw + this.dragYaw, Math.sin(this.phase * 0.21) * 0.25 + 0.15 + this.dragPitch);
    // The core makes room as the form grows; ascended, it is the figure's heart.
    const expanded = Math.min(Math.max(this.form, 0), 1);
    const ascended = Math.min(Math.max(this.form - 1, 0), 1);
    const full = Math.min(Math.max(this.form - 2, 0), 1);
    const compact = c.size * (1 - 0.2 * expanded);
    // Ascended, every preset's core becomes the same heart size (state and voice still pulse it).
    const size = compact + (0.32 * (c.size / p.look.size) - compact) * ascended;

    const orb = this.orb;
    gl.useProgram(orb.program);
    gl.disable(gl.BLEND);
    const u = orb.uniforms;
    gl.uniform2f(u.uRes, this.canvas.width, this.canvas.height);
    gl.uniform1f(u.uTime, seconds);
    gl.uniform1f(u.uPhase, this.phase);
    gl.uniform1f(u.uZoom, c.zoom);
    gl.uniform1f(u.uShake, c.shake);
    gl.uniform1i(u.uFamily, FAMILIES[p.family] ?? 0);
    gl.uniform1i(u.uBgMode, BACKGROUNDS[p.look.background] ?? 1);
    gl.uniform1i(u.uSteps, quality.steps);
    gl.uniform1i(u.uOctaves, quality.octaves);
    gl.uniform1i(u.uRings, p.look.rings);
    gl.uniform3fv(u.uC1, primary);
    gl.uniform3fv(u.uC2, secondary);
    gl.uniform3fv(u.uC3, accent);
    gl.uniform3fv(u.uBg, hexToRgb(p.colors.background));
    gl.uniform1f(u.uBright, c.bright);
    gl.uniform1f(u.uBloom, c.bloom);
    gl.uniform1f(u.uOpacity, c.opacity);
    gl.uniform1f(u.uSize, size);
    gl.uniform1f(u.uForm, this.form);
    gl.uniform1i(u.uShells, p.look.shells || 0);
    gl.uniform1f(u.uWire, c.wire);
    gl.uniform1f(u.uDeform, c.deform);
    gl.uniform1f(u.uAmp, c.amp);
    gl.uniform1f(u.uGlow, c.glow);
    gl.uniform1f(u.uDesat, c.desat);
    gl.uniform1f(u.uDim, c.dim);
    gl.uniform1f(u.uPupil, c.pupil);
    gl.uniform1f(u.uRingSpin, this.ringSpin);
    gl.uniform1f(u.uRingBoost, c.ringBoost);
    gl.uniformMatrix3fv(u.uRot, false, rot);
    bodyUniforms(gl, u, p.body);
    gl.drawArrays(gl.TRIANGLES, 0, 3);

    // The ascended body: fewer strands when auto-reduce steps in.
    const body = p.body || {};
    const strands = Math.round(quality.strands * (body.density ?? 1) * 0.75 ** this.reduce);
    if (ascended > 0) {
      const st = this.strands;
      gl.useProgram(st.program);
      gl.enable(gl.BLEND);
      gl.blendFunc(gl.ONE, gl.ONE);
      const s = st.uniforms;
      gl.uniform1f(s.uStrands, strands);
      gl.uniform1f(s.uPhase, this.phase);
      gl.uniform1f(s.uAspect, this.canvas.width / this.canvas.height);
      gl.uniform1f(s.uFig, c.zoom);
      gl.uniform1f(s.uAsc, ascended);
      gl.uniform1f(s.uFull, full);
      gl.uniform1f(s.uAmp, c.amp);
      gl.uniform1f(s.uThick, body.thickness ?? 1);
      bodyUniforms(gl, s, body);
      gl.uniform1f(s.uCore, (0.6 * size * 0.6) / 1.08);
      gl.uniform1f(s.uBright, c.bright * (1 - c.dim));
      gl.uniform3fv(s.uC1, primary);
      gl.uniform3fv(s.uC3, accent);
      gl.drawArrays(gl.TRIANGLES, 0, strands * STRAND_SEGMENTS * 6);
    }

    const surface = p.family === "particles";
    const count = Math.round((surface ? Math.max(p.look.particles, 1500) : p.look.particles) * 0.5 ** this.reduce);
    if (count > 0) {
      const pts = this.points;
      gl.useProgram(pts.program);
      gl.enable(gl.BLEND);
      gl.blendFunc(gl.ONE, gl.ONE);
      const v = pts.uniforms;
      gl.uniform1f(v.uCount, count);
      gl.uniform1f(v.uRadius, size * 0.6 * (1 + 0.07 * c.amp));
      gl.uniform1f(v.uAsc, ascended);
      gl.uniform1f(v.uFull, full);
      gl.uniform1f(v.uFig, c.zoom);
      gl.uniform1f(v.uStrands, strands);
      bodyUniforms(gl, v, body);
      gl.uniform1f(v.uPhase, this.phase);
      gl.uniform1f(v.uAmp, c.amp);
      gl.uniform1f(v.uDeform, c.deform);
      gl.uniform1f(v.uAspect, this.canvas.width / this.canvas.height);
      gl.uniform1f(v.uZoom, c.zoom);
      gl.uniform1f(v.uPointPx, (surface ? 2.6 : 2.0) * (this.canvas.height / 720));
      gl.uniform1f(v.uSurface, surface ? 1 : 0);
      gl.uniform1f(v.uSpin, this.yaw * 0.6);
      gl.uniformMatrix3fv(v.uRot, false, rot);
      const tone = 1 - c.dim;
      gl.uniform3fv(v.uColor, mixRgb(primary, accent, 0.35).map((x) => x * c.bright * tone * (surface ? 0.9 : 0.6)));
      gl.drawArrays(gl.POINTS, 0, count);
    }
  }
}

/** A still picture of a preset, for the Studio's gallery. */
export function snapshot(preset, size = 180, seconds = 2.5) {
  const canvas = document.createElement("canvas");
  canvas.style.width = `${size}px`;
  canvas.style.height = `${size}px`;
  canvas.width = canvas.height = size;
  Object.defineProperty(canvas, "clientWidth", { value: size });
  Object.defineProperty(canvas, "clientHeight", { value: size });
  const renderer = new OrbRenderer(canvas, { keepPixels: true });
  if (!renderer.ok) return null;
  renderer.setPreset({ ...preset, performance: { quality: "medium", fps: 0, autoReduce: false } });
  renderer.form = renderer.formTarget() - 1;  // the gallery shows the form itself, not its rise
  for (let t = 0; t <= seconds; t += 0.1) renderer.frame(t);
  const url = canvas.toDataURL("image/png");
  renderer.gl.getExtension("WEBGL_lose_context")?.loseContext();
  return url;
}
