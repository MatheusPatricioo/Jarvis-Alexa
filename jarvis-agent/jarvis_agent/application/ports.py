from collections.abc import Sequence
from contextlib import AbstractContextManager
from typing import Protocol

from jarvis_agent.domain.action_plan import ActionPlan
from jarvis_agent.domain.audio_clip import AudioClip
from jarvis_agent.domain.avatar_state import AvatarState
from jarvis_agent.domain.command import Command
from jarvis_agent.domain.command_outcome import CommandOutcome
from jarvis_agent.domain.pilot import PilotStep, Screen, ScreenControl


class CommandParser(Protocol):
    def parse(self, payload: bytes) -> Command:
        """Raises InvalidCommandError when the payload is not a valid command."""


class AppCatalog(Protocol):
    def find_executable(self, app_name: str) -> str | None: ...


class AppLauncher(Protocol):
    def launch(self, executable_path: str) -> None:
        """Raises AppLaunchError when the app cannot be started."""


class CommandOutcomeListener(Protocol):
    """Observer: told about every outcome, whatever it was."""

    def on_outcome(self, outcome: CommandOutcome) -> None: ...


class UrlOpener(Protocol):
    def open(self, url: str) -> None:
        """Raises UrlOpenError when the URL cannot be opened."""


class ProjectWorkspace(Protocol):
    def create(self, project_name: str) -> str:
        """Creates the project folder and returns its path.

        Raises ProjectAlreadyExistsError when the folder already exists.
        """


class ScreenLocker(Protocol):
    def lock(self) -> None:
        """Raises ScreenLockError when the screen cannot be locked."""


class SpeechToText(Protocol):
    def transcribe(self, clip: AudioClip) -> str:
        """Returns the spoken text ("" for none). Raises TranscriptionError on failure."""


class KnownCommandMatcher(Protocol):
    def match(self, phrase: str) -> Command | None:
        """Returns the command for a simple, known phrase, or None to ask the model."""


class TextModel(Protocol):
    """One AI model that answers a prompt with text (local GPU or Claude Code)."""

    @property
    def name(self) -> str: ...

    def complete(self, system: str, prompt: str) -> str:
        """Raises PlannerUnavailableError when the model cannot answer."""


class ActionPlanner(Protocol):
    def plan(self, text: str) -> ActionPlan:
        """Raises PlannerUnavailableError when the model cannot be reached."""


class AvatarDisplay(Protocol):
    """Shows Jarvis's state on screen; the look itself lives behind the adapter."""

    def show(self, state: AvatarState) -> None: ...


class ScreenReader(Protocol):
    def read(self) -> Screen:
        """The active window and the controls on it, numbered."""


class DesktopController(Protocol):
    """The real mouse and keyboard. Controls come from the latest ScreenReader.read()."""

    def click(self, control: ScreenControl) -> None: ...

    def type_text(self, control: ScreenControl, text: str) -> None: ...

    def press(self, keys: str) -> None:
        """Raises ValueError for a key it does not know, e.g. "ctrl+t"."""

    def scroll(self, down: bool) -> None: ...


class PilotPlanner(Protocol):
    def next_steps(self, request: str, screen: Screen, done: Sequence[str]) -> list[PilotStep]:
        """Raises PlannerUnavailableError when the model cannot be reached."""


class StopSwitch(Protocol):
    """Lets the user stop Pilot at once (a key, or taking the mouse back)."""

    def start(self) -> None: ...

    def stop_requested(self) -> bool: ...

    def paused(self) -> AbstractContextManager[None]:
        """While inside, the mouse and keys are Pilot's own (or a dialog's), not a stop."""

    def end(self) -> None: ...


class Confirmer(Protocol):
    def confirm(self, question: str) -> bool:
        """Asks the user; anything but a clear yes is no."""
