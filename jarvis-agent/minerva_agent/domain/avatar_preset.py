"""How the avatar looks: a preset is plain data (numbers, colors, choices), never code.

Every preset that comes from outside (the Studio, an imported file) goes through
`validate_preset`, so importing one can neither run anything nor grant anything: it only
changes how the orb is drawn. Numbers out of range are clamped, unknown keys dropped,
wrong types refused.
"""

import re
from collections.abc import Mapping
from dataclasses import dataclass
from typing import Any

from minerva_agent.domain.avatar_state import AvatarState

FAMILIES = (
    "holographic",
    "dust",
    "sphere",
    "liquid_glass",
    "particles",
    "circuit",
    "membrane",
    "shards",
    "iris",
    "cat_iris",
    "marble",
    "custom",
)
"""custom: the owner's own drawings, one file per state in the avatar folder."""
BACKGROUNDS = ("solid", "gradient", "grid")
SCREEN_MODES = ("cinema", "focus")
CORNERS = ("bottom-right", "bottom-left", "top-right", "top-left")
"""Where the focus card sits on its monitor."""
FORM_LEVELS = (1, 4)
"""1 compact orb, 2 expanded orb (shells, orbiting nodes), 3 ascended (a body of strands of
light around the core), 4 full presence (halo of strands, open arms, waist orbit, floor
glow). Presentation only."""
TRANSITIONS = ("instant", "cinematic")
QUALITIES = ("low", "medium", "high")
FPS_CAPS = (30, 60, 0)
"""0: as fast as the monitor refreshes."""
BODY_LIMITS: Mapping[str, tuple[float, float]] = {
    "height": (0.8, 1.2),
    "width": (0.8, 1.35),
    "shoulders": (0.75, 1.4),
    "neck": (0.3, 2.5),
    "head": (0.5, 2.0),
    "waist": (0.4, 2.5),
    "armLength": (0.4, 1.5),
    "armSpread": (0.0, 2.0),
    "armCurve": (0.0, 2.0),
    "trailLength": (0.5, 1.2),
    "trailTwist": (0.0, 3.0),
    "halo": (0.0, 2.0),
    "density": (0.3, 1.5),
    "thickness": (0.4, 2.5),
}
"""The ascended body's shape (forms 3 and 4), as multipliers of the default figure (1.0).
Same limits as BODY_GROUPS in avatar_web/renderer.js; they keep extremes organic."""
BODY_REGIONS = ("head", "shoulders", "chest", "waist", "trail")
REGION_LIMITS: Mapping[str, tuple[float, float]] = {
    "stretch": (-0.6, 0.6),
    "squeeze": (-0.6, 0.6),
    "twist": (-1.0, 1.0),
    "inflate": (-0.6, 0.6),
}
"""Per-region deformations of the body, 0 = none."""
MAX_NAME = 40
PRESET_VERSION = 1

_COLOR = re.compile(r"^#[0-9a-fA-F]{6}$")


class PresetError(ValueError):
    """A preset that cannot be used; the message is in Portuguese, for the Studio."""


@dataclass(frozen=True)
class Number:
    low: float
    high: float
    default: float
    whole: bool = False


@dataclass(frozen=True)
class Choice:
    options: tuple[object, ...]
    default: object


@dataclass(frozen=True)
class Color:
    default: str


@dataclass(frozen=True)
class Flag:
    default: bool


Field = Number | Choice | Color | Flag

STATE_DEFAULTS: Mapping[AvatarState, tuple[float, float, float]] = {
    # speed, glow, scale
    AvatarState.IDLE: (0.6, 0.8, 1.0),
    AvatarState.LISTENING: (1.0, 1.3, 1.05),
    AvatarState.THINKING: (1.8, 1.1, 0.97),
    AvatarState.SPEAKING: (1.2, 1.5, 1.03),
    AvatarState.EXECUTING: (2.2, 1.2, 1.0),
    AvatarState.ERROR: (1.5, 1.4, 1.0),
    AvatarState.LOCKED: (0.3, 0.4, 0.85),
}

