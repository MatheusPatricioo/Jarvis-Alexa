// Avatar Studio: pick a preset, change it with a live preview, save, export and import.
// Saving is automatic; the server validates every preset (it is data, never code).
import { BODY_GROUPS, BODY_REGIONS, OrbRenderer, REGION_FIELDS, snapshot } from "/static/renderer.js";
import { STATE_LABELS, api, connect } from "/static/link.js";
import { ULTRON_FAMILIES, UltronView, ultronSnapshot } from "/static/ultron_view.js";

const $ = (id) => document.getElementById(id);
const FAMILY_LABELS = {
  holographic: "Holográfico", dust: "Poeira", sphere: "Esfera neural", liquid_glass: "Vidro líquido", particles: "Partículas",
  circuit: "Circuito", membrane: "Membrana", shards: "Estilhaços", iris: "Íris", cat_iris: "Íris de gato",
  marble: "Mármore", custom: "Minha arte",
};
const STATES = ["idle", "listening", "thinking", "speaking", "executing", "error", "locked"];
// Same limits as minerva_agent/domain/avatar_preset.py (the server clamps anyway).
const GROUPS = [
  { title: "Aparência", open: true, fields: [
    ["look", "brightness", "Brilho", 0.2, 2, 0.05],
    ["look", "bloom", "Bloom", 0, 2, 0.05],
    ["look", "transparency", "Transparência", 0, 0.9, 0.05],
    ["look", "size", "Tamanho do núcleo", 0.4, 1.6, 0.05],
    ["look", "particles", "Partículas", 0, 6000, 100],
    ["look", "wireframe", "Wireframe", 0, 1, 0.05],
    ["look", "rings", "Anéis", 0, 4, 1],
    ["look", "shells", "Cascas de vidro", 0, 3, 1],
  ] },
  { title: "Movimento", fields: [
    ["motion", "rotation", "Rotação", 0, 3, 0.05],
    ["motion", "deformation", "Deformação", 0, 2, 0.05],
    ["motion", "voiceReaction", "Reação à voz", 0, 2, 0.05],
  ] },
];
// Stage 10 form ladder: the same Minerva, drawn bigger; never a new permission.
const FORM_LABELS = [[1, "Compacta"], [2, "Expandida"], [3, "Torso de luz"], [4, "Completa"]];
// One click sets the three main colours; the pickers below still fine-tune each one.
const PALETTES = [
  ["Fogo", { primary: "#ff7a1a", secondary: "#b3140c", accent: "#ffd23f" }],
  ["Brasa", { primary: "#ff4a1c", secondary: "#5c0a06", accent: "#ffb347" }],
  ["Âmbar", { primary: "#ffb020", secondary: "#8a4b00", accent: "#fff0b3" }],
  ["Esmeralda", { primary: "#1fe69a", secondary: "#0e4f63", accent: "#8ff3ff" }],
  ["Gelo", { primary: "#5cc8ff", secondary: "#2d5bff", accent: "#e6f7ff" }],
  ["Violeta", { primary: "#c86bff", secondary: "#3a0d63", accent: "#ffd0ff" }],
];
const COLOR_LABELS = { primary: "Principal", secondary: "Secundária", accent: "Destaque", background: "Fundo" };

let presets = [];
let activeId = "";
let selected = null;
let previewState = "idle";
let editState = "idle";
let editRegion = "chest";
let bodyPreview = false;  // the Body section is open: the preview shows the full form
let monitors = [];
const thumbs = new Map();

const renderer = new OrbRenderer($("preview"), {
  onFailure: (why) => toast(`A prévia não abriu (${why}). O avatar continua funcionando.`, true),
});
const ultron = new UltronView($("preview-dust"), $("preview-sphere"), { fitParent: true });
ultron.onLost = () => showPreview();

/** The dust orb and the neural sphere have their own renderer; every other family, the orb's. */
function showPreview() {
  const kind = ULTRON_FAMILIES.has(selected.family) ? selected.family : null;
  const square = ultron.show(kind, selected);
  $("preview").hidden = square;
  if (square) {
    renderer.stop();
  } else {
    renderer.setPreset(selected);
    renderer.start();
  }
}

