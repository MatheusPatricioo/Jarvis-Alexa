// The visuals that came from Open Ultron (the dust orb and the neural sphere), drawn on
// square canvases: shared by the avatar screen (also its game mode) and the Studio's
// preview and gallery. Licence and credit: dust_orb.js, neural_sphere.js.
import { DONE_MS, DustOrb, OrbParams, orbState } from "/static/dust_orb.js";
import { drawSphere, makeMesh } from "/static/neural_sphere.js";

export const ULTRON_FAMILIES = new Set(["dust", "sphere"]);
/** Idle and silent, nothing moves fast: a lower rate spares the GPU. */
export const CALM_FPS = 15;
const MAX_PIXEL_RATIO = 1.25;
const SPHERE_RADIUS = 0.3;  // of the square's side
const THUMB_GRAINS = 24000;  // a 104 px picture needs far fewer grains than the screen

let sharedMesh = null;  // ~100 ms to wire up: made once per page
const mesh = () => sharedMesh || (sharedMesh = makeMesh());

function sphereFrame(g, side, now, amplitude, accent) {
  g.clearRect(0, 0, side, side);
  drawSphere(g, mesh(), side / 2, side * SPHERE_RADIUS, now, amplitude, accent);
}

/** One canvas per kind (a canvas keeps its first context type, WebGL2 or 2D). */
export class UltronView {
  constructor(dustCanvas, sphereCanvas, { fitParent = false } = {}) {
    this.canvases = { dust: dustCanvas, sphere: sphereCanvas };
    this.fitParent = fitParent;  // the Studio's stage is not square: size the canvas to it
    this.kind = null;
    this.preset = null;
    this.dust = null;  // DustOrb once made; false when this browser can't run it
    this.params = new OrbParams();
    this.look = { state: "idle", amplitude: 0, since: 0, wakeAt: -Infinity, doneAt: -Infinity };
    this.running = false;
    this.lastTick = 0;
    this.lastDraw = 0;
    this.fps = 0;
    this.meter = { start: 0, frames: 0 };
  }

  /** Shows one kind ("dust", "sphere") or none (null); false when that kind can't run here. */
  show(kind, preset) {
    if (kind === "dust" && !this.dustReady()) kind = null;
    this.kind = kind;
    this.preset = preset;
    for (const [name, canvas] of Object.entries(this.canvases)) canvas.hidden = name !== kind;
    if (kind && !this.running) {
      this.running = true;
      requestAnimationFrame((now) => this.tick(now));
    }
    return Boolean(kind);
  }

  dustReady() {
    if (this.dust === null) this.dust = DustOrb.create(this.canvases.dust) || false;
    return Boolean(this.dust) && !this.dust.contextLost;
  }

  /** A Minerva frame: the state and voice level; the wake and done beats start here. */
  setFrame(frame) {
    const look = this.look;
    const now = performance.now();
    if ((look.state === "idle" || look.state === "locked") && frame.state === "listening") look.wakeAt = now;
    if (look.state === "speaking" && frame.state === "idle") look.doneAt = now;
    if (frame.state !== look.state) look.since = now;
    look.state = frame.state;
    look.amplitude = frame.amplitude || 0;
  }

  fit(canvas) {
    if (this.fitParent && canvas.parentElement) {
      const box = canvas.parentElement;
      const css = Math.max(1, Math.min(box.clientWidth, box.clientHeight));
      canvas.style.width = canvas.style.height = `${css}px`;
    }
    const ratio = Math.min(window.devicePixelRatio || 1, MAX_PIXEL_RATIO);
    const side = Math.max(1, Math.round(canvas.clientWidth * ratio));
    if (canvas.width !== side) canvas.width = canvas.height = side;
    return side;
  }

  tick(now) {
    if (!this.kind || !this.preset) {
      this.running = false;
      this.lastTick = 0;
      return;
    }
    requestAnimationFrame((t) => this.tick(t));
    const look = this.look;
    const calm = look.state === "idle" && !look.amplitude && now - look.doneAt > DONE_MS;
    const fps = calm ? CALM_FPS : this.preset.performance?.fps || 60;
    if (now - this.lastDraw < 1000 / fps - 2) return;
    this.lastDraw = now;
    const dt = this.lastTick ? (now - this.lastTick) / 1000 : 0;
    this.lastTick = now;
    this.measure(now);
    const accent = this.preset.colors.primary;
    const canvas = this.canvases[this.kind];
    const side = this.fit(canvas);
    if (this.kind === "sphere") {
      sphereFrame(canvas.getContext("2d"), side, now, look.amplitude, accent);
      return;
    }
    if (this.dust.contextLost) {
      this.show(null, this.preset);
      this.onLost?.();  // the GPU dropped the context: the page falls back
      return;
    }
    const state = orbState(look.state, now, look.wakeAt, look.doneAt);
    this.dust.render({
      t: now / 1000, dt, params: this.params.step(state, dt), stateAge: (now - look.since) / 1000,
      amp: look.state === "speaking" ? look.amplitude : 0,
      listen: look.state === "listening" ? look.amplitude : 0,
      sinceWake: (now - look.wakeAt) / 1000, sinceDone: (now - look.doneAt) / 1000, accent,
    });
  }

  measure(now) {
    const m = this.meter;
    if (now - m.start > 2000) {
      this.fps = m.start ? Math.round((m.frames * 1000) / (now - m.start)) : 0;
      m.start = now;
      m.frames = 0;
    }
    m.frames += 1;
  }
}

/** A still picture of a dust or sphere preset, for the Studio's gallery; null if it can't draw. */
export function ultronSnapshot(preset, size = 104, seconds = 2.5) {
  const canvas = document.createElement("canvas");
  canvas.width = canvas.height = size;
  const accent = preset.colors.primary;
  if (preset.family === "sphere") {
    sphereFrame(canvas.getContext("2d"), size, seconds * 1000, 0, accent);
    return canvas.toDataURL("image/png");
  }
  const orb = DustOrb.create(canvas, THUMB_GRAINS, true);
  if (!orb) return null;
  const params = new OrbParams();
  for (let t = 0.1; t <= seconds; t += 0.1) {
    orb.render({
      t, dt: 0.1, params: params.step("idle", 0.1), stateAge: t, amp: 0, listen: 0,
      sinceWake: Infinity, sinceDone: Infinity, accent,
    });
  }
  const url = canvas.toDataURL("image/png");
  orb.dispose();
  orb.gl.getExtension("WEBGL_lose_context")?.loseContext();
  return url;
}
