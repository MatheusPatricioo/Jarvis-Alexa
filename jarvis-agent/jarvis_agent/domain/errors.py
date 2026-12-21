class InvalidCommandError(ValueError):
    """The incoming payload cannot become a Command."""


class AppLaunchError(RuntimeError):
    """The operating system could not start the app."""


class UrlOpenError(RuntimeError):
    """The operating system could not open the URL."""


class ScreenLockError(RuntimeError):
    """The operating system could not lock the screen."""


class ProjectAlreadyExistsError(RuntimeError):
    """A project folder with this name already exists."""


class TranscriptionError(RuntimeError):
    """The speech-to-text model could not transcribe a clip."""


class PlannerUnavailableError(RuntimeError):
    """The model that plans free-text phrases could not answer (outage, network, quota)."""
