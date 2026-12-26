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


class WeatherUnavailableError(RuntimeError):
    """The forecast could not be fetched (city not found, network down)."""


class UpdateError(RuntimeError):
    """A new version could not be fetched, checked or unpacked; the current one keeps running."""


class SpeechError(RuntimeError):
    """Jarvis could not say something out loud (no voice model, no audio device)."""
