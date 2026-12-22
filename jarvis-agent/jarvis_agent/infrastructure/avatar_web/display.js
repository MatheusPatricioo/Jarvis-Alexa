// The avatar on screen: the orb, plus what Jarvis heard, the state and the action.
import { IDLE_FPS, OrbRenderer } from "/static/renderer.js";
import { STATE_LABELS, actionLabel, api, connect } from "/static/link.js";
import { DONE_MS, DustOrb, OrbParams, orbState } from "/static/dust_orb.js";
import { drawSphere, makeMesh } from "/static/neural_sphere.js";

const TRANSCRIPT_S = 9;
const $ = (id) => document.getElementById(id);
const canvas = $("orb");
let preset = null;
let lastState = "idle";
let transcriptTimer = 0;
let art = null;
// The dust family and game mode draw on their own square canvases.
const MAX_PIXEL_RATIO = 1.25;
const dustCanvas = $("dust");
const sphereCanvas = $("sphere");
let dust = null;  // the DustOrb once made; false when this browser can't run it
let gaming = false;
let mesh = null;
let squareLoop = false;
const look = { state: "idle", amplitude: 0, since: 0, wakeAt: -Infinity, doneAt: -Infinity };

const renderer = new OrbRenderer(canvas, {
  onFailure: () => {
    // The renderer failing never stops Jarvis: a plain CSS orb stands in.
    canvas.hidden = true;
    $("fallback").hidden = false;
  },
});
renderer.enablePointer();
if (!renderer.ok) {
  canvas.hidden = true;
  $("fallback").hidden = false;
}

async function loadArt() {
  const manifest = await (await fetch("/avatar.json")).json();
  const stage = $("art");
  stage.replaceChildren();
  art = {};
  for (const [state, asset] of Object.entries(manifest)) {
    if (!asset) continue;
    const layer = asset.kind === "video"
      ? Object.assign(document.createElement("video"), { src: asset.url, muted: true, loop: true, autoplay: true, playsInline: true })
      : Object.assign(document.createElement("img"), { src: asset.url, alt: "" });
    art[state] = layer;
    stage.append(layer);
  }
}

// The owner's drawings cover the four basic states; the newer ones borrow the closest.
const ART_FALLBACK = { executing: "thinking", error: "speaking", locked: "idle" };
function showArt(state) {
  if (!art) return;
  const chosen = art[state] ? state : ART_FALLBACK[state] && art[ART_FALLBACK[state]] ? ART_FALLBACK[state] : "idle";
  for (const [name, layer] of Object.entries(art)) layer.classList.toggle("on", name === chosen);
}

function dustReady() {
  if (dust === null) dust = DustOrb.create(dustCanvas) || false;
  return Boolean(dust) && !dust.contextLost;
}

/** Shows the one drawing this preset and game mode call for; the others stop. */
function show() {
  const custom = preset.family === "custom";
  const useDust = !gaming && preset.family === "dust" && dustReady();
  sphereCanvas.hidden = !gaming;
  dustCanvas.hidden = !useDust;
  $("art").hidden = gaming || !custom;
  canvas.hidden = gaming || custom || useDust || !renderer.ok;
  if (gaming || custom || useDust) {
    renderer.stop();
  } else if (renderer.ok) {
    renderer.setPreset(preset);
    renderer.start();
  }
  if (custom && !gaming) loadArt().then(() => showArt(lastState));
  if ((gaming || useDust) && !squareLoop) {
    squareLoop = true;
    requestAnimationFrame(drawSquare);
  }
}

function fitSquare(square) {
  const ratio = Math.min(window.devicePixelRatio || 1, MAX_PIXEL_RATIO);
  const side = Math.max(1, Math.round(square.clientWidth * ratio));
  if (square.width !== side) square.width = square.height = side;
  return side;
}

