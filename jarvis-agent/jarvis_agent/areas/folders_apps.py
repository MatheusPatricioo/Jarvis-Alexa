"""Folders and apps: "abre a pasta downloads", "fecha o spotify", "mata o chrome".

Closes the same apps open_app opens: apps.json plus the Start menu.
"""

import re
from collections.abc import Callable, Mapping, Sequence
from pathlib import Path

from jarvis_agent.application.actions.close_app import CloseAppAction
from jarvis_agent.application.actions.open_folder import OpenFolderAction
from jarvis_agent.application.confirmation_gate import ConfirmationGate
from jarvis_agent.application.ports import AppCatalog, AppCloser, FolderOpener
from jarvis_agent.areas import ActionArea
from jarvis_agent.domain.app_names import LiveSpokenIndex, spoken_key
from jarvis_agent.domain.command import Command
from jarvis_agent.domain.known_folders import KNOWN_FOLDERS, known_folder
from jarvis_agent.infrastructure.installed_apps import build_app_catalog
from jarvis_agent.infrastructure.model_action_planner import PlannerAction
from jarvis_agent.infrastructure.portuguese_command_matcher import (
    ARTICLE,
    PhraseRule,
    app_key,
)
from jarvis_agent.infrastructure.taskkill_app_closer import TaskkillAppCloser
from jarvis_agent.infrastructure.windows_known_folders import WindowsFolderOpener

FOLDER_PATTERN = re.compile(
    # Not "liga/executa": "liga a música" means play music, not open the Music folder.
    r"^(?:abre|abra|abrir|abri|mostra|mostre|mostrar) "
    r"(?:(?:a|as|os|minha|minhas|meus) )*(?P<word>pastas? )?(?P<name>.+)$"
)
CLOSE_PATTERN = re.compile(
    r"^(?P<verb>fecha|feche|fechar|encerra|encerre|encerrar|finaliza|finalize|finalizar|"
    r"sai do|sai da|sair do|sair da|mata|mate|matar|forca o fechamento d[oa]|forca fechar) "
    rf"{ARTICLE}(?P<name>.+?)(?P<force> (?:a|na) forca)?$"
)


def folder_rule(app_names: Sequence[str]) -> PhraseRule:
    apps = {app_key(name) for name in app_names}

    def match(phrase: str) -> Command | None:
        found = FOLDER_PATTERN.match(phrase)
        if not found or not (folder := known_folder(found["name"])):
            return None
        # Without the word "pasta", an app with the same name ("fotos") wins.
        if not found["word"] and app_key(found["name"]) in apps:
            return None
        return Command("open_folder", target=folder)

    return match


def close_rule(app_names: Sequence[str] | Callable[[], Sequence[str]]) -> PhraseRule:
    apps = LiveSpokenIndex(app_names)

    def match(phrase: str) -> Command | None:
        found = CLOSE_PATTERN.match(phrase)
        if not found or not (app := apps.get().get(spoken_key(found["name"]))):
            return None
        force = bool(found["force"]) or found["verb"].startswith(("mat", "forca"))
        return Command("force_close_app" if force else "close_app", target=app)

    return match


def folders_apps_area(
    app_catalog: AppCatalog,
    app_names: Sequence[str] | Callable[[], Sequence[str]],
    gate: ConfirmationGate,
    folder_opener: FolderOpener,
    app_closer: AppCloser,
) -> ActionArea:
    apps = list(app_names() if callable(app_names) else app_names)
    return ActionArea(
        actions=(
            OpenFolderAction(folder_opener),
            CloseAppAction(app_catalog, app_closer, gate),
            CloseAppAction(app_catalog, app_closer, gate, force=True),
        ),
        phrase_rules=(folder_rule(apps), close_rule(app_names)),
        # The AI never gets force_close_app: killing an app is only by an explicit phrase.
        planner_actions=(
            PlannerAction(
                "open_folder",
                "open one of the user's folders in the file explorer. "
                f"target is exactly one of: {', '.join(KNOWN_FOLDERS)}",
                lambda target: target in KNOWN_FOLDERS,
            ),
            PlannerAction(
                "close_app",
                f"close a running program. target is exactly one of: {', '.join(apps)}",
                lambda target: target in apps,
            ),
        ),
    )


def build_folders_apps_area(environment: Mapping[str, str], gate: ConfirmationGate) -> ActionArea:
    catalog = build_app_catalog(Path(environment["APPS_FILE"]))
    return folders_apps_area(
        catalog, catalog.app_names, gate, WindowsFolderOpener(), TaskkillAppCloser()
    )
