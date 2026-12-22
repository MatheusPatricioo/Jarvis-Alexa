"""System area: time and date, volume, lock variants, terminal, Windows settings, cleanup.

Risky steps (a spoken command, admin rights) go through the ConfirmationGate; its policies
come from CONFIRM_SENSITIVE / CONFIRM_DESTRUCTIVE / CONFIRM_ELEVATED.
"""

import re
from collections.abc import Callable, Mapping

from minerva_agent.application.actions.media_control import MediaControlAction
from minerva_agent.application.actions.open_settings import PAGES, OpenSettingsAction, find_page
from minerva_agent.application.actions.optimize_pc import OptimizePcAction, PcCleaner
from minerva_agent.application.actions.set_volume import SetVolumeAction, VolumeControl
from minerva_agent.application.actions.tell_time import Clock, TellTimeAction
from minerva_agent.application.actions.terminal import (
    OpenTerminalAction,
    RunInTerminalAction,
    Terminal,
)
from minerva_agent.application.confirmation_gate import ConfirmationGate, load_policies
from minerva_agent.application.ports import UrlOpener
from minerva_agent.areas import ActionArea
from minerva_agent.domain.command import Command
from minerva_agent.infrastructure.message_box_confirmer import MessageBoxConfirmer
from minerva_agent.infrastructure.model_action_planner import PlannerAction
from minerva_agent.infrastructure.portuguese_command_matcher import PhraseRule
from minerva_agent.infrastructure.webbrowser_url_opener import WebbrowserUrlOpener
from minerva_agent.infrastructure.windows_pc_cleaner import WindowsPcCleaner
from minerva_agent.infrastructure.windows_terminal import WindowsTerminal
from minerva_agent.infrastructure.windows_volume import WindowsMediaKeyVolume, press_media_key

OPEN = r"(?:abre|abra|abrir|abri|inicia|iniciar|mostra)"
ADMIN = r"(?P<admin> como (?:administrador|admin)| elevado)?"
TERMINAL_WORDS = r"(?:terminal|prompt(?: de comando)?|powershell|power shell|cmd|console)"

# Phrases come in normalized: lower case, no accents, no punctuation.
TIME = re.compile(r"^(?:que|quais sao as|me (?:diz|fala) (?:as|a)) horas?(?: sao| e)?(?: agora)?$")
DATE = re.compile(
    r"^(?:que dia e hoje|hoje e que dia|que dia e|qual (?:e )?a data(?: de hoje)?|"
    r"que data e hoje|me (?:diz|fala) a data(?: de hoje)?)$"
)
# Whisper hears "bloqueio o computador" for "bloqueia"; the built-in lock phrase misses it.
LOCK = re.compile(
    r"^(?:bloqueia|bloqueio|bloquear|bloqueie|trava|travo|travar|trave) "
    r"(?:o |a )?(?:pc|computador|tela|maquina)$"
)
VOLUME_UP = re.compile(r"^(?:aumenta|aumentar|aumente|sobe|subir|suba) (?:o )?(?:volume|som)$")
VOLUME_DOWN = re.compile(
    r"^(?:abaixa|abaixar|abaixe|baixa|baixar|diminui|diminuir|diminua) (?:o )?(?:volume|som)$"
)
MUTE = re.compile(r"^(?:muta|mutar|mute|silencia|silenciar|tira o som|corta o som)(?: o som)?$")
UNMUTE = re.compile(r"^(?:desmuta|desmutar|desmute|volta o som|liga o som|tira do mudo)$")
VOLUME_LEVEL = re.compile(
    r"^(?:(?:coloca|poe|bota|deixa|muda) )?(?:o )?volume (?:em|para|pra|no|a) "
    r"(?P<level>\d{1,3})(?: ?%| por cento)?$"
)
OPEN_TERMINAL = re.compile(rf"^{OPEN} (?:o |a |um |uma )?{TERMINAL_WORDS}{ADMIN}$")
RUN_IN_TERMINAL = re.compile(
    r"^(?:roda|rode|rodar|executa|execute|executar) (?:o comando |comando )?(?P<command>.+?)"
    rf" no {TERMINAL_WORDS}{ADMIN}$"
)
SETTINGS = re.compile(
    rf"^{OPEN} (?:as |a )?(?:configuracoes|configuracao|config|ajustes)"
    r"(?: (?:de|do|da|dos|das) (?P<topic>.+))?$"
)
PERMISSION = re.compile(
    r"^(?:da|de|dar|libera|liberar|libere|permite|permitir|ativa|ativar) "
    r"(?:(?:a )?(?:permissao|acesso) (?:de |do |da |ao |a )?|o |a )?"
    r"(?P<topic>microfone|camera|webcam|localizacao|notificacoes)"
    r"(?: (?:para|pra|pro|ao|no|na) (?:o |a )?(?P<app>.+))?$"
)


def _time(phrase: str) -> Command | None:
    if TIME.match(phrase):
        return Command("tell_time", target="time")
    return Command("tell_time", target="date") if DATE.match(phrase) else None


def _lock(phrase: str) -> Command | None:
    return Command("lock_computer") if LOCK.match(phrase) else None


def _volume(phrase: str) -> Command | None:
    for pattern, target in ((VOLUME_UP, "up"), (VOLUME_DOWN, "down"), (MUTE, "mute"),
                            (UNMUTE, "unmute")):  # fmt: skip
        if pattern.match(phrase):
            return Command("set_volume", target=target)
    level = VOLUME_LEVEL.match(phrase)
    return Command("set_volume", target=level["level"]) if level else None