function toast(message, bad = false) {
  const box = $("toast");
  box.textContent = message;
  box.className = bad ? "toast bad" : "toast";
  box.hidden = false;
  clearTimeout(toast.timer);
  toast.timer = setTimeout(() => { box.hidden = true; }, bad ? 7000 : 3500);
}
const setStatus = (text) => { $("save-status").textContent = text; };
const clone = (value) => JSON.parse(JSON.stringify(value));
const editable = (preset) => !preset.builtin;
function bodyOf(preset) {
  const { id, builtin, ...rest } = preset;
  return rest;
}

// --- gallery ---------------------------------------------------------------------
function thumbnail(preset) {
  const key = JSON.stringify(bodyOf(preset));
  if (!thumbs.has(key)) thumbs.set(key, preset.family === "custom" ? null
      : ULTRON_FAMILIES.has(preset.family) ? ultronSnapshot(preset, 104) : snapshot(preset, 104));
  return thumbs.get(key);
}

function renderGallery() {
  const list = $("preset-list");
  list.replaceChildren();
  for (const preset of presets) {
    const item = document.createElement("li");
    const button = document.createElement("button");
    button.type = "button";
    button.className = `preset${selected && preset.id === selected.id ? " selected" : ""}`;
    const url = thumbnail(preset);
    const picture = url ? Object.assign(document.createElement("img"), { src: url, alt: "" })
                        : Object.assign(document.createElement("span"), { className: "thumb" });
    const text = document.createElement("span");
    const name = Object.assign(document.createElement("span"), { className: "name", textContent: preset.name });
    const tag = document.createElement("span");
    tag.className = "tag";
    tag.textContent = `${FAMILY_LABELS[preset.family]}${preset.builtin ? " · fábrica" : ""}`;
    if (preset.id === activeId) {
      const live = Object.assign(document.createElement("span"), { className: "live", textContent: " · no avatar" });
      tag.append(live);
    }
    text.append(name, tag);
    button.append(picture, text);
    // Picking a preset puts it on the avatar at once, like the owner expects.
    button.addEventListener("click", () => { select(preset.id); useSelected(); });
    item.append(button);
    list.append(item);
  }
  const own = selected && editable(selected);
  $("rename").disabled = !own;
  $("delete").disabled = !own;
  $("use").disabled = !selected || selected.id === activeId;
  $("use").textContent = selected && selected.id === activeId ? "Já está no avatar" : "Usar no avatar";
}

/** A preset with every body control filled: older presets (or an older server) have none. */
function withBody(preset) {
  const body = preset.body || {};
  const fields = BODY_GROUPS.flatMap((group) => group.fields.map(([key, , , , value]) => [key, body[key] ?? value]));
  const regions = Object.fromEntries(BODY_REGIONS.map(([region]) => [region,
    Object.fromEntries(REGION_FIELDS.map(([key, , , , value]) => [key, body.regions?.[region]?.[key] ?? value]))]));
  return { ...preset, body: { ...body, ...Object.fromEntries(fields), regions } };
}

function select(id) {
  const found = presets.find((preset) => preset.id === id);
  if (!found) return;
  selected = withBody(clone(found));
  $("builtin-note").hidden = editable(selected);
  showPreview();
  renderGallery();
  renderControls();
}

// --- controls --------------------------------------------------------------------
// Sections keep the open/closed state the owner left them in when the controls redraw.
const openSections = new Map();
function section(title, open, ...children) {
  const details = document.createElement("details");
  details.open = openSections.get(title) ?? open;
  details.addEventListener("toggle", () => openSections.set(title, details.open));
  const summary = Object.assign(document.createElement("summary"), { textContent: title });
  const group = Object.assign(document.createElement("div"), { className: "group" });
  group.append(...children);
  details.append(summary, group);
  return details;
}

function slider(label, value, min, max, step, onInput) {
  const field = Object.assign(document.createElement("label"), { className: "field" });
  const head = Object.assign(document.createElement("span"), { className: "field-head" });
  const output = document.createElement("output");
  const format = (v) => (step >= 1 ? String(Math.round(v)) : Number(v).toFixed(2));
  output.textContent = format(value);
  head.append(label, output);
  const input = Object.assign(document.createElement("input"), { type: "range", min, max, step, value });
  input.addEventListener("input", () => {
    output.textContent = format(input.value);
    onInput(Number(input.value));
  });
  field.append(head, input);
  return field;
}

