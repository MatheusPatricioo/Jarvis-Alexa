class InvalidCommandError(ValueError):
    """The incoming payload cannot become a Command."""


class AppLaunchError(RuntimeError):
    """The operating system could not start the app."""
