"""Starts the portable Ollama (the zip on drive D) when Minerva needs it and it is not up."""

import logging
import os
import subprocess
import urllib.request
from collections.abc import Callable, Mapping
from pathlib import Path

logger = logging.getLogger(__name__)

NO_WINDOW = getattr(subprocess, "CREATE_NO_WINDOW", 0)
DETACHED = getattr(subprocess, "DETACHED_PROCESS", 0)


def ollama_environment(data_directory: Path, base: Mapping[str, str]) -> dict[str, str]:
    """Models, keys and temp files all under data_directory, so nothing lands on drive C."""
    home = str(data_directory / "home")
    temp = str(data_directory / "tmp")
    return {
        **base,
        "OLLAMA_MODELS": str(data_directory / "models"),
        "USERPROFILE": home,
        "HOME": home,
        "TEMP": temp,
        "TMP": temp,
    }


def ollama_is_up(base_url: str) -> bool:
    try:
        with urllib.request.urlopen(f"{base_url.rstrip('/')}/api/version", timeout=2):  # noqa: S310
            return True
    except OSError:
        return False


class OllamaServer:
    def __init__(
        self,
        executable: Path,
        data_directory: Path,
        base_url: str,
        is_up: Callable[[str], bool] = ollama_is_up,
        launch: Callable[..., object] = subprocess.Popen,
    ) -> None:
        self._executable = executable
        self._data_directory = data_directory
        self._base_url = base_url
        self._is_up = is_up
        self._launch = launch

    def ensure_running(self) -> None:
        """Never raises: if Ollama cannot start, the router falls back to Claude Code."""
        if self._is_up(self._base_url):
            return
        host = self._base_url.split("://", 1)[1].rstrip("/")
        environment = {**ollama_environment(self._data_directory, os.environ), "OLLAMA_HOST": host}
        for folder in ("models", "home", "tmp"):
            (self._data_directory / folder).mkdir(parents=True, exist_ok=True)
        try:
            self._launch(
                [str(self._executable), "serve"],
                env=environment,
                stdout=subprocess.DEVNULL,
                stderr=subprocess.DEVNULL,
                creationflags=NO_WINDOW | DETACHED,
            )
        except OSError:
            logger.warning("could not start Ollama at %s", self._executable, exc_info=True)
            return
        logger.info("started Ollama from %s", self._executable)
