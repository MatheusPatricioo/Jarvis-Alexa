// The Jarvis orb: one WebGL2 fragment shader draws the core (8 visual families), the
// background, the glow and the rings; a second pass draws the particles. Our own code.
//
// The look comes from a preset (plain data, see jarvis_agent/domain/avatar_preset.py) and
// the live picture from frames (state + voice amplitude). Every number eases toward its
// target, so state changes morph instead of jumping.

const FAMILIES = {
  holographic: 0, liquid_glass: 1, particles: 2, circuit: 3, membrane: 4, shards: 5,
  iris: 6, marble: 7,
};
const BACKGROUNDS = { solid: 0, gradient: 1, grid: 2 };
// Speech pace: total level swing per second that counts as "full pace" (lively speech is
// ~5-6 syllables/s with deep peaks), how fast pace follows (1/s)
// and how much faster the orb then turns.
const PACE_FULL_SWING = 10;
const PACE_RATE = 1.2;
const PACE_SPEEDUP = 0.5;

const QUALITY = {
  low: { scale: 0.5, steps: 24, octaves: 3 },
  medium: { scale: 0.75, steps: 40, octaves: 4 },
  high: { scale: 1.0, steps: 64, octaves: 5 },
};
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
    base += uC1 * lines * 0.22 * exp(-depth * 0.45);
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
  } else if (uFamily == 6) {  // iris
    vec2 d2 = n.xy;
    float r = length(d2);
    float angle = atan(d2.y, d2.x) + uPhase * 0.04;
    float pupil = uPupil * (1.0 + uAmp * 0.3);
    float fibers = fbm(vec3(angle * 6.0, r * 6.0 - uPhase * 0.2, 0.0));
    float strands = noise(vec3(angle * 40.0, r * 3.0, 1.0));
    vec3 iris = mix(uC2, uC1, fibers) * (0.55 + 0.7 * strands);
    iris *= 1.0 - smoothstep(0.72, 1.0, r) * 0.85;
    float hole = 1.0 - smoothstep(pupil - 0.02, pupil + 0.02, r);
    col = mix(iris, uBg * 0.3 + uC3 * 0.05, hole);
    col += uC1 * exp(-abs(r - pupil) * 40.0) * 0.7;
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

  float halo = exp(-max(closest - R, 0.0) * 6.0 / (0.25 + uBloom)) * 0.5 * uBloom * uGlow;
  col += mix(uC1, uC2, 0.3) * halo * (uFamily == 2 ? 1.4 : 1.0);

  for (int i = 0; i < 4; i++) {
    if (i >= uRings) break;
    float fi = float(i);
    float tilt = 1.05 + 0.32 * fi + sin(uPhase * 0.25 + fi) * 0.08;
    float turn = fi * 1.3;
    vec3 axis = vec3(sin(tilt) * cos(turn), cos(tilt), sin(tilt) * sin(turn));
    float denom = dot(rd, axis);
    if (abs(denom) < 1e-4) continue;
    float t = -dot(ro, axis) / denom;
    if (t <= 0.0) continue;
    vec3 hp = ro + rd * t;
    float ringR = R * (1.45 + 0.24 * fi) * (1.0 + uRingBoost * 0.06 + uAmp * 0.05);
    float r = length(hp);
    vec3 e1 = normalize(cross(axis, vec3(0.0, 0.0, 1.0) + vec3(0.001)));
    vec3 e2 = cross(axis, e1);
    float angle = atan(dot(hp, e2), dot(hp, e1)) + uRingSpin * (1.0 + fi * 0.4) * (mod(fi, 2.0) < 1.0 ? 1.0 : -1.0);
    float dash = smoothstep(0.25, 0.32, fract(angle * (2.0 + fi * 2.0) / (2.0 * PI)));
    float ring = (exp(-abs(r - ringR) * 110.0) + exp(-abs(r - ringR) * 20.0) * 0.18) * mix(0.35, 1.0, dash);
    if (t > hitT) ring *= 0.15 * (1.0 - surface.a);
    col += mix(uC1, uC3, 0.35) * ring * (0.55 + uRingBoost * 0.9) * uBright;
  }

  float luma = dot(col, vec3(0.299, 0.587, 0.114));
  col = mix(col, vec3(luma), uDesat) * (1.0 - uDim);
  col = 1.0 - exp(-col * 1.25);
  col += (hash(vec3(gl_FragCoord.xy, uTime)) - 0.5) / 255.0;
  outColor = vec4(col, 1.0);
}`;

const PARTICLE_VERTEX = `#version 300 es
uniform float uCount, uRadius, uPhase, uAmp, uDeform, uAspect, uZoom, uPointPx, uSurface, uSpin;
uniform mat3 uRot;
out float vLight;
mat3 turnY(float a) { float c = cos(a), s = sin(a); return mat3(c, 0.0, -s, 0.0, 1.0, 0.0, s, 0.0, c); }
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
  gl_Position = vec4(screen.x * 2.0 / uAspect, screen.y * 2.0, 0.0, 1.0);
  gl_PointSize = uPointPx * (3.0 / -c.z) * (0.55 + h * 0.9);
  float behind = (p.z < 0.0 && length(p.xy) < uRadius * 0.98) ? 0.2 : 1.0;
  vLight = behind * (0.45 + 0.55 * sin(uPhase * 2.0 + h * 30.0) * 0.5 + 0.5) * (uSurface > 0.5 ? 1.0 : 0.55);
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

