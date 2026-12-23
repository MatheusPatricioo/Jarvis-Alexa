// The avatar on screen: the orb, plus what Minerva heard, the state and the action.
import { OrbRenderer } from "/static/renderer.js";
import { STATE_LABELS, actionLabel, api, connect } from "/static/link.js";
import { ULTRON_FAMILIES, UltronView } from "/static/ultron_view.js";

const TRANSCRIPT_S = 9;
const $ = (id) => document.getElementById(id);
const canvas = $("orb");
let preset = null;
let lastState = "idle";
let transcriptTimer = 0;
let art = null;
// The Ultron families (dust orb, neural sphere) and game mode draw on square canvases.
const ultron = new UltronView($("dust"), $("sphere"));
ultron.onLost = () => show();
let gaming = false;

const renderer = new OrbRenderer(canvas, {
  onFailure: () => {
    // The renderer failing never stops Minerva: a plain CSS orb stands in.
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

/** Shows the one drawing this preset and game mode call for; the others stop. */
function show() {
  const custom = preset.family === "custom";
  // While a game runs every family gives way to the light Canvas 2D sphere.
  const kind = gaming ? "sphere" : ULTRON_FAMILIES.has(preset.family) ? preset.family : null;
  const square = ultron.show(kind, preset);
  $("art").hidden = gaming || !custom;
  canvas.hidden = custom || square || !renderer.ok;
  if (custom || square) {
    renderer.stop();
  } else if (renderer.ok) {
    renderer.setPreset(preset);
    renderer.start();
  }
  if (custom && !gaming) loadArt().then(() => showArt(lastState));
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

// Start-up colour: the server reports whole loads done (0, 0.5, 1); the page eases toward
// that and creeps slowly in between, so the gray never looks frozen.
const CREEP_S = 25;
let loadTarget = 1;
let loadShown = 1;
let loadClock = 0;
function setLoading(target) {
  if (target === loadTarget) return;
  if (target < loadTarget) loadShown = target;
  loadTarget = target;
  if (loadShown < 1 && !loadClock) loadClock = requestAnimationFrame(stepLoading);
}
let loadLast = 0;
function stepLoading(now) {
  const dt = loadLast ? Math.min((now - loadLast) / 1000, 0.1) : 0;
  loadLast = now;
  const creep = loadTarget < 1 ? loadTarget + (1 - loadTarget) * 0.9 : 1;
  loadShown = Math.max(loadShown + (loadTarget - loadShown) * Math.min(dt * 4, 1),
                       loadShown + (creep - loadShown) * dt / CREEP_S);
  if (loadTarget >= 1 && loadShown > 0.995) loadShown = 1;
  document.documentElement.style.setProperty("--gray", (1 - loadShown).toFixed(3));
  document.body.classList.toggle("loading", loadShown < 1);
  const state = $("state");
  if (loadShown < 1) {
    const percent = Math.floor(loadShown * 100);
    state.textContent = `carregando ${percent}%`;
    // The label fills with the preset's colour at the same pace as the orb.
    state.style.transition = "none";
    state.style.color = `color-mix(in srgb, var(--accent) ${percent}%, var(--muted))`;
    loadClock = requestAnimationFrame(stepLoading);
  } else {
    state.style.color = "";
    state.style.transition = "";
    state.textContent = STATE_LABELS[lastState] || lastState;
    loadClock = 0;
    loadLast = 0;
  }
}

let lastTranscript = "";
let lastActionKey = "";
function applyFrame(frame) {
  if (!preset) return;
  const woke = (lastState === "locked" && frame.state !== "locked") ||
               (lastState === "idle" && frame.state === "listening");
  if (woke && preset.screen.mode !== "focus") renderer.kick();
  ultron.setFrame(frame);
  lastState = frame.state;
  if (Boolean(frame.game_mode) !== gaming) {
    gaming = Boolean(frame.game_mode);
    show();
  }
  renderer.setFrame(frame);
  showArt(frame.state);

  setLoading(frame.loading ?? 1);
  const state = $("state");
  if (loadShown >= 1) state.textContent = STATE_LABELS[frame.state] || frame.state;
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
    // A finished action leaves the screen once Minerva is idle again.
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
