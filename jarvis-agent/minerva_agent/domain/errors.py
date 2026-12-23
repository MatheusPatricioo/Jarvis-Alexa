class InvalidCommandError(ValueError):
    """The incoming payload cannot become a Command."""


class AppLaunchError(RuntimeError):
    """The operating system could not start the app."""


class AppCloseError(RuntimeError):
    """The app is not running, or it did not close."""


class UrlOpenError(RuntimeError):
    """The operating system could not open the URL."""


class ScreenLockError(RuntimeError):
    """The operating system could not lock the screen."""


class ProjectAlreadyExistsError(RuntimeError):
    """A project folder with this name already exists."""


class TranscriptionError(RuntimeError):
    """The speech-to-text model could not transcribe a clip."""


class SpeakerCheckError(RuntimeError):
    """The voice in a clip could not be checked (too short, silent, model error)."""


class PlannerUnavailableError(RuntimeError):
    """No AI model could answer (not running, timeout, network, quota)."""


class GuardrailBlockedError(RuntimeError):
    """A guardrail stopped a request or a reply; `reply` is what Minerva says instead.

    Not a PlannerUnavailableError on purpose: a blocked request must not move on to the
    next model."""

    def __init__(self, reply: str) -> None:
        super().__init__(reply)
        self.reply = reply


class WeatherUnavailableError(RuntimeError):
    """The forecast could not be fetched (city not found, network down)."""


class GitHubUnavailableError(RuntimeError):
    """GitHub could not be searched, or a repository could not be cloned."""


class SpeechError(RuntimeError):
    """Minerva could not say something out loud (no voice model, no audio device)."""