function choice(label, value, options, onChange) {
  const field = Object.assign(document.createElement("label"), { className: "field" });
  const head = Object.assign(document.createElement("span"), { className: "field-head", textContent: label });
  const select = document.createElement("select");
  for (const [optionValue, text] of options) {
    select.append(Object.assign(document.createElement("option"), { value: optionValue, textContent: text, selected: String(optionValue) === String(value) }));
  }
  select.addEventListener("change", () => onChange(select.value));
  field.append(head, select);
  return field;
}

function check(label, value, onChange) {
  const field = Object.assign(document.createElement("label"), { className: "check" });
  const input = Object.assign(document.createElement("input"), { type: "checkbox", checked: value });
  input.addEventListener("change", () => onChange(input.checked));
  field.append(input, label);
  return field;
}

function disabledUnless(enabled, field) {
  field.querySelector("select").disabled = !enabled;
  field.classList.toggle("off", !enabled);
  return field;
}

function renderControls() {
  const root = $("controls");
  const scroller = root.parentElement;
  const scrolled = scroller.scrollTop;
  requestAnimationFrame(() => { scroller.scrollTop = scrolled; });
  root.replaceChildren();
  if (!selected) return;
  const p = selected;

  const families = Object.assign(document.createElement("div"), { className: "families" });
  for (const [family, label] of Object.entries(FAMILY_LABELS)) {
    const button = Object.assign(document.createElement("button"), { type: "button", className: "family", textContent: label });
    button.setAttribute("aria-pressed", String(p.family === family));
    button.addEventListener("click", () => change((preset) => { preset.family = family; }, true));
    families.append(button);
  }
  root.append(section("Família", true, families));

  const forms = Object.assign(document.createElement("div"), { className: "families forms" });
  for (const [level, label] of FORM_LABELS) {
    const button = Object.assign(document.createElement("button"), { type: "button", className: "family", textContent: label });
    button.setAttribute("aria-pressed", String(p.form.level === level));
    button.addEventListener("click", () => change((preset) => { preset.form.level = level; }, true));
    forms.append(button);
  }
  root.append(section("Forma", true,
    forms,
    check("Ascender sozinho ao pensar, executar ou alertar", p.form.autoAscend,
      (v) => change((preset) => { preset.form.autoAscend = v; })),
    choice("Transição", p.form.transition, [["instant", "Instantânea (dia a dia)"], ["cinematic", "Cinematográfica (em fases)"]],
      (v) => change((preset) => { preset.form.transition = v; })),
    Object.assign(document.createElement("p"), { className: "note", textContent: "Só muda a aparência: nenhuma forma dá permissão nova à Minerva." }),
  ));

  const colors = Object.assign(document.createElement("div"), { className: "colors" });
  for (const [key, label] of Object.entries(COLOR_LABELS)) {
    const field = Object.assign(document.createElement("label"), { className: "color" });
    const input = Object.assign(document.createElement("input"), { type: "color", value: p.colors[key] });
    input.addEventListener("input", () => change((preset) => { preset.colors[key] = input.value; }));
    field.append(input, label);
    colors.append(field);
  }
  const palettes = Object.assign(document.createElement("div"), { className: "palettes" });
  for (const [name, palette] of PALETTES) {
    const button = Object.assign(document.createElement("button"), { type: "button", className: "palette", textContent: name });
    button.style.setProperty("--swatch", `linear-gradient(90deg, ${palette.secondary}, ${palette.primary}, ${palette.accent})`);
    button.addEventListener("click", () => change((preset) => { Object.assign(preset.colors, palette); }, true));
    palettes.append(button);
  }
  root.append(section("Cores", true, palettes, colors));

  for (const group of GROUPS) {
    const fields = group.fields.map(([part, key, label, min, max, step]) =>
      slider(label, p[part][key], min, max, step, (v) => change((preset) => { preset[part][key] = v; })));
    if (group.title === "Aparência") {
      fields.push(choice("Fundo", p.look.background,
        [["gradient", "Gradiente"], ["solid", "Cor sólida"], ["grid", "Grade holográfica"]],
        (v) => change((preset) => { preset.look.background = v; })));
    }
    root.append(section(group.title, Boolean(group.open), ...fields));
  }
  root.append(bodySection(p));

  const tabs = Object.assign(document.createElement("div"), { className: "state-tabs" });
  for (const state of STATES) {
    const tab = Object.assign(document.createElement("button"), { type: "button", className: "chip", textContent: STATE_LABELS[state] });
    tab.setAttribute("aria-checked", String(state === editState));
    tab.addEventListener("click", () => { editState = state; setPreviewState(state); renderControls(); });
    tabs.append(tab);
  }
  const per = p.states[editState];
  const perState = [
    tabs,
    slider("Velocidade", per.speed, 0, 3, 0.05, (v) => change((preset) => { preset.states[editState].speed = v; })),
    slider("Brilho do estado", per.glow, 0, 3, 0.05, (v) => change((preset) => { preset.states[editState].glow = v; })),
    slider("Escala", per.scale, 0.5, 1.5, 0.01, (v) => change((preset) => { preset.states[editState].scale = v; })),
  ];
  root.append(section("Comportamento por estado", false, ...perState));

  const monitorOptions = [[0, "Padrão do .env (AVATAR_MONITOR)"],
    ...monitors.map((m) => [m.number, `Monitor ${m.number} · ${m.width}×${m.height}${m.primary ? " · principal" : ""}`])];
  root.append(section("Tela", false,
    choice("Modo", p.screen.mode, [["cinema", "Cinema (tela cheia)"], ["focus", "Foco (cartão no canto)"]],
      (v) => change((preset) => { preset.screen.mode = v; }, true)),
    choice("Monitor", p.screen.monitor, monitorOptions, (v) => change((preset) => { preset.screen.monitor = Number(v); })),
    disabledUnless(p.screen.mode === "focus", choice("Canto do cartão (modo foco)", p.screen.corner,
      [["bottom-right", "Embaixo à direita"], ["bottom-left", "Embaixo à esquerda"], ["top-right", "Em cima à direita"], ["top-left", "Em cima à esquerda"]],
      (v) => change((preset) => { preset.screen.corner = v; }))),
    check("Sempre visível (por cima das janelas)", p.screen.alwaysOnTop, (v) => change((preset) => { preset.screen.alwaysOnTop = v; })),
    check("Mostrar o que ouviu", p.screen.showTranscript, (v) => change((preset) => { preset.screen.showTranscript = v; })),
    check("Mostrar a ação em andamento", p.screen.showAction, (v) => change((preset) => { preset.screen.showAction = v; })),
  ));

  root.append(section("Desempenho", false,
    choice("Qualidade", p.performance.quality, [["high", "Cinematográfica (alta)"], ["medium", "Equilibrada (média)"], ["low", "Foco (baixa, menos GPU)"]],
      (v) => change((preset) => { preset.performance.quality = v; })),
    choice("Limite de FPS", p.performance.fps, [[60, "60 FPS"], [30, "30 FPS (menos GPU)"], [0, "Sem limite"]],
      (v) => change((preset) => { preset.performance.fps = Number(v); })),
    check("Reduzir partículas e bloom se o FPS cair", p.performance.autoReduce,
      (v) => change((preset) => { preset.performance.autoReduce = v; })),
  ));
}