def _terminal(phrase: str) -> Command | None:
    if opened := OPEN_TERMINAL.match(phrase):
        return Command("open_admin_terminal" if opened["admin"] else "open_terminal")
    if run := RUN_IN_TERMINAL.match(phrase):
        action = "run_in_admin_terminal" if run["admin"] else "run_in_terminal"
        return Command(action, target=run["command"])
    return None


def _settings(phrase: str) -> Command | None:
    if settings := SETTINGS.match(phrase):
        return Command("open_settings", target=settings["topic"])
    if permission := PERMISSION.match(phrase):
        return Command("open_settings", target=permission["topic"], text=permission["app"])
    return None


OPTIMIZE = re.compile(
    r"^(?:otimiza|otimizar|otimize|limpa|limpar|limpe|faz uma limpeza n)(?:o|a)? "
    r"(?:(?:o |a )?(?:pc|computador|maquina)|(?:os )?arquivos temporarios|(?:o )?cache)$"
    r"|^(?:esvazia|esvaziar|esvazie|limpa|limpar) a lixeira$"
)


def _optimize(phrase: str) -> Command | None:
    return Command("optimize_pc") if OPTIMIZE.match(phrase) else None


MEDIA_WORD = r" (?:a |o |essa |esse )?(?:musica|video|faixa|som|spotify)"
MEDIA_WHAT = rf"(?:{MEDIA_WORD})?"
# A bare "continua" in a conversation means "keep talking", so it needs the media word.
PLAY_PAUSE = re.compile(
    rf"^(?:(?:pausa|pause|pausar|despausa|despausar|da play|da pause|play){MEDIA_WHAT}"
    rf"|(?:continua|continuar|retoma|retomar){MEDIA_WORD})$"
)
NEXT = re.compile(rf"^(?:proxima|proximo|pula|pular|passa|avanca){MEDIA_WHAT}$")
PREVIOUS = re.compile(
    r"^(?:(?:volta|voltar)(?: a| pra| para a)? )?(?:musica|faixa|video) anterior$"
    r"|^volta (?:a musica|o video)$"
)


def _media(phrase: str) -> Command | None:
    for pattern, target in ((PLAY_PAUSE, "play_pause"), (NEXT, "next"), (PREVIOUS, "previous")):
        if pattern.match(phrase):
            return Command("media_control", target=target)
    return None


RULES: tuple[PhraseRule, ...] = (
    _time, _lock, _volume, _terminal, _settings, _optimize, _media,
)  # fmt: skip


def _volume_target(target: str) -> bool:
    return target in ("up", "down", "mute", "unmute") or (target.isdigit() and int(target) <= 100)


PLANNER_ACTIONS = (
    PlannerAction("tell_time", "say the current time or today's date. target is time or date",
                  lambda target: target in ("time", "date")),
    PlannerAction("set_volume", "change the speaker volume. target is up, down, mute, unmute "
                  "or a level from 0 to 100", _volume_target),
    PlannerAction("lock_computer", "lock the computer screen. target is \"\"",
                  needs_target=False),
    PlannerAction("optimize_pc", "delete temporary files and caches and empty the recycle "
                  "bin; the owner is asked first. target is \"\"", needs_target=False),
    PlannerAction("open_terminal", "open a terminal window. target is \"\"", needs_target=False),
    PlannerAction("media_control", "pause or resume, skip to the next or back to the previous "
                  "song or video playing. target is play_pause, next or previous",
                  lambda target: target in ("play_pause", "next", "previous")),
    # No run_in_terminal here: a command the model invents must never run; only the
    # owner's exact words ("roda o comando ... no terminal") do.
    PlannerAction("open_settings", "open a Windows settings page. target is one of: "
                  + ", ".join(page.words[0] for page in PAGES),
                  lambda target: find_page(target) is not None),
)  # fmt: skip


def build_system_area(
    environment: Mapping[str, str],
    gate: ConfirmationGate | None = None,
    *,
    clock: Clock | None = None,
    volume: VolumeControl | None = None,
    terminal: Terminal | None = None,
    settings_opener: UrlOpener | None = None,
    cleaner: PcCleaner | None = None,
    media_key: Callable[[str], None] | None = None,
) -> ActionArea:
    """`gate` defaults to a Yes/No box until the voice confirmer replaces it."""
    gate = gate or ConfirmationGate(MessageBoxConfirmer("Minerva"), load_policies(environment))
    terminal = terminal or WindowsTerminal()
    return ActionArea(
        actions=(
            TellTimeAction(clock) if clock else TellTimeAction(),
            SetVolumeAction(volume or WindowsMediaKeyVolume()),
            MediaControlAction(media_key or press_media_key),
            OpenTerminalAction(terminal, gate, elevated=False),
            OpenTerminalAction(terminal, gate, elevated=True),
            RunInTerminalAction(terminal, gate, elevated=False),
            RunInTerminalAction(terminal, gate, elevated=True),
            OpenSettingsAction(settings_opener or WebbrowserUrlOpener()),
            OptimizePcAction(cleaner or WindowsPcCleaner(), gate),
        ),
        phrase_rules=RULES,
        planner_actions=PLANNER_ACTIONS,
    )