export class OrbRenderer {
  constructor(canvas, { onFailure } = {}) {
    this.canvas = canvas;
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
    canvas.addEventListener("webglcontextlost", (event) => {
      event.preventDefault();
      this.gl = null;
      this.onFailure("o contexto gráfico caiu");
    });
    canvas.addEventListener("webglcontextrestored", () => this.init());
    this.init();
  }

  init() {
    const gl = this.canvas.getContext("webgl2", { antialias: false, alpha: false, powerPreference: "high-performance", preserveDrawingBuffer: true });
    if (!gl) {
      this.onFailure("WebGL2 indisponível");
      return;
    }
    try {
      this.orb = link(gl, VERTEX, FRAGMENT);
      this.points = link(gl, PARTICLE_VERTEX, PARTICLE_FRAGMENT);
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
      bloom: p.look.bloom,
      opacity: p.look.transparency,
      wire: p.look.wireframe,
      hue: trait.hue,
      red: trait.red,
      desat: trait.desat,
      dim: trait.dim,
      pupil: trait.pupil,
      ringBoost: trait.rings,
      shake: trait.shake,
      zoom: 1 + this.kickValue * 0.3,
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
      const fps = this.preset ? this.preset.performance.fps : 60;
      if (fps && now - this.lastDraw < 1000 / fps - 2) return;
      this.lastDraw = now;
      this.frame(now / 1000);
    };
    requestAnimationFrame(loop);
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
    const rot = rotation(this.yaw, Math.sin(this.phase * 0.21) * 0.25 + 0.15);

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
    gl.uniform1f(u.uSize, c.size);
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
    gl.drawArrays(gl.TRIANGLES, 0, 3);

    const surface = p.family === "particles";
    const count = surface ? Math.max(p.look.particles, 1500) : p.look.particles;
    if (count > 0) {
      const pts = this.points;
      gl.useProgram(pts.program);
      gl.enable(gl.BLEND);
      gl.blendFunc(gl.ONE, gl.ONE);
      const v = pts.uniforms;
      gl.uniform1f(v.uCount, count);
      gl.uniform1f(v.uRadius, c.size * 0.6 * (1 + 0.07 * c.amp));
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
  const renderer = new OrbRenderer(canvas);
  if (!renderer.ok) return null;
  renderer.setPreset({ ...preset, performance: { quality: "medium", fps: 0 } });
  for (let t = 0; t <= seconds; t += 0.1) renderer.frame(t);
  const url = canvas.toDataURL("image/png");
  renderer.gl.getExtension("WEBGL_lose_context")?.loseContext();
  return url;
}