// The ascended body (forms 3 and 4): proportions, arms, trail, strands and per-region
// deformations, each group with its own reset. Opening it shows the full form in the preview.
function resetButton(label, onClick) {
  const button = Object.assign(document.createElement("button"), { type: "button", className: "reset", textContent: label });
  button.addEventListener("click", onClick);
  return button;
}
function bodySection(p) {
  const groups = BODY_GROUPS.map((group) => section(group.title, false,
    ...group.fields.map(([key, label, min, max]) =>
      slider(label, p.body[key], min, max, 0.01, (v) => change((preset) => { preset.body[key] = v; }))),
    resetButton("Restaurar padrão", () => change((preset) => {
      for (const [key, , , , value] of group.fields) preset.body[key] = value;
    }, true))));
  const regionTabs = Object.assign(document.createElement("div"), { className: "state-tabs" });
  for (const [region, label] of BODY_REGIONS) {
    const tab = Object.assign(document.createElement("button"), { type: "button", className: "chip", textContent: label });
    tab.setAttribute("aria-checked", String(region === editRegion));
    tab.addEventListener("click", () => { editRegion = region; renderControls(); });
    regionTabs.append(tab);
  }
  const regions = section("Deformar por região", false, regionTabs,
    ...REGION_FIELDS.map(([key, label, min, max]) =>
      slider(label, p.body.regions[editRegion][key], min, max, 0.01, (v) => change((preset) => { preset.body.regions[editRegion][key] = v; }))),
    resetButton("Restaurar esta região", () => change((preset) => {
      for (const [key, , , , value] of REGION_FIELDS) preset.body.regions[editRegion][key] = value;
    }, true)));
  const body = section("Corpo (formas 3 e 4)", false,
    Object.assign(document.createElement("p"), { className: "note", textContent: "Com esta seção aberta, a prévia mostra a forma completa. As partículas ficam em Aparência." }),
    ...groups, regions,
    resetButton("Restaurar todo o corpo", () => change((preset) => {
      for (const group of BODY_GROUPS) for (const [key, , , , value] of group.fields) preset.body[key] = value;
      for (const [region] of BODY_REGIONS) for (const [key, , , , value] of REGION_FIELDS) preset.body.regions[region][key] = value;
    }, true)));
  bodyPreview = body.open;
  body.addEventListener("toggle", () => { bodyPreview = body.open; });
  return body;
}