SCHEMA: Mapping[str, Field | Mapping[str, Any]] = {
    "family": Choice(FAMILIES, "holographic"),
    "colors": {
        "primary": Color("#5cc8ff"),
        "secondary": Color("#2d5bff"),
        "accent": Color("#b8f4ff"),
        "background": Color("#04070d"),
    },
    "look": {
        "brightness": Number(0.2, 2.0, 1.0),
        "bloom": Number(0.0, 2.0, 1.0),
        "transparency": Number(0.0, 0.9, 0.2),
        "size": Number(0.4, 1.6, 1.0),
        "particles": Number(0, 6000, 800, whole=True),
        "wireframe": Number(0.0, 1.0, 0.0),
        "rings": Number(0, 4, 2, whole=True),
        "shells": Number(0, 3, 0, whole=True),
        "background": Choice(BACKGROUNDS, "gradient"),
    },
    "motion": {
        "rotation": Number(0.0, 3.0, 1.0),
        "deformation": Number(0.0, 2.0, 0.4),
        "voiceReaction": Number(0.0, 2.0, 1.0),
    },
    "form": {
        "level": Number(*FORM_LEVELS, FORM_LEVELS[0], whole=True),
        "autoAscend": Flag(False),
        "transition": Choice(TRANSITIONS, "instant"),
    },
    "body": {
        **{key: Number(low, high, 1.0) for key, (low, high) in BODY_LIMITS.items()},
        "regions": {
            region: {key: Number(low, high, 0.0) for key, (low, high) in REGION_LIMITS.items()}
            for region in BODY_REGIONS
        },
    },
    "states": {
        state.value: {
            "speed": Number(0.0, 3.0, speed),
            "glow": Number(0.0, 3.0, glow),
            "scale": Number(0.5, 1.5, scale),
        }
        for state, (speed, glow, scale) in STATE_DEFAULTS.items()
    },
    "screen": {
        "mode": Choice(SCREEN_MODES, "cinema"),
        "monitor": Number(0, 9, 0, whole=True),
        "corner": Choice(CORNERS, "bottom-right"),
        "alwaysOnTop": Flag(True),
        "showTranscript": Flag(True),
        "showAction": Flag(True),
    },
    "performance": {
        "quality": Choice(QUALITIES, "high"),
        "fps": Choice(FPS_CAPS, 60),
        "autoReduce": Flag(True),
    },
}
"""screen.monitor 0 means the AVATAR_MONITOR of the .env (2 by default).
form.autoAscend: one level up while thinking, executing or showing an error, never while
locked (locked always shrinks back to the compact orb).
performance.autoReduce: the page halves particles and bloom when the frame rate drops."""


def _clean(field: Field, value: object, where: str) -> object:
    if isinstance(field, Number):
        if isinstance(value, bool) or not isinstance(value, int | float):
            raise PresetError(f"{where} precisa ser um número")
        number = min(max(float(value), field.low), field.high)
        return round(number) if field.whole else round(number, 4)
    if isinstance(field, Choice):
        if value not in field.options:
            options = ", ".join(str(option) for option in field.options)
            raise PresetError(f"{where} precisa ser uma destas opções: {options}")
        return value
    if isinstance(field, Color):
        if not isinstance(value, str) or not _COLOR.match(value):
            raise PresetError(f"{where} precisa ser uma cor como #5cc8ff")
        return value.lower()
    if not isinstance(value, bool):
        raise PresetError(f"{where} precisa ser sim ou não (true/false)")
    return value


def _apply(schema: Mapping[str, Any], data: object, where: str) -> dict[str, object]:
    if data is None:
        data = {}
    if not isinstance(data, Mapping):
        raise PresetError(f"{where or 'o preset'} precisa ser um objeto JSON")
    clean: dict[str, object] = {}
    for key, field in schema.items():
        path = f"{where}.{key}" if where else key
        value = data.get(key)
        if isinstance(field, Mapping):
            clean[key] = _apply(field, value, path)
        else:
            clean[key] = field.default if value is None else _clean(field, value, path)
    return clean


def clean_name(name: object) -> str:
    if not isinstance(name, str):
        raise PresetError("o nome precisa ser um texto")
    printable = "".join(char for char in name if char.isprintable()).strip()
    if not printable:
        raise PresetError("dê um nome ao preset")
    return printable[:MAX_NAME]


def validate_preset(data: object) -> dict[str, object]:
    """A complete, safe preset: name, version and every field of SCHEMA.

    Missing fields take their defaults; ids are assigned by the store, never trusted.
    """
    if not isinstance(data, Mapping):
        raise PresetError("o preset precisa ser um objeto JSON")
    preset = _apply(SCHEMA, data, "")
    return {"name": clean_name(data.get("name")), "version": PRESET_VERSION, **preset}