const params = new OrbParams();
let lastTick = 0;
let lastDraw = 0;
function drawSquare(now) {
  if (!preset || (!gaming && dustCanvas.hidden)) {
    squareLoop = false;
    lastTick = 0;
    return;
  }
  requestAnimationFrame(drawSquare);
  const calm = look.state === "idle" && !look.amplitude && now - look.doneAt > DONE_MS;
  const fps = gaming || calm ? IDLE_FPS : preset.performance.fps || 60;
  if (now - lastDraw < 1000 / fps - 2) return;
  lastDraw = now;
  const dt = lastTick ? (now - lastTick) / 1000 : 0;
  lastTick = now;
  const accent = preset.colors.primary;
  if (gaming) {
    const side = fitSquare(sphereCanvas);
    const g = sphereCanvas.getContext("2d");
    g.clearRect(0, 0, side, side);
    drawSphere(g, mesh || (mesh = makeMesh()), side / 2, side * 0.3, now, look.amplitude, accent);
    return;
  }
  if (dust.contextLost) {
    show();  // the GPU dropped the context: fall back to the classic orb
    return;
  }
  fitSquare(dustCanvas);
  const state = orbState(look.state, now, look.wakeAt, look.doneAt);
  dust.render({
    t: now / 1000, dt, params: params.step(state, dt), stateAge: (now - look.since) / 1000,
    amp: look.state === "speaking" ? look.amplitude : 0,
    listen: look.state === "listening" ? look.amplitude : 0,
    sinceWake: (now - look.wakeAt) / 1000, sinceDone: (now - look.doneAt) / 1000, accent,
  });
}

function applyPreset(next) {
  preset = next;
  document.body.classList.toggle("focus", preset.screen.mode === "focus");
  document.body.classList.toggle("cinema", preset.screen.mode !== "focus");
  document.documentElement.style.setProperty("--accent", preset.colors.primary);
  show();
  if (!preset.screen.showTranscript) $("transcript").hidden = true;
  if (!preset.screen.showAction) $("action").hidden = true;
}

let lastTranscript = "";
let lastActionKey = "";
function applyFrame(frame) {
  if (!preset) return;
  const woke = (lastState === "locked" && frame.state !== "locked") ||
               (lastState === "idle" && frame.state === "listening");
  if (woke && preset.screen.mode !== "focus") renderer.kick();
  const now = performance.now();
  if (woke) look.wakeAt = now;
  if (lastState === "speaking" && frame.state === "idle") look.doneAt = now;
  if (frame.state !== look.state) look.since = now;
  look.state = frame.state;
  look.amplitude = frame.amplitude || 0;
  lastState = frame.state;
  if (Boolean(frame.game_mode) !== gaming) {
    gaming = Boolean(frame.game_mode);
    show();
  }
  renderer.setFrame(frame);
  showArt(frame.state);

  const state = $("state");
  state.textContent = STATE_LABELS[frame.state] || frame.state;
  state.className = `state ${frame.state}`;

  if (preset.screen.showTranscript && frame.transcript && frame.transcript !== lastTranscript) {
    lastTranscript = frame.transcript;
    const line = $("transcript");
    line.textContent = frame.transcript;
    line.hidden = false;
    line.classList.remove("fading");
    clearTimeout(transcriptTimer);
    transcriptTimer = setTimeout(() => line.classList.add("fading"), TRANSCRIPT_S * 1000);
  }

  const box = $("action");
  const key = `${frame.action}|${frame.action_status}|${frame.detail}`;
  if (!preset.screen.showAction || !frame.action || frame.state === "locked") {
    box.hidden = true;
  } else if (key !== lastActionKey) {
    box.hidden = false;
    box.className = `action ${frame.action_status}`;
    $("action-name").textContent = actionLabel(frame.action);
    $("action-detail").textContent = frame.detail;
  }
  lastActionKey = key;
  if (frame.state === "idle" && frame.action_status !== "running") {
    // A finished action leaves the screen once Jarvis is idle again.
    setTimeout(() => { if (lastState === "idle") box.hidden = true; }, 1500);
  }
}

connect({
  onFrame: applyFrame,
  onPreset: applyPreset,
  onLink: (up) => { $("offline").hidden = up; },
});

document.addEventListener("keydown", (event) => {
  if (event.key === "Escape") api("/api/window", { method: "POST", body: { command: "hide" } }).catch(() => {});
});
// The pointer only shows while it moves, so it never sits over the orb.
let pointerTimer = 0;
document.addEventListener("mousemove", () => {
  document.body.classList.add("pointer");
  clearTimeout(pointerTimer);
  pointerTimer = setTimeout(() => document.body.classList.remove("pointer"), 1500);
});
const hint = document.querySelector(".hint");
hint.classList.add("show");
setTimeout(() => hint.classList.remove("show"), 5000);