// --- editing and saving ----------------------------------------------------------
let saveTimer = 0;
let copying = null;

async function change(edit, rerender = false) {
  if (!selected) return;
  if (!editable(selected)) {
    // A built-in preset stays as shipped: the first change makes the owner's own copy.
    if (!copying) copying = copyOf(selected, `${selected.name} (meu)`);
    await copying;
    copying = null;
  }
  edit(selected);
  showPreview();
  if (rerender) renderControls();
  setStatus("Salvando…");
  clearTimeout(saveTimer);
  saveTimer = setTimeout(save, 400);
}

async function save() {
  clearTimeout(saveTimer);
  if (copying) await copying;
  try {
    const { preset } = await api(`/api/presets/${encodeURIComponent(selected.id)}`, { method: "PUT", body: { preset: bodyOf(selected) } });
    const index = presets.findIndex((p) => p.id === preset.id);
    if (index >= 0) presets[index] = preset;
    setStatus("Salvo");
    renderGallery();
    return true;
  } catch (error) {
    setStatus("");
    toast(`Não salvou: ${error.message}`, true);
    return false;
  }
}

async function copyOf(preset, name) {
  const { preset: created } = await api("/api/presets", { method: "POST", body: { preset: { ...bodyOf(preset), name } } });
  presets.push(created);
  selected = clone(created);
  $("builtin-note").hidden = true;
  renderGallery();
  toast(`Criei "${created.name}" para você editar.`);
  return created;
}

function askName(title, value) {
  const dialog = $("name-dialog");
  $("name-title").textContent = title;
  $("name-input").value = value;
  dialog.showModal();
  return new Promise((resolve) => {
    dialog.addEventListener("close", () => resolve(dialog.returnValue === "ok" ? $("name-input").value.trim() : null), { once: true });
  });
}

function confirmDelete(name) {
  const dialog = $("confirm-dialog");
  $("confirm-text").textContent = `Excluir "${name}"? Não dá para desfazer.`;
  dialog.showModal();
  return new Promise((resolve) => dialog.addEventListener("close", () => resolve(dialog.returnValue === "ok"), { once: true }));
}