def _builtin(preset_id: str, name: str, **groups: Mapping[str, object] | str) -> dict[str, object]:
    data: dict[str, object] = {"name": name, **groups}
    return {"id": f"builtin:{preset_id}", "builtin": True, **validate_preset(data)}


ASCENSION_COLORS = {
    "primary": "#1fe69a",
    "secondary": "#0e4f63",
    "accent": "#8ff3ff",
    "background": "#02060c",
}
BUILTIN_PRESETS: tuple[dict[str, object], ...] = (
    _builtin("jarvis-classic", "Minerva Classic"),
    # From Open Ultron (Apache-2.0, third_party/open-ultron), in Minerva's colours; not the default.
    _builtin("dust-orb", "Orbe de poeira", family="dust"),
    _builtin("neural-sphere", "Esfera neural", family="sphere"),
    _builtin(
        "ultron",
        "Ultron",
        family="holographic",
        colors={
            "primary": "#ff3b30",
            "secondary": "#7a0010",
            "accent": "#ffb199",
            "background": "#080203",
        },
        look={"rings": 3, "particles": 1600, "bloom": 1.4, "wireframe": 0.35},
        motion={"rotation": 1.4, "deformation": 0.7, "voiceReaction": 1.4},
    ),
    _builtin(
        "samantha",
        "Samantha",
        family="liquid_glass",
        colors={
            "primary": "#ff9f6b",
            "secondary": "#ff5e7e",
            "accent": "#fff1e0",
            "background": "#140a0a",
        },
        look={"rings": 0, "particles": 300, "transparency": 0.35, "bloom": 0.8},
        motion={"rotation": 0.5, "deformation": 0.6, "voiceReaction": 1.3},
    ),
    _builtin(
        "circuit",
        "Circuit",
        family="circuit",
        colors={
            "primary": "#39ff88",
            "secondary": "#0b6b3a",
            "accent": "#d7ffe9",
            "background": "#020805",
        },
        look={"rings": 1, "particles": 400, "background": "grid"},
        motion={"rotation": 0.7, "deformation": 0.1},
    ),
    _builtin(
        "membrane",
        "Membrane",
        family="membrane",
        colors={
            "primary": "#c86bff",
            "secondary": "#3a0d63",
            "accent": "#ffd0ff",
            "background": "#07030c",
        },
        look={"rings": 0, "particles": 200},
        motion={"rotation": 0.4, "deformation": 1.2, "voiceReaction": 1.6},
    ),
    _builtin(
        "shards",
        "Shards",
        family="shards",
        colors={
            "primary": "#7fe7ff",
            "secondary": "#1a2a6c",
            "accent": "#ffffff",
            "background": "#03050a",
        },
        look={"rings": 2, "particles": 900, "bloom": 1.2},
        motion={"rotation": 0.9, "deformation": 0.3, "voiceReaction": 1.2},
    ),
    _builtin(
        "focus",
        "Focus Mode",
        family="marble",
        colors={
            "primary": "#9fb4c8",
            "secondary": "#e8edf2",
            "accent": "#5cc8ff",
            "background": "#0b0d10",
        },
        look={"rings": 0, "particles": 0, "bloom": 0.4, "size": 0.8, "background": "solid"},
        motion={"rotation": 0.3, "deformation": 0.1, "voiceReaction": 0.6},
        screen={"mode": "focus", "showTranscript": False},
        performance={"quality": "medium", "fps": 30},
    ),
    _builtin(
        "cinema",
        "Cinema Mode",
        family="particles",
        colors={
            "primary": "#5cc8ff",
            "secondary": "#7b5cff",
            "accent": "#e6f7ff",
            "background": "#010205",
        },
        look={"rings": 3, "particles": 5000, "bloom": 1.6, "size": 1.15},
        motion={"rotation": 0.8, "deformation": 0.8, "voiceReaction": 1.5},
    ),
    # Stage 10, the ascended forms: the same Minerva, only drawn bigger.
    _builtin(
        "jarvis-ascended",
        "Minerva Ascended",
        look={"rings": 3, "shells": 2, "particles": 1800, "bloom": 1.3},
        form={"level": 3, "autoAscend": True, "transition": "cinematic"},
    ),
    # The full form (level 4) in emerald and cyan on dark navy, one per performance tier:
    # Focus/Balanced/Cinematic map to the low/medium/high qualities, all with auto-reduce.
    *(
        _builtin(
            f"ascension-{tier}",
            f"Ascension {name}",
            colors=ASCENSION_COLORS,
            look={"rings": rings, "shells": 1, "particles": particles, "bloom": bloom},
            motion={"rotation": 0.6, "deformation": 0.3},
            form={"level": 4, "transition": "cinematic"},
            body={"density": density},
            performance={"quality": quality, "fps": fps, "autoReduce": True},
        )
        for tier, name, quality, fps, particles, bloom, rings, density in (
            ("focus", "Focus", "low", 30, 900, 0.8, 2, 0.8),
            ("balanced", "Balanced", "medium", 60, 1800, 1.0, 2, 1.0),
            ("cinematic", "Cinematic", "high", 60, 3000, 1.2, 3, 1.2),
        )
    ),
    _builtin(
        "ultron-deity",
        "Ultron Deity",
        colors={
            "primary": "#ff3b30",
            "secondary": "#7a0010",
            "accent": "#ffb199",
            "background": "#080203",
        },
        look={"rings": 4, "shells": 2, "particles": 2400, "bloom": 1.5, "wireframe": 0.3},
        motion={"rotation": 1.3, "deformation": 0.6, "voiceReaction": 1.4},
        form={"level": 4, "transition": "cinematic"},
    ),
    _builtin(
        "samantha-light",
        "Samantha Light",
        family="liquid_glass",
        colors={
            "primary": "#ff9f6b",
            "secondary": "#ff5e7e",
            "accent": "#fff1e0",
            "background": "#140a0a",
        },
        look={"rings": 1, "shells": 1, "particles": 900, "transparency": 0.35},
        motion={"rotation": 0.5, "deformation": 0.6, "voiceReaction": 1.3},
        form={"level": 3, "autoAscend": True, "transition": "cinematic"},
    ),
    _builtin(
        "circuit-godform",
        "Circuit Godform",
        family="circuit",
        colors={
            "primary": "#39ff88",
            "secondary": "#0b6b3a",
            "accent": "#d7ffe9",
            "background": "#020805",
        },
        look={"rings": 2, "shells": 1, "particles": 1200, "background": "grid"},
        motion={"rotation": 0.7, "deformation": 0.1},
        form={"level": 3, "transition": "cinematic"},
    ),
    _builtin(
        "membrane-spirit",
        "Membrane Spirit",
        family="membrane",
        colors={
            "primary": "#c86bff",
            "secondary": "#3a0d63",
            "accent": "#ffd0ff",
            "background": "#07030c",
        },
        look={"rings": 1, "shells": 2, "particles": 1500},
        motion={"rotation": 0.4, "deformation": 1.2, "voiceReaction": 1.6},
        form={"level": 3, "autoAscend": True, "transition": "cinematic"},
    ),
    _builtin(
        "shards-seraph",
        "Shards Seraph",
        family="shards",
        colors={
            "primary": "#7fe7ff",
            "secondary": "#1a2a6c",
            "accent": "#ffffff",
            "background": "#03050a",
        },
        look={"rings": 3, "shells": 1, "particles": 2000, "bloom": 1.3},
        motion={"rotation": 0.9, "deformation": 0.3, "voiceReaction": 1.2},
        form={"level": 4, "transition": "cinematic"},
    ),
    _builtin(
        "minimal-halo",
        "Minimal Halo",
        family="marble",
        colors={
            "primary": "#9fb4c8",
            "secondary": "#e8edf2",
            "accent": "#5cc8ff",
            "background": "#0b0d10",
        },
        look={"rings": 1, "particles": 0, "bloom": 0.6, "background": "solid"},
        motion={"rotation": 0.3, "deformation": 0.1, "voiceReaction": 0.7},
        form={"level": 2},
        performance={"quality": "medium"},
    ),
    _builtin(
        "cat-iris",
        "Íris de gato",
        family="cat_iris",
        colors={
            "primary": "#ff7a1a",
            "secondary": "#b3140c",
            "accent": "#ffd23f",
            "background": "#0a0302",
        },
        look={"rings": 1, "particles": 300, "bloom": 1.1},
        motion={"rotation": 0.4, "deformation": 0.05, "voiceReaction": 0.7},
    ),
    _builtin(
        "my-art",
        "Minha arte",
        family="custom",
        look={"rings": 0, "particles": 0, "background": "solid"},
    ),
)

DEFAULT_PRESET_ID = "builtin:jarvis-classic"
