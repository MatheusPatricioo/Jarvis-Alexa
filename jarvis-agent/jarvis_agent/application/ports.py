from collections.abc import Callable, Sequence
from contextlib import AbstractContextManager
from datetime import datetime
from pathlib import Path
from typing import Protocol

from jarvis_agent.domain.action_plan import ActionPlan
from jarvis_agent.domain.audio_clip import AudioClip
from jarvis_agent.domain.avatar_state import AvatarState
from jarvis_agent.domain.command import Command
from jarvis_agent.domain.command_outcome import CommandOutcome
from jarvis_agent.domain.pilot import PilotStep, Screen, ScreenControl
from jarvis_agent.domain.reminder import Reminder
from jarvis_agent.domain.speech import SpokenAudio
from jarvis_agent.domain.update import Release, Version
from jarvis_agent.domain.weather import Forecast


class CommandParser(Protocol):
    def parse(self, payload: bytes) -> Command:
        """Raises InvalidCommandError when the payload is not a valid command."""


class AppCatalog(Protocol):
    def find_executable(self, app_name: str) -> str | None: ...


class ProgramCatalog(AppCatalog, Protocol):
    def find_program(self, app_name: str) -> str | None:
        """The app's .exe, to open it on a folder; None when it has none (Store apps)."""


class AppLauncher(Protocol):
    def launch(self, executable_path: str, arguments: Sequence[str] = ()) -> None:
        """Raises AppLaunchError when the app cannot be started."""


class AppCloser(Protocol):
    def close(self, executable_path: str, force: bool) -> None:
        """Closes every window of that program (`force`: kills it, unsaved work is lost).

        Raises AppCloseError when it is not running or does not close.
        """


class CommandOutcomeListener(Protocol):
    """Observer: told about every outcome, whatever it was."""

    def on_outcome(self, outcome: CommandOutcome) -> None: ...


class UrlOpener(Protocol):
    def open(self, url: str) -> None:
        """Raises UrlOpenError when the URL cannot be opened."""


class BrowserTab(Protocol):
    def navigate(self, page_title: str, url: str) -> bool:
        """Sends the browser tab now showing `page_title` to `url`; False if no browser
        window shows it in front (closed, or another tab was picked since)."""
        ...


class ProjectWorkspace(Protocol):
    def create(self, project_name: str) -> str:
        """Creates the project folder and returns its path.

        Raises ProjectAlreadyExistsError when the folder already exists.
        """


class FolderOpener(Protocol):
    def open(self, folder: str) -> str:
        """Opens one of KNOWN_FOLDERS in the file manager and returns its path.

        Raises UrlOpenError when it cannot be opened.
        """


class WeatherSource(Protocol):
    def forecast(self, city: str) -> Forecast:
        """Raises WeatherUnavailableError (city not found, network down)."""


class ScreenLocker(Protocol):
    def lock(self) -> None:
        """Raises ScreenLockError when the screen cannot be locked."""


class SpeechToText(Protocol):
    def transcribe(self, clip: AudioClip) -> str:
        """Returns the spoken text ("" for none). Raises TranscriptionError on failure."""


class VoiceEmbedder(Protocol):
    """Turns speech into a speaker embedding: a "fingerprint" of who is talking."""

    @property
    def model(self) -> str: ...

    def embed(self, clip: AudioClip) -> list[float]:
        """Raises SpeakerCheckError when the clip cannot be embedded (e.g. too short)."""


class KnownCommandMatcher(Protocol):
    def match(self, phrase: str) -> Command | None:
        """Returns the command for a simple, known phrase, or None to ask the model."""


class TextModel(Protocol):
    """One AI model that answers a prompt with text (local GPU or Claude Code)."""

    @property
    def name(self) -> str: ...

    def complete(self, system: str, prompt: str) -> str:
        """Raises PlannerUnavailableError when the model cannot answer."""


class ProjectAgent(Protocol):
    """Works on one project folder (Claude Code with its tools) and says what it did."""

    def run(self, project_directory: Path, task: str) -> str:
        """Raises PlannerUnavailableError when the agent cannot run or fails."""