$("duplicate").addEventListener("click", async () => {
  const name = await askName("Nome da cópia", `${selected.name} (cópia)`);
  if (name) await copyOf(selected, name).then(() => renderControls()).catch((e) => toast(e.message, true));
});
$("rename").addEventListener("click", async () => {
  const name = await askName("Novo nome", selected.name);
  if (!name) return;
  selected.name = name;
  await save();
});
$("delete").addEventListener("click", async () => {
  if (!(await confirmDelete(selected.name))) return;
  try {
    const { active } = await api(`/api/presets/${encodeURIComponent(selected.id)}`, { method: "DELETE" });
    presets = presets.filter((p) => p.id !== selected.id);
    activeId = active;
    select(activeId);
    toast("Preset excluído.");
  } catch (error) { toast(error.message, true); }
});
$("export").addEventListener("click", async () => {
  try {
    const { path } = await api("/api/export", { method: "POST", body: { id: selected.id } });
    toast(`Exportado em ${path}`);
  } catch (error) { toast(error.message, true); }
});
$("import").addEventListener("change", async (event) => {
  const file = event.target.files[0];
  event.target.value = "";
  if (!file) return;
  try {
    if (file.size > 200 * 1024) throw new Error("arquivo grande demais para um preset");
    const data = JSON.parse(await file.text());
    const { preset } = await api("/api/presets", { method: "POST", body: { preset: data } });
    presets.push(preset);
    select(preset.id);
    toast(`Importado: ${preset.name}`);
  } catch (error) {
    toast(`Não importou: ${error instanceof SyntaxError ? "o arquivo não é um JSON válido" : error.message}`, true);
  }
});
$("save").addEventListener("click", async () => {
  if (!selected) return;
  if (!editable(selected)) {
    toast("Esse é um preset pronto: mude algo e eu crio a sua cópia para salvar.");
    return;
  }
  if (await save()) toast(`"${selected.name}" salvo.`);
});
async function useSelected() {
  if (!selected || selected.id === activeId) return;
  try {
    // Anything still waiting to be saved goes first, so the avatar shows what is on screen.
    if (editable(selected) && !(await save())) return;
    await api("/api/active", { method: "POST", body: { id: selected.id } });
    activeId = selected.id;
    renderGallery();
    toast(`"${selected.name}" está no avatar.`);
  } catch (error) { toast(error.message, true); }
}
$("use").addEventListener("click", useSelected);
$("show-avatar").addEventListener("click", () =>
  api("/api/window", { method: "POST", body: { command: "show" } }).catch((e) => toast(e.message, true)));

// --- preview simulator -----------------------------------------------------------
function setPreviewState(state) {
  previewState = state;
  for (const chip of $("state-chips").children) chip.setAttribute("aria-checked", String(chip.dataset.state === state));
}
for (const state of STATES) {
  const chip = Object.assign(document.createElement("button"), { type: "button", className: "chip", textContent: STATE_LABELS[state] });
  chip.dataset.state = state;
  chip.setAttribute("role", "radio");
  chip.addEventListener("click", () => { setPreviewState(state); editState = state; renderControls(); });
  $("state-chips").append(chip);
}
setPreviewState("idle");
renderer.enablePointer();
setInterval(() => {
  const fps = ultron.kind ? ultron.fps : renderer.fps;
  $("fps").textContent = fps ? `${fps} FPS${!ultron.kind && renderer.reduce ? " · efeitos reduzidos" : ""}` : "";
}, 1000);
let voiceClock = 0;
setInterval(() => {
  voiceClock += 0.05;
  const talking = $("simulate-voice").checked;
  // A made-up speech envelope: syllables (fast) inside phrases (slow), for the preview only.
  const amplitude = talking ? Math.max(0, Math.sin(voiceClock * 9) * 0.5 + 0.5) * (0.4 + 0.6 * Math.abs(Math.sin(voiceClock * 1.3))) : 0;
  const frame = { state: previewState, amplitude, form_level: bodyPreview ? 4 : 0 };
  renderer.setFrame(frame);
  ultron.setFrame(frame);
}, 50);

// --- start -----------------------------------------------------------------------
async function load() {
  const data = await api("/api/presets");
  presets = data.presets;
  activeId = data.active;
  monitors = (await api("/api/monitors")).monitors;
  select(activeId);
}
connect({
  onPreset: (preset) => { activeId = preset.id; renderGallery(); },
  onLink: (up) => { if (!up) setStatus("Minerva desconectado"); else if ($("save-status").textContent === "Minerva desconectado") setStatus(""); },
});
load().catch((error) => toast(`Não carregou os presets: ${error.message}`, true));
