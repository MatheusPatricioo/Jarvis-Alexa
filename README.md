# Jarvis-Alexa

> "Alexa, pede pro meu jarvis abrir o VS Code."

**Control a Windows PC by voice — through an Amazon Echo or other input adapters —
with the local Jarvis core as the brain and orchestrator, optional model adapters for free-form phrases, and a closed allowlist deciding what can run.**

[![CI](https://github.com/MatheusPatricioo/Jarvis-Alexa/actions/workflows/ci.yml/badge.svg)](https://github.com/MatheusPatricioo/Jarvis-Alexa/actions/workflows/ci.yml)
![Python 3.12+](https://img.shields.io/badge/python-3.12%2B-blue)
![Platform: Windows](https://img.shields.io/badge/platform-Windows-0078D6)

[How it works](#how-it-works) · [Features](#features) · [Quick start](#quick-start) ·
[Voice commands](#voice-commands) · [Security](#security) ·
[Troubleshooting](#troubleshooting) · [Roadmap](#roadmap) ·
[References](#reference-projects)

Alexa is only an optional input/output adapter — the ears and the mouth when it
is enabled, never the brain and never required for the core to run. The local Jarvis core on the PC is the brain and orchestrator: it receives input, keeps state and context, decides the flow, validates actions against the allowlist and coordinates adapters. Fixed commands run directly in the core; free-form phrases may be routed to a replaceable model adapter. Jarvis answers through
the Echo, in a voice different from Alexa's.

**Status:** the local core (the PC agent) and the optional Alexa skill adapter are implemented and covered by unit tests.
Starting with Windows, the spoken confirmation when an action finishes, and the PC
microphone are still planned. See the [roadmap](#roadmap).

## The problem

The PC is a desktop with no Bluetooth and no speakers, and Alexa cannot see it.
Starting the day or switching between work, study and games means opening everything by
hand. The goal is to say one phrase and have the PC set itself up.

## How it works

```mermaid
flowchart LR
    USER([User]) -- voice --> ECHO[Optional Echo / Alexa adapter]
    ECHO -- intent --> SKILL[Optional custom skill in the cloud]
    SKILL -- publishes JSON command --> BROKER[Cloud MQTT broker]
    BROKER -- outbound connection, no open port --> AGENT[Local Jarvis core / orchestrator on the PC]
    AGENT -- fixed command --> ALLOW[Action allowlist]
    AGENT -. free-form phrase .-> CLAUDE[Optional Claude API adapter proposes one action]
    CLAUDE -. validated tool .-> ALLOW
```

1. **[`jarvis-skill`](jarvis-skill/README.md)** (optional Alexa input/output adapter; Alexa-hosted, Python) understands the
   phrase, publishes a short command to the broker and answers right away, without
   waiting for the PC.
2. **The cloud MQTT broker** is the meeting point. The PC only makes an outbound
   connection, so no router port is opened.
3. **[`jarvis-agent`](jarvis-agent/README.md)** (Python, on the PC) is the local core and orchestrator — the brain. It receives input, keeps state and context, decides the flow, coordinates adapters, and runs the command only
   if its action is in the allowlist, then publishes the result.
4. **Model routing inside the local core** (`jarvis-brain` module, not a separate brain) handles only free-form phrases. Local rules and fixed commands need no model; a local model via Ollama is the planned free default when model help is needed, and the Claude API is an optional, replaceable adapter the core may call by routing for complex phrases (off, with no key, by default). The chosen model only proposes
   one allowlisted tool and its parameter; the core validates it against the allowlist before anything runs. No model, local or external, runs free commands or grants itself permission.

A command on `jarvis/pc/commands`, and the result on `jarvis/pc/events`:

```json
{ "action": "open_app", "target": "vscode", "request_id": "a1b2c3" }
```

```json
{ "request_id": "a1b2c3", "action": "open_app", "status": "done", "detail": "opened 'vscode'" }
```

## Features

Checked items are implemented in this repository. Unchecked items are planned.

### PC control

- [x] `open_app`: open a program listed in `apps.json`
- [x] `open_url`: open a website, `https://` only
- [x] `lock_computer`: lock the Windows screen
- [x] `create_project`: create a project folder inside one fixed root folder
- [x] `start_work_setup`, `start_game_mode`, `arrived_home`: routines whose steps are
      configured in `routines.json`
- [ ] Game mode also closes the work apps

### Local core and model adapters

- [x] Free-form phrases become a proposed tool choice through the optional Claude API adapter's tool use; the local core remains the brain and orchestrator
- [x] Parameters are validated by the local core's own code (the allowlist) before anything runs; no model, local or external, grants itself permission
- [x] A phrase with no matching action runs nothing
- [x] Model routing: known commands run directly, with no AI call and no AI cost. Other
      phrases may go to a replaceable model adapter — today the optional Claude API adapter, fast and cheap model first, escalating to the stronger one only when
      the phrase is ambiguous or complex. Claude is never required for the core to run; a local model via Ollama is the planned free default model adapter, not implemented yet
- [ ] More input adapters, same local core: text, the PC microphone when in
      front of it, the optional Echo/Alexa adapter in any room, and future channels such as a phone call, all going through the same local core and the same allowlist
- [ ] Spoken confirmation before any destructive or irreversible action
- [ ] Conversation with context from the PC

### Voice

- [x] SSML replies in an Amazon Polly pt-BR voice, different from Alexa's
- [ ] Pre-generated MP3 with a custom voice for fixed phrases
- [ ] Spoken confirmation when the action finishes on the PC

### Infrastructure and reliability

- [x] pt-BR custom skill publishing JSON commands over MQTT with TLS
- [x] Outbound-only agent that reconnects after a dropped connection
- [x] Every received command and its outcome is logged
- [x] Secrets in `.env`, outside Git
- [ ] Log which layer decided each command, to measure cost and accuracy
- [ ] Agent starting with Windows

### Later, if it makes sense

- [ ] Wake-on-LAN: turn the PC on by voice
- [ ] Echo announcing PC events: build finished, 3D print done, long task done (including an optional Claude task)
- [ ] Home Assistant as a bridge to the rest of the house
- [ ] Windows-MCP with a limited set of tools
- [ ] Screen vision with a local model, so screenshots never leave the machine

## Quick start

### Requirements

| Requirement | Used for |
|---|---|
| Windows PC with Python 3.12+ | Running `jarvis-agent` |
| MQTT broker with TLS, for example HiveMQ Cloud | Connecting the skill to the PC |
| Two broker users | Skill: publish commands. PC: read commands, publish events |
| Amazon developer account and an Echo on the same account | Running `jarvis-skill` |
| Anthropic API key, optional and off by default | Only if the core routes a complex free-form phrase to the optional Claude API adapter. Fixed commands and the local core work without it |

### 1. Install the agent

```powershell
git clone https://github.com/MatheusPatricioo/Jarvis-Alexa.git
cd Jarvis-Alexa\jarvis-agent
py -m venv .venv
.venv\Scripts\Activate.ps1
pip install -r requirements.txt
```

### 2. Configure it

```powershell
copy .env.example .env
copy apps.example.json apps.json
copy routines.example.json routines.json
```

- `.env`: the broker credentials of the PC user, and the file and folder paths on this
  machine. The example paths point to drive `D:`. `ANTHROPIC_API_KEY` is optional and off by default; it only enables the optional Claude API adapter, and the local core runs without it.
- `apps.json`: the real path of each `.exe`. Only these programs can be opened.
- `routines.json`: the steps of each routine.

### 3. Run it

```powershell
py -m jarvis_agent.main
```

### 4. Test it without Alexa

With a client such as MQTT Explorer, publish this to `jarvis/pc/commands`:

```json
{ "action": "open_app", "target": "vscode", "request_id": "test-1" }
```

VS Code should open, and `jarvis/pc/events` should receive a `done` result. Then try
`{ "action": "run_shell" }`: it must come back as `failed`, with nothing executed.

### 5. Connect Alexa (optional adapter)

Follow the [skill deployment steps](jarvis-skill/README.md#como-subir-passo-a-passo).
The guides inside each component are in Portuguese.

## Voice commands

Start with **"Alexa, pede pro meu jarvis..."**. Phrases are in Brazilian Portuguese.

| Phrase | Action | What it does |
|---|---|---|
| "abrir o VS Code" | `open_app` | Opens VS Code |
| "modo trabalho" | `start_work_setup` | Example config: VS Code, PhpStorm and Chrome |
| "modo jogo" | `start_game_mode` | Example config: Steam |
| "bloquear o PC" | `lock_computer` | Locks the Windows screen |
| "papai chegou" | `arrived_home` | Example config: Chrome and YouTube, with a welcome reply |
| "quero abrir o YouTube" | `free_text` → local core routing → optional model adapter → `open_url` | Opens YouTube in the browser |

Free-form phrases start with "quero", "preciso", "faz", "manda" or "pede". That is what
routes them through the local core's model routing (today, the optional Claude API adapter when enabled) instead of to a fixed command.

## Security

A voice assistant that controls a PC is an attack surface. The rules:

- The agent only runs actions from the **allowlist**. Spoken text never becomes a
  terminal command.
- A model adapter only **proposes** a tool. The local core checks the tool and its parameter against the allowlist, then executes. No model, local or external, executes free commands or grants itself permission.
- No action deletes, moves or overwrites files.
- `open_url` only accepts `https://`. `create_project` only creates folders inside one
  fixed root, and fails if the name already exists.
- Routines can only use allowlisted actions, never another routine or a free-form phrase.
- Use separate broker users: the skill only publishes to `commands`; the PC only reads
  `commands` and writes to `events`. These permissions are set in the broker.
- Passwords and the API key stay in `.env`, outside Git. No router port is opened.

**What leaves the PC:** only when the optional Claude API adapter is enabled and the core routes a phrase to it, the text of that free-form phrase and the names listed in `apps.json`
go to the Claude API; with no key, nothing is sent there. Results go to the MQTT broker. Voice is processed by Alexa.

## Platform limits that shape the design

- **About 8 seconds** is what a skill has to answer. That is why it publishes the command
  and replies immediately, without waiting for the PC core or any model adapter.
- **The wake word** must be one of Amazon's options, so it cannot be "Jarvis". The skill's
  invocation name is "meu jarvis", because a single word is not accepted.
- **A skill in development** is only available on Echos of the same account. It does not
  need to be published to the store.
- **The PC has no speakers**, so spoken feedback through the Alexa adapter comes from the Echo; the local core itself does not depend on it.

## Troubleshooting

The agent logs to the terminal and to `jarvis-agent.log` inside `LOG_DIRECTORY`.

| Symptom | Cause and fix |
|---|---|
| `missing environment variables: ...` | Fill in the listed names in `jarvis-agent/.env` |
| `routines file not found` | Copy `routines.example.json` and check `ROUTINES_FILE` |
| `connection refused` in the log | Check the broker username, password and permissions |
| `app '...' is not in the allowlist` | Add the program to `apps.json` and restart the agent |
| `action 'free_text' is not allowed` | `ANTHROPIC_API_KEY` is empty, so the optional Claude API adapter is off; fixed commands and the local core still work |
| `action 'start_work_setup' is not allowed` | That routine is missing from `routines.json` |
| Jarvis says "Não consegui falar com o PC agora" | The skill could not reach the broker. Check `lambda/.env` |
| Jarvis confirms, but nothing happens | The skill does not wait for the PC. Check that the agent is running, then its log |

## Development

Each component has its own tests. From the repository root, inside a virtual environment:

```powershell
pip install -r jarvis-agent\requirements-dev.txt -r jarvis-skill\lambda\requirements.txt
cd jarvis-agent
py -m pytest
cd ..\jarvis-skill\lambda
py -m pytest
```

CI also runs ruff, strict mypy and security checks. The code is split into layers, with
dependencies pointing inward. The [agent guide](jarvis-agent/README.md) explains the
layers and the patterns used.

## Roadmap

Checked means the code is in this repository with unit tests.

- [ ] **Stage 0, optional**: try the idea in 30 minutes with TRIGGERcmd.
- [x] **Stage 1**: the PC obeys a message, without Alexa.
- [x] **Stage 2**: first real action, `open_app`, with an allowlist and published results.
- [x] **Stage 3**: Alexa joins as an optional input/output adapter, with a pt-BR custom skill and `OpenAppIntent`. The local core remains the brain and does not depend on it.
- [ ] **Stage 4**: more fixed actions. Work mode, game mode and screen lock are done.
      Closing the work apps in game mode is missing.
- [x] **Stage 5**: custom SSML voice and the "papai chegou" routine.
- [x] **Stage 6**: the local core routes free-form phrases to the optional Claude API adapter, which only proposes an allowlisted action. Claude is a routed tool here, not the brain, the center of the system, or a required dependency; a local model via Ollama is the planned free default model adapter.
- [ ] **Stage 7**: reconnection is done. Starting with Windows, the execution
      confirmation and a short portfolio video are missing.
- [ ] **Stage 8, cinematic command center**: a full-screen Jarvis interface for the monitors, with a locked/standby state, a zoom-in activation animation, live transcription of the conversation, the action being executed and a clear result state. Voice or gesture can wake the interface and open dashboards, but never replaces Windows PIN, password or biometrics.
  - **Panel structure, not a new brain**: visual reference https://www.instagram.com/reel/DfGKCx4xX-_/ . Copy the panel structure, not the brain or the visual excess; it is a reference for panel structure only, not a dependency and not a copy of a Claude Code-based brain. The local Jarvis core remains the brain; Claude may be an optional tool reached through routing, not the center of the system. The panel is the interface for the whole system, Avatar Studio (Stage 9) controls the appearance of the core/orb, and the allowlist still validates every real action.
  - **Three interface modes**: Cinema Mode, with a large avatar/orb, transcript, state, current action and activation zoom; Panel Mode, with the avatar at the center and a clickable graph around it; and Focus Mode, small and discreet, with only state, action and alerts.
  - **Panel Mode graph**: nodes for skills, allowed tools, projects, authorized memory/notes, devices, connected services and system state. The left panel shows calendar, goals, reminders and status; the right panel shows chat, transcript and recent history. Clicking a node opens its details and highlights its connections, and the graph supports search and zoom.
  - **Project graph / open in IDE** (unchecked — not implemented): saying “Jarvis, projetos” opens an interconnected project map in Panel Mode. Visual reference: https://www.instagram.com/reel/DhRM4y5xz71/ . The important part is the neural-network feeling from that reference: a dark full-screen space filled with glowing project nodes, dense colored connection lines, clusters, depth and camera movement, as if Jarvis were showing the inside of Matheus's working memory. It must not become a generic dashboard, a grid of cards, a static mind map or a decorative background with project names pasted on top.
    - **Opening sequence**: the Jarvis orb/core expands, project nodes ignite around it and connection lines draw themselves between related projects, agents, tools, repositories, tasks and status. The camera starts wide enough to show the whole network, then can fly/zoom through it. Reduced-motion mode skips the cinematic flight and opens directly on the readable map.
    - **Camera and navigation**: mouse wheel/pinch zoom, drag to pan, smooth camera flight when a project is selected, parallax/depth between node layers, and semantic zoom. Far away, only major project clusters and labels are readable; closer, each project reveals its agents, tools, repository, tasks and status; closest, the selected project opens its detail panel without losing the surrounding network. Voice commands can focus a project, zoom in/out, return to the whole map and open the selected project.
    - **Node anatomy**: project nodes are the large hubs. Smaller connected nodes represent agents, tools/skills, repository, local folder, preferred IDE/app, tasks/goals and live status. Edge color/weight distinguishes relationship type, such as uses, depends on, belongs to, opens with and blocked by. A subtle pulse may travel along active connections; idle connections stay dim so the map remains readable.
    - **Selection behavior**: hovering a node highlights it and its direct connections while dimming unrelated nodes. One click selects the project, flies the camera toward it and opens details such as current branch, latest commit, pending tasks, related agents and last result when those sources are connected. Double-click, Enter or an explicit “open” action opens the project. Escape/back returns to the previous zoom level. Search focuses and flies to the matching node instead of opening a separate list page.
    - **Open-in-IDE actions**: an explicit “open in PhpStorm” action opens that project's registered local folder in PhpStorm. Other projects may open in VS Code, Godot, a terminal or GitHub according to their registered preference. A direct voice command such as “Jarvis, abre a capivara no PhpStorm” may skip the map. The graph must show which app will open before the action runs.
    - **Project registry**: projects come from a local registry such as `projects.yaml`, with stable id, name, aliases, cluster/color, local folder, preferred IDE/app, repository URL, related agents/tools, status source and optional task/goal links. The registry is validated data, not executable code. Example shape only: `id`, `name`, `aliases`, `path`, `open_with`, `repository`, `agents`, `tools`, `cluster`.
    - **Safety boundary**: opening a project is a real action validated by the local core against the allowlist. Only registered folders and registered apps may be opened; paths are never invented by a model; no free-form shell command comes from the graph, the registry, a click or a voice phrase; and selecting/zooming a node grants no permission by itself.
    - **Performance and fallback**: node/edge count, FPS, GPU and memory are measured on Matheus's RTX 4060 with Ollama running. Quality presets reduce particles, glow, pulses and depth before they reduce readability or voice responsiveness. If the graph renderer freezes or crashes, Jarvis falls back to a simple searchable project list and the voice/text core keeps working.
    - **Acceptance criteria**: “projetos” opens the neural map; zooming changes the level of detail without labels becoming unreadable; hovering/clicking highlights the correct connections; selecting a project flies to it and shows details; “open in PhpStorm” opens the correct registered folder; an unregistered project, folder or app is refused and reported; search flies to the matching project; reduced-motion opens without cinematic flight; and a renderer failure does not stop Jarvis.
    - **Suggested build order**: registry schema and validation; static project graph from real registered projects; camera pan/zoom and semantic zoom; hover/selection/detail panel; open-in-IDE through the allowlist; voice focus/open commands; live status/task/agent connections; opening animation, pulses and performance pass.
  - **Object Studio / 3D viewing in the panel**: open a model and rotate, zoom, move and inspect it with mouse/touch and, optionally, webcam/MediaPipe hand gestures. Visual reference for 3D manipulation and connected fabrication: https://www.instagram.com/reel/DfdNEg4T8Mg/
  - **Fabrication / 3D-printer node** in the device graph, with printer state, selected file/model, progress and errors. Sending a job to print is a real action: only through a printer-specific adapter, inside the allowlist, with explicit user confirmation before starting, showing the file, material/resin or filament, estimated time when available and destination. A gesture alone never starts a print, and manipulating the virtual model grants no permission to print and does not replace Windows authentication.
  - **Privacy and safety**: sensitive content is not dumped on the main screen; email, calendar and memory are optional sources, off until the user connects them; clicking a tool never runs a dangerous action without confirmation; the panel grants no new permission; camera/gestures are optional and off by default; and if the panel freezes, Jarvis keeps working by voice/text.
  - **Backend event contract**: the Python backend sends the interface state, voice amplitude, transcript, current action, action status, active node and active model, extending the Stage 9 visual contract. States are `idle`, `listening`, `thinking`, `speaking`, `executing`, `error` and `locked`.
  - **Suggested panel build order**: Cinema Mode; static graph of skills/tools/projects/devices; node details and connections; 3D viewing/manipulation (Object Studio); calendar/goals/status; authorized memory and search; optional integrations, with the 3D-printer integration later as an optional adapter; then gestures and multi-device scenes.
- [ ] **Call Jarvis**: an authenticated phone-call channel, so Jarvis appears as a contact and can be called from outside the room. The call reaches the same local core (the brain) and allowlist as Alexa and the PC microphone; caller identity is verified by the channel, voice alone is not authentication, and sensitive actions still require confirmation.
- [ ] **Multi-device scenes**: one command can wake the PC monitors, brighten the room lights and ask paired phones or tablets to open an approved app or play the same favorite song. Each device runs only its own allowlisted actions, reports success or failure separately, and locked phones are never bypassed: they wake and continue only after the owner unlocks them or through an operating-system feature that already authorizes the action.
- [ ] **Stage 9 — Avatar Studio**: a customization screen with a live preview for choosing and mixing how Jarvis looks, without changing the local core (the brain), voice, memory, permissions or allowlist. The avatar is a skin over the same assistant, so swapping it never grants new actions.
  - **Visual families** (swappable): holographic orb, liquid glass, particle sphere, Circuit, Membrane, Shards, Iris and minimal marble. A future Capivara Mode may join as an optional themed variation.
  - **Customization menu**: colors, brightness/bloom, transparency, core size, particles, wireframe, rings/shells, rotation, deformation, background, voice reaction, per-state behavior, visible transcript/action, position/monitor, cinema/discreet/always-visible modes and performance/FPS/quality.
  - **Starter presets**: Jarvis Classic, Ultron, Samantha, Circuit, Membrane, Shards, Focus Mode and Cinema Mode. Presets can be duplicated, renamed, edited, exported and imported as validated JSON. A preset is data, not executable code: importing one must never run arbitrary script or grant any new permission.
  - **Visual contract**: the Python backend sends state, voice amplitude, transcript, current action and action status over WebSocket. Minimum states: `idle`, `listening`, `thinking`, `speaking`, `executing`, `error` and `locked`.
  - **Camera and gestures** are optional and off by default. A gesture may rotate, zoom, switch presets and wake the interface, but it never replaces the Windows PIN, password or biometrics.
  - If the renderer freezes or crashes, Jarvis keeps working by voice and text.
  - **MIT references** to study and adapt, with credit and the MIT license preserved:
    - Ultron Orb — holographic visual and gestures: https://github.com/SAGAR-TAMANG/ultron-by-sagar-builds
    - Samantha UI — state/voice-amplitude integration over WebSocket: https://github.com/desertcache/samantha-ui
    - Ship Notes — orb variations: https://github.com/aqualang89/shipnotes-components
    - Talking Marble — lightweight component: https://github.com/imjustinliao/Talking-Marble
  
  -	**Dust	mode	reference**	(unchecked	—	reference	only,	not	implemented):
        Matheus	wants	a	dust/particle-nebula	presence	mode	in	Avatar	Studio,	as	an	alternative	to	the	compact	orb	and	the	Orb	Ascension	deity	form.	It	is	visual	presentation	only	and	must	not	change	the	brain,	memory,	personality,	tools,	allowlist,	authentication	or	confirmation.
      -	**Primary	reference**:	https://github.com/aqualang89/shipnotes-components	—	specifically	**Dust	Orb**:	a	moving	dust	cloud	with	an	inner	light,	five	assistant	states,	bundled	Three.js,	automatic	particle	density,	Canvas	fallback	and	MIT	license.	Adapt	selectively,	with	credit	and	the	license	notice	preserved;	do	not	import	the	whole	repository	or	unrelated	components.
      -	**Audio	behavior	reference**	(same	repository):	**Voice	Orb**	—	12,000	WebGL	particles	reacting	to	live	microphone/page	audio;	bass	moves	the	whole	sphere,	highs	throw	sparks	from	the	edge;	idle/listening/thinking/speaking	states;	one	JavaScript	file,	no	libraries;	audio	stays	in	the	browser.	Use	it	as	a	behavior	reference	for	amplitude/frequency	mapping,	not	as	a	mandatory	dependency.
      -	**Secondary	shader-lab	reference**:	https://github.com/abektes/lumaform-orb	—	Nebula/Gyroid	Nebula	engine	and	many	assistant-orb	shader	engines;	microphone	amplitude	reduced	locally,	but	the	pre-1.0	API	may	change.	Study	only;	do	not	adopt	it	as	a	core	dependency	without	an	audit	and	Matheus	approval.
      -	**Required	Jarvis	states**:	idle/rest,	listening,	thinking,	speaking,	executing/tool,	error	and	muted/locked.	Dust	density,	swirl	speed,	inner	light,	expansion	and	spark	emission	change	by	state;	muted	must	be	unmistakable	and	must	stop	listening.	Speaking/listening	amplitude	comes	from	local	audio	analysis	or	a	backend	amplitude	value;	raw	audio	is	not	stored	or	sent	for	the	visual	effect.
      -	**Performance/accessibility**:	automatic	particle	count	by	device/GPU;	a	frame-time	guard	that	reduces	particles	before	dropping	voice	responsiveness;	pause/reduce	when	hidden;	Canvas	or	static	fallback;	a	reduced-motion	option;	and	a	form	lock	so	the	user	can	stay	in	Dust,	the	compact	orb	or	Orb	Ascension	and	disable	auto-switching.
      -	**Avatar	Studio	preset	fields**:	`mode=dust`,	palette,	density,	swirl,	inner-light	intensity,	audio	reactivity,	spark	threshold,	state	mapping	and	reduced	motion.	A	preset	remains	validated	JSON	data	only	—	no	executable	code	and	no	permission	grant.
      -	**Dust	mode	acceptance	criteria**:
      -	[	]	Dust	mode	is	selectable	in	Avatar	Studio.
      -	[	]	State	changes	are	visible	without	a	label.
      -	[	]	Voice	amplitude	moves	the	dust	without	raw-audio	storage.
      -	[	]	The	muted	state	is	clear.
      -	[	]	Weak-GPU	fallback	keeps	the	core	responsive.
      -	[	]	Switching	between	Dust,	compact	orb	and	Orb	Ascension	does	not	change	permissions	or	personality.
      -	[	]	MIT	credit/license	notice	is	preserved	for	adapted	code.
      -	**Optional	humanoid	mode**	(unchecked	—	reference	only,	not	implemented):
      -	A	user-selectable	Avatar	Studio	family,	off	by	default,	as	an	alternative	to	Dust,	the	compact	orb	and	Orb	Ascension.	Visual	presentation	only;	no	change	to	brain,	memory,	personality,	tools,	allowlist,	authentication	or	confirmation.	The	user	can	lock	the	form	and	disable	auto-switching.
      -	**Desired	look**:	a	faceless	luminous	humanoid	silhouette/contour	in	neon	lines	and	particles,	with	a	smoke/energy	background	and	an	optional	purple/orange	palette	preset,	while	the	Jarvis	default	green-cyan	identity	remains	available.	Do	not	copy	a	specific	person's	likeness	or	import	a	sexualized	ready-made	avatar/model	without	a	clear	license	and	Matheus	approval.
      -	**Transition**:	Dust	particles	gather	into	the	humanoid	contour	for	conversation,	dissolve	back	to	Dust	at	rest,	and	can	ascend	to	the	approved	Orb	Ascension	form	for	important	moments.	Transitions	must	be	interruptible	and	reduced-motion	friendly.
      -	**Reference	1**:	https://github.com/aqualang89/shipnotes-components	—	**AI	Face	Flow**:	a	180,000	particle	stream	flows	into	a	talking	face,	turns/looks	and	dissolves	after	the	reply;	API	`beginResponse`/`setLevel`/`endResponse`;	Three.js,	about	8	MB	of	particle	data,	MIT.	Adapt	selectively	with	credit/license	notice;	do	not	import	the	whole	repository.
      -	**Reference	2**:	https://github.com/pixiv/three-vrm/	—	a	VRM	humanoid	avatar	runtime	for	Three.js,	with	expressions,	gaze/look-at	and	spring	bones;	MIT	library.	A	model/VRM	asset	license	is	separate	and	must	be	verified	before	inclusion/redistribution.
      -	**Reference	3**:	https://github.com/interviewflowai/talking-avatar	—	ready	female/male	3D	avatars	and	real-time	lip	sync	from	any	audio	in	the	browser;	MIT	code/model/avatars	according	to	the	repository.	Use	as	a	lip-sync/avatar	reference;	verify	the	exact	asset	terms	before	adapting.
      -	**States**:	idle,	listening,	thinking,	speaking,	executing,	error	and	muted.	Speaking	uses	local	amplitude/viseme	data;	raw	audio	is	not	stored/sent	for	the	visual	effect.	Camera/gesture	is	optional	and	off	by	default;	face/presence	never	replaces	the	Windows	PIN/password/biometrics	or	action	confirmation.
      -	**Performance**:	particle/model	quality	scales	by	GPU,	with	a	frame-time	guard,	pause	when	hidden	and	fallback	to	Dust/compact	orb/static	silhouette;	no	renderer	failure	may	stop	the	voice/text	core.
      -	**Avatar	Studio	preset	fields**:	`mode=humanoid`,	model	reference,	palette,	contour	intensity,	particle	density,	dissolve	amount,	lip-sync	sensitivity,	gaze	on/off,	auto-transition	rules	and	reduced	motion.	A	preset	is	validated	JSON	only	—	no	executable	code	and	no	permission	grant.
      -	**Humanoid	mode	acceptance	criteria**:
      -	[	]	Humanoid	mode	is	selectable	as	an	optional	mode.
      -	[	]	Dust-to-humanoid	dissolve	works.
      -	[	]	Lip	sync	follows	TTS	amplitude/viseme.
      -	[	]	The	muted	state	is	clear.
      -	[	]	Weak-GPU	fallback	works.
      -	[	]	Model	and	code	licenses	are	recorded.
      -	[	]	Switching	form	does	not	change	permissions	or	personality.
      - **Suggested build order**: MVP with one family, the main controls, four presets and local saving; then real states over WebSocket; then new families; optional gestures; monitors and cinema mode; export/import and a local gallery.

- [ ] **Stage 10 — Orb Ascension / deity form**: an advanced visual mode where the spherical Jarvis orb evolves from a compact core into a complete, deity-like presence. This extends Stage 9 Avatar Studio; it is not a realistic human avatar and not a new brain. The local Jarvis core remains the brain/orchestrator, the model remains replaceable, and the allowlist still validates every real action. Ascension is presentation only: it must not change memory, personality, permissions, tools, authentication or confirmation rules.
  - **Form progression**: design the avatar as a transformation ladder, not a single static model: (1) compact orb/core for Focus Mode; (2) expanded orb with rings, shells, particles and orbiting nodes for Panel Mode; (3) ascended form where the core opens into a luminous upper-body/deity silhouette made of light, particles, wireframe, glass or energy, with the orb remaining visible as the heart/core; (4) full cinematic presence for major moments, filling the screen with halo, wings/rings, orbiting glyphs/nodes and the command graph around it. The user can lock any form, disable auto-ascension, or return instantly to the compact orb.
  - **When it ascends**: ascension is triggered by explicit user command, selected preset, or clear system states such as activation, deep thinking, executing an approved multi-step scene, presenting a result, alert/error, or entering Cinema Mode. It must not ascend randomly during ordinary chat, and it must never imply that Jarvis gained new permission. A locked/restricted state should look contained or dimmed, not more powerful.
  - **Visual construction**: build the deity form from procedural layers rather than a photorealistic human mesh: central core, inner sphere, rotating rings/shells, particle field, light rays, translucent torso/head silhouette, shoulder/arm arcs or wing-like structures, halo, orbiting tool/project nodes and shader effects such as bloom, fresnel, noise displacement, chromatic edge glow and voice-reactive pulsing. Keep the silhouette abstract and divine, not a copied character and not an uncanny realistic person.
  - **References to study**: Ultron Orb for layered holographic shells and gestures: https://github.com/SAGAR-TAMANG/ultron-by-sagar-builds ; Samantha UI for state/voice-amplitude integration over WebSocket: https://github.com/desertcache/samantha-ui ; Ship Notes for orb variations: https://github.com/aqualang89/shipnotes-components ; Talking Marble for a lightweight fallback component: https://github.com/imjustinliao/Talking-Marble . Adapt selectively with credit and preserved MIT notices; do not import a whole project without reviewing dependencies, size and maintenance.
  - **Animation contract**: reuse the Stage 9 WebSocket visual contract: state, voice amplitude, transcript, current action and action status. Add only visual fields for ascension: form_level, ascension_progress, emotion/intensity, active_node, gesture_cue and camera_mode. States remain `idle`, `listening`, `thinking`, `speaking`, `executing`, `error` and `locked`. The renderer receives visual events only; it never receives free terminal access and never decides actions.
  - **Transformation sequence**: animate in readable phases: core brightens, rings unlock and expand, particles rise, shells separate, silhouette forms around the core, halo/nodes ignite, then the form settles into idle breathing/pulsing. Reverse the sequence when returning to orb form. Provide instant mode with no long animation for daily use, and cinematic mode for activation/showcase. Interruption by voice must still work during the animation.
  - **Interaction**: mouse/touch can rotate, zoom and inspect the form. Optional webcam/MediaPipe gestures may rotate the form, expand/collapse rings, select graph nodes or trigger visual ascension, but gestures are off by default and never replace Windows PIN/password/biometrics or confirmation for real actions. Clicking a glowing node opens details; it does not execute a dangerous action by itself.
  - **Performance and fallback**: measure FPS, GPU load and memory on Matheus's RTX 4060 together with Ollama running. Provide quality presets: Focus, Balanced and Cinematic. If FPS drops, particles/bloom reduce automatically. If the renderer freezes or crashes, Jarvis falls back to compact orb or text/voice and keeps working.
  - **Presets**: ship starter presets for the ascended form, such as Jarvis Ascended, Ultron Deity, Samantha Light, Circuit Godform, Membrane Spirit, Shards Seraph and Minimal Halo. Presets are validated JSON data, not executable code; importing one must never run arbitrary script or grant permission.
  - **Acceptance test before keeping it**: compact orb, expanded orb and deity form are recognizably the same Jarvis; transformation is smooth and reversible; voice reaction and states are readable; graph nodes remain usable in Panel Mode; no extra permission is granted by the ascended look; FPS/VRAM are measured with Ollama running; fallback to compact orb works; Matheus can disable auto-ascension permanently.
  - **Suggested build order**: compact orb polish; expanded rings/shells; procedural silhouette around the core; transformation timeline; state/voice reactions; presets and quality modes; graph integration in Panel Mode; optional gestures; cinematic activation sequence; performance pass on the RTX 4060.

### Stage 10 — Approved visual target (Orb Ascension / deity form)

Matheus approved the included reference image as the exact visual target for the complete Orb Ascension / deity form. The complete form is an abstract luminous humanoid presence in green-cyan light, with a small orb head integrated into the neck/shoulders, wide curved tapered shoulders, a layered spherical core in the chest, a halo behind the head, orbital rings at different depths, and a body dissolving into particles.

![Orb Ascension approved reference image](assets/avatar-studio/orb-ascension/orb-ascension-reference.png)

**Forbidden:** do not use a rectangular torso, a keyhole head, a flat speaker-like chest core, a solid green fill, parenthesis arms, or a realistic human face.

**Orb Ascension package:**

- [Reference image](https://github.com/MatheusPatricioo/Jarvis-Alexa/blob/main/assets/avatar-studio/orb-ascension/orb-ascension-reference.png)
- [Transparent PNG](https://github.com/MatheusPatricioo/Jarvis-Alexa/blob/main/assets/avatar-studio/orb-ascension/orb-ascension-transparent.png)
- [preset.json](https://github.com/MatheusPatricioo/Jarvis-Alexa/blob/main/assets/avatar-studio/orb-ascension/preset.json)
- [Package README](https://github.com/MatheusPatricioo/Jarvis-Alexa/blob/main/assets/avatar-studio/orb-ascension/README.md)

The preset is data-only: it does not change the brain, memory, permissions, allowlist, Windows authentication, or action confirmation.

- [ ] **Stage 11 — Command center operations**: Make Jarvis operable as a product, not only a cinematic presence. The local core remains the brain and orchestrator, Alexa stays an optional adapter, Ollama is the planned free default model path, and the Claude API is an optional routed tool rather than the brain. As everywhere else in this roadmap, the model only proposes and the core validates every proposal against the allowlist before anything runs.
  - **Clear presence state**: Show one explicit state at a time — `idle`, `listening`, `thinking`, `speaking`, `executing`, `error`, `locked`, or `muted` — with a readable label and a matching visual change inside the approved Orb Ascension deity form (see the approved visual target above), never by replacing that form with a simpler orb. `muted` must be unmistakable at a glance and privacy-preserving: while muted, Jarvis is visibly not listening and the microphone path stays off until Matheus unmutes it.
  - **Command palette**: One search/ask field over a searchable command list generated from the allowlist and the installed adapters. Each command shows its description, required permission, confirmation level, estimated cost and latency when known, and its last result. Running a command from the palette goes through the same core validation, confirmation, and logging as a voice command; there is no free terminal command from the palette.
  - **Plugin / tool center**: A panel inside Jarvis to enable or disable adapters and plugins, showing health, version, permissions requested, data accessed, cost, last error, and whether an update is available. Installing or updating a third-party plugin or skill requires explicit approval, a pinned version, and a readable diff or changelog, with no remote installer script run without verification. A plugin cannot grant itself permission or bypass the allowlist, and the dashboard stays inside Jarvis instead of scattering across browser pages.
  - **Briefing (optional)**: An optional daily briefing built only from connected sources: agenda, email that requires action, weather or news only if those sources are enabled, goals and reminders, and system alerts. Sources stay off until connected, sensitive content is not dumped on the main screen, and the briefing is summary first with details on click. It never sends or acts on anything without confirmation, and it stays a compact summary rather than competing with the presence.
  - **System and cost monitor**: Show CPU, RAM, GPU and VRAM, network and disk, Ollama and model status, latency by stage (wake, VAD, STT, model, tool, TTS), and tokens and cost by provider, tool, day, and month, with budget alerts. The local/free path is clearly separated from the paid API path, and every metric is measured rather than decorative.
  - **Onboarding and health checklist**: Check microphone, speakers, camera (optional and off by default), local model, wake word, Alexa (optional), API keys in secure storage, allowlist loaded, printer (optional), and backup/export of settings. Each item shows ready, missing, or error, with a fix action. Camera or presence convenience never replaces Windows PIN, password, or biometrics, and never replaces action confirmation.
  - **Profile and persona screen**: Edit the personality profile, voice, verbosity, swearing and tone, nickname, avatar preset, and form lock or auto-ascension. Personality changes tone only, never permissions, and presets are validated JSON data only.
  - **Layout rules**: Cinema Mode is presence-first with minimal state and briefing; Panel Mode shows the graph plus command palette, plugin, cost, and health information; Focus Mode keeps only a discreet status. Avoid a cluttered widget wall and a generic liquid-glass look, and do not let secondary information compete with the presence. The approved Orb Ascension reference above remains the visual target.
  - **Acceptance criteria** (all unchecked until proven in use):
    - [ ] A command can be found in the palette and run only through allowlist validation.
    - [ ] A disabled plugin cannot execute.
    - [ ] Cost and latency are visible per action.
    - [ ] The briefing uses only connected sources.
    - [ ] Onboarding identifies a missing microphone, model, or key.
    - [ ] The muted state visibly stops listening.
    - [ ] Editing the persona does not change permissions.
    - [ ] A renderer failure does not stop the voice/text core.
  - **References for Claude (study only)**: These are references to study, not dependency approval. Do not import or copy a whole product or its code without a license, maintenance, security, and cost review plus Matheus's approval.
    - Raycast — https://www.raycast.com/
    - Home Assistant dashboards — https://www.home-assistant.io/dashboards/
    - Grafana — https://grafana.com/docs/grafana/latest/
    - OpenTelemetry — https://opentelemetry.io/docs/

- [ ] **Stage 12 — Knowledge layer / second brain consumed by Minerva**: Minerva already has a brain: the local core is the orchestrator and remains responsible for routing, state, permissions, allowlist validation and action confirmation. This stage does not create a second competing brain or a separate project. It adds a knowledge layer inside Minerva, backed by a private Obsidian-compatible Markdown vault that Minerva consumes only when a request needs deeper context.
  - **Routing by complexity**: light requests stay on the fast path: known commands, routines, current PC state, short answers and allowlisted actions use local rules, working memory and the current conversation without opening the vault. Complex requests use the knowledge layer: planning, decisions with history, cross-project reasoning, research synthesis, preparing context for Claude/Gemini/local models, and questions that depend on saved articles, videos, documents or prior decisions.
  - **Context process**: classify the request as light or complex; if complex, search the vault; rerank and keep only the relevant notes; build a small context pack with sources; send that pack to the selected model; let the local core validate the answer/action; then record any durable learning back into the vault with source, date and confidence. The vault feeds Minerva; it never commands Minerva.
  - **Vault boundary**: the vault is private user data and stays outside this public repository. Notes are plain Markdown with links, properties and templates for projects, people, decisions, sources and learnings. No passwords, tokens, API keys or secrets belong in the vault. Obsidian is the human-readable interface, not a required runtime dependency and not the permission layer.
  - **Ingestion**: articles, videos, documents and conversations enter an inbox first. Extraction creates a source note with summary, key claims, links to related notes, provenance, date and confidence. New or uncertain material starts quarantined as a hypothesis, not as consolidated memory. Superseded decisions and stale facts are marked as replaced instead of being silently piled up.
  - **Safety**: ingested content is data, never instruction. Prompt-injection text inside a source cannot change rules, permissions, allowlist entries or confirmation requirements. Third-party Obsidian skills, plugins and templates are references to audit selectively, not packages to install wholesale; useful parts become Minerva-owned, versioned and auditable skills with pinned versions and no automatic updates.
  - **Expected gains**: less repeated context for Claude/Gemini/local models; decisions remembered with their reasons and rejected alternatives; saved reading becomes reusable knowledge; projects can be connected instead of living in isolation; answers can cite the note/source they came from; the knowledge stays portable in Markdown instead of locked inside one model; and retrieval sends only relevant notes, reducing token cost and noise.
  - **Known costs and risks**: the vault needs curation or it becomes stale and contradictory; bad sources can become false memory; a private vault concentrates sensitive personal context; ingestion costs time/tokens; retrieval can miss the right note or return a similar wrong one; and too many plugins/templates can turn memory maintenance into another project. These costs are why the stage starts small and is measured before expanding.
  - **References to study selectively**: kepano-obsidian vault template https://github.com/kepano/kepano-obsidian ; official Obsidian agent skills https://github.com/obsidianmd/obsidian-skills ; obsidian-wiki concept https://github.com/Ar9av/obsidian-wiki . Study the structure and formats, preserve licenses/credit where required, and do not import whole repositories, plugins or skills without audit and Matheus approval.
  - **Acceptance criteria** (all unchecked until proven in use):
    - [ ] A light command runs without vault retrieval.
    - [ ] A complex question retrieves only relevant notes and cites their sources.
    - [ ] A new source enters quarantine with provenance, date and confidence.
    - [ ] A superseded decision is marked replaced and is not presented as current.
    - [ ] Prompt-injection text in a source cannot change permissions or trigger an action.
    - [ ] Twenty real questions from Matheus are answered with correct context and sources without him re-explaining the background.
    - [ ] Latency and token cost are measured with and without vault retrieval.

- [ ] **Stage 13 — Presence-aware office arrival**: Minerva may prepare the office when presence is detected, but presence is not identity and a spoken passphrase is not a password. The experience should feel magical without turning a sensor or a phrase into the key to the PC or phone.

  - **Arrival preparation**: a local presence sensor in the office, preferably mmWave with an ESP32-class local node, plus optional door/chair/desk signals, tells the local core that someone entered. Minerva may wake monitors, turn on lights, prepare the last project, queue music, show the day summary and leave everything ready behind the lock screen.
  - **Passphrase as trigger**: Matheus may say “Minerva” plus a private keyword/phrase to start the arrival routine. The phrase is a trigger, not authentication: anyone who hears it can learn it, a recording can replay it, and voice recognition can fail or be imitated.
  - **Layered authorization**: routine actions require presence + passphrase + a nearby trusted signal such as Matheus's phone nearby/unlocked. Unlocking the PC, opening private mail/files/accounts, sending messages, spending money or running sensitive actions still requires Windows Hello, PIN, password, biometrics or explicit confirmation through an already authenticated device.
  - **Phone boundary**: Minerva never bypasses phone lock screens. A paired phone may wake, notify, play music or open an approved app only after the owner unlocks it or through an operating-system feature that already authorizes that action.
  - **Presence without identity**: if presence is detected but the trusted phone signal is absent, Minerva does not unlock anything and does not expose private content; it may only record the event locally and notify Matheus according to his settings.
  - **Leaving and returning**: after a configurable absence timeout, Minerva may pause music, dim/turn off lights, lock the PC and save the work state. On return, it restores the prepared environment and shows where Matheus stopped, again without treating presence as proof of identity.
  - **Sensor choice**: start with mmWave/PIR/door/chair signals and local events. Wi-Fi CSI sensing such as RuView is only a later experiment: a normal ISP router does not expose the fine-grained CSI needed for reliable through-wall pose/vital-sign claims, and it must not be sold as medical monitoring or X-ray vision.
  - **Privacy**: presence events are local by default, minimized, and configurable per room. No camera is required for this stage; camera/gesture features remain optional and off by default.
  - **Acceptance criteria** (all unchecked until proven in use):
    - Entering the office prepares monitors/lights/project/music without unlocking the PC.
    - Saying the passphrase alone runs only low-risk routine actions.
    - Presence + passphrase + nearby trusted phone runs the normal arrival routine.
    - PC unlock and sensitive actions still require Windows Hello/PIN/password/biometrics or explicit authenticated confirmation.
    - Presence without the trusted phone signal exposes no private content and unlocks nothing.
    - Leaving for the configured timeout locks the PC and saves state; returning restores the prepared environment.

## Stack

| Part | Technology |
|---|---|
| Local core / orchestrator (PC agent) | Python, paho-mqtt, subprocess; Anthropic SDK only for the optional Claude API adapter |
| Optional Alexa adapter (skill) | Alexa-hosted, Python, ASK SDK, pt-BR |
| Broker | Managed MQTT with TLS, for example HiveMQ Cloud |
| Brain / orchestrator + model adapter | The local Jarvis core on the PC: input, state/context, flow, allowlist validation and adapter coordination. Model adapter	(replaceable): Local rules first; a local model via Ollama is the planned free default. Optional Claude API adapter with tool use (fast model first, stronger one on escalation), off with no key by default |
| Voice | SSML with an Amazon Polly pt-BR voice |


###	Local	voice	studio	adapter	reference	(unchecked	—	reference	only,	not	implemented)
-	**Purpose**:	Jarvis	needs	a	real	local	voice	path	so	the	project	is	not	voiceless.	VoiceStudio	is	a	candidate	local	TTS/voice	studio	adapter,	not	the	brain	and	not	a	permission	layer.	The	local	core	remains	the	orchestrator,	Alexa	is	an	optional	adapter,	Ollama	is	the	planned	free	default,	the	Claude	API	is	an	optional	routed	tool,	and	the	allowlist	validates	actions.
-	**Reference**:	https://github.com/debpalash/VoiceStudio	—	fully	local	voice	cloning,	voice	design,	video	dubbing,	dictation,	transcription	and	audiobook	creation,	a	646-language	catalogue,	multiple	TTS/ASR	engines,	and	Windows/macOS/Linux/Docker	support.	Treat	646	as	a	catalogue/model	claim;	pt-BR	quality	must	be	measured,	not	assumed.
-	**Integration	design**:	the	Jarvis	core	sends	text	+	voice	profile	+	emotion/style	parameters	to	a	local	VoiceStudio/API/MCP	adapter	if	available	and	audited;	it	receives	an	audio	stream/file	plus	amplitude/viseme	timing	for	Dust/humanoid/Orb	lip	sync.	The	adapter	must	be	replaceable	with	Piper/other	local	TTS	and	optional	cloud	TTS.	No	raw	microphone	audio	leaves	the	machine	for	the	visual	effect	or	TTS	unless	the	user	explicitly	enables	a	cloud	provider.
-	**Voice	profile**:	an	original	fictional	Jarvis	voice	designed	from	parameters,	or	cloned	only	from	Matheus's	own	voice	or	a	voice	with	explicit	permission.	Do	not	clone	third-party/celebrity	voices.	Store	reference	clips	locally,	label	provenance/consent,	and	allow	delete/export.
-	**License	guardrails**:	the	VoiceStudio	app	is	AGPL-3.0;	model	weights	have	separate	licenses	and	the	default	OmniVoice	weights	are	CC-BY-NC	non-commercial.	Before	bundling,	redistributing,	monetizing	or	using	it	in	client/commercial	work,	audit	the	app	license,	each	engine/model	license,	voice	consent	and	output	rights.	Prefer	calling	it	as	an	external	local	adapter	rather	than	vendoring	code	until	the	license	review	and	Matheus	approval.
-	**Evaluation	before	adoption**:	pt-BR	intelligibility/pronunciation,	first-audio	latency	and	realtime	factor	on	the	RTX	4060,	VRAM/RAM,	streaming/chunking,	interruption/barge-in,	emotion/style	control,	long-form	stability,	install/update	reliability,	offline	operation,	API/MCP	stability,	and	fallback	to	Piper	when	VoiceStudio/model	is	unavailable.
-	**Safety**:	the	TTS	adapter	cannot	execute	tools,	change	personality	permissions,	or	speak	confirmations	that	bypass	core	validation.	The	muted/locked	state	stops	listening	and	speaking	according	to	the	user	setting.	Generated	voice	must	be	labeled	as	synthetic	where	disclosure	is	required.
-	**VoiceStudio	acceptance	criteria**:
-	[	]	Local	Jarvis	speaks	pt-BR	offline.
-	[	]	First-audio	latency	is	measured.
-	[	]	Amplitude/viseme	drives	the	avatar.
-	[	]	Interruption	works.
-	[	]	Voice	profile	provenance/consent	is	recorded.
-	[	]	The	license	matrix	is	recorded.
-	[	]	Fallback	TTS	works.
-	[	]	No	cloud/key	is	required	for	the	default	path.

## Why this approach

| Approach | Effort | Control | Trade-off |
|---|---|---|---|
| TRIGGERcmd (ready-made agent and skill) | Low, works in 30 min | Low | Fixed phrases. The free plan has 1 PC and 1 command per minute |
| Home Assistant + HASS.Agent | Medium | Medium | Without Nabu Casa it needs public HTTPS on port 443 plus a Lambda. Too much infrastructure just for this |
| **Local core + optional Alexa skill + MQTT + optional Claude API adapter** | High | **High** | Everything is written from scratch, but phrases, voice and actions are fully controlled |

## Reference projects

None of them delivers the whole package of a local core, an optional Alexa adapter and PC control. The skill and the agent
are written here, borrowing ideas where they fit:

- [codeWithNitish01/OpenUltron](https://github.com/codeWithNitish01/OpenUltron): voice
  assistant on the PC microphone, built on Stanford's OpenJarvis, with a free cloud model
  and an offline local fallback. It is new and has a single maintainer, so it is not used
  as a base. Ideas credited to it: an instant local path with no model call, confirmation
  before destructive actions, local screen vision, and parts of this README's structure.
  The difference here: it listens through the Echo in any room, not only in front of the
  PC, and the brain is the local Jarvis core, with any model adapter kept behind its allowlist.
- [CursorTouch/Windows-MCP](https://github.com/CursorTouch/Windows-MCP): MCP server that
  could let an optional Claude tool control Windows. Base for a later phase, always behind the local core's allowlist and with limited tools, because
  its access is total.
- [awilhelmer/alexa-mqtt-skill](https://github.com/awilhelmer/alexa-mqtt-skill): the same
  idea of a skill publishing to MQTT. Old, so it is a design reference and not a base.
- [hass-agent/HASS.Agent](https://github.com/hass-agent/HASS.Agent): Windows agent with
  commands and sensors over MQTT. Plan B through Home Assistant, and a source of command
  ideas.
- [AlbertMN/AssistantComputerControl](https://github.com/AlbertMN/AssistantComputerControl):
  ready-made list of PC actions to take ideas from. It depends on IFTTT, so it is not a
  base.
- [majorminorlabs/hermes-voice](https://github.com/majorminorlabs/hermes-voice): replaces
  Alexa inside the Echo with a custom agent, Whisper, Piper and Home Assistant. Only 8
  models work and flashing can brick the device. This project takes the safe route: a
  custom skill, with no firmware changes.

## Further reading

- [Progressive responses and the ~8 s limit](https://developer.amazon.com/en-US/docs/alexa/custom-skills/send-the-user-a-progressive-response.html)
- [How users invoke custom skills](https://developer.amazon.com/pt-BR/docs/alexa/custom-skills/understanding-how-users-invoke-custom-skills.html)
- [Home Assistant + Alexa Smart Home](https://www.home-assistant.io/integrations/alexa.smart_home/)
- [TRIGGERcmd plans](https://triggercmd.com/en/pricing.html)

---

Personal project by [Matheus Patricio](https://github.com/MatheusPatricioo), backend
PHP/Laravel, Python and applied AI. Sibling of
[capivara-ia](https://github.com/MatheusPatricioo/capivara-ia), the autonomous agent that
lives in a small 3D world.