class ProjectStatus(Protocol):
    """The short local file "where it stopped and what is next", one per project."""

    def keep_out_of_git(self, project_directory: Path) -> None: ...

    def read(self, project_directory: Path) -> str:
        """ "" when there is none."""

    def is_finished(self, project_directory: Path) -> bool: ...

    def delete(self, project_directory: Path) -> None: ...


class ProjectKnowledge(Protocol):
    def search(self, question: str, project: str | None) -> list[str]:
        """Text passages about the project (or every project) that may answer the question."""


class Notifier(Protocol):
    """Tells the owner something that finished later, outside the voice turn."""

    def notify(self, message: str) -> None: ...


class ActionPlanner(Protocol):
    def plan(self, text: str) -> ActionPlan:
        """Raises PlannerUnavailableError when the model cannot be reached."""


class AvatarDisplay(Protocol):
    """Shows Jarvis's state on screen; the look itself lives behind the adapter."""

    def show(self, state: AvatarState) -> None: ...

    def heard(self, text: str) -> None:
        """A phrase addressed to Jarvis, shown as the live transcript."""
        ...

    def doing(self, action: str) -> None:
        """An action started running (state EXECUTING)."""
        ...


class VoiceAvatar(Protocol):
    """What speaking needs from the avatar: the speaking state and the voice level."""

    def show(self, state: AvatarState) -> None: ...

    def level(self, amplitude: float) -> None:
        """0..1, many times a second while the voice plays: the orb pulses with it."""
        ...


class TextToSpeech(Protocol):
    def synthesize(self, text: str) -> SpokenAudio:
        """Raises SpeechError when the voice cannot be made."""
        ...


class AudioPlayer(Protocol):
    def play(self, audio: SpokenAudio, on_level: Callable[[float], None]) -> None:
        """Blocks until the audio ends, calling `on_level` (0..1) as it plays. Raises
        SpeechError when there is no output device."""
        ...

    def stop(self) -> None:
        """Ends the audio playing now (play returns at once); nothing when none plays."""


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


class ClipChannel(Protocol):
    """The microphones' clips, for a reader on the voice loop's own thread that needs the
    next clip right now (a spoken "sim"), while the loop itself is busy with an action."""

    def drop_pending(self) -> int:
        """Throws away clips heard before now; returns how many."""

    def next_clip(self, timeout_s: float) -> AudioClip | None:
        """The next clip, or None when none came in time."""


class Confirmer(Protocol):
    def confirm(self, question: str) -> bool:
        """Asks the user; anything but a clear yes is no."""


class ReminderStore(Protocol):
    def add(self, due: float, what: str, message: str) -> None: ...
    def take_due(self, now: float) -> list[str]:
        """The messages due by `now`; each is returned once."""

    def pending(self) -> list[Reminder]: ...
    def cancel(self, ids: list[int]) -> None: ...


class MemoryStore(Protocol):
    """What the owner asked Jarvis to remember. Stays on this PC."""

    def add(self, fact: str) -> None: ...
    def facts(self) -> list[str]: ...
    def replace(self, facts: list[str]) -> None: ...


class ReleaseSource(Protocol):
    def latest(self) -> Release:
        """The newest published release; raises UpdateError when it cannot be read."""


class Downloader(Protocol):
    def fetch(self, url: str) -> bytes:
        """The file at an allowed https URL; raises UpdateError on any failure."""


class Installer(Protocol):
    """The install folder, as the in-app updater sees it."""

    def install(self, version: Version, package: bytes) -> None:
        """Unpacks a checked package as the version to try on the next start.
        Raises UpdateError and leaves the current version as it was."""

    def rejected(self) -> frozenset[Version]:
        """Versions that failed to start here: never installed again."""

    def last_check(self) -> datetime | None: ...
    def record_check(self, when: datetime) -> None: ...


class VersionPointer(Protocol):
    """The install folder, as the launcher sees it."""

    def current(self) -> Version:
        """The version that last started fine."""

    def pending(self) -> Version | None:
        """A version installed but not started yet."""

    def confirm(self, version: Version) -> None:
        """Makes `version` the current one, keeping the previous one on disk."""

    def reject(self, version: Version) -> None:
        """Drops a version that did not start; the current one stays."""


class VersionStarter(Protocol):
    def start(self, version: Version, trial: bool) -> bool:
        """Starts that version. On a trial, waits until it reports it started: False when it
        crashed or did not report in time."""
