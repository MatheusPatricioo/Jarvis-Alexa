from dataclasses import dataclass
from pathlib import Path


@dataclass(frozen=True)
class RegisteredProject:
    """One entry of projects.json: a project node of the graph and the only folder and apps
    it may be opened with. Data only: nothing here runs."""

    id: str
    name: str
    path: Path
    open_with: tuple[str, ...]
    aliases: tuple[str, ...] = ()
    repository: str | None = None
    cluster: str | None = None
    agents: tuple[str, ...] = ()
    tools: tuple[str, ...] = ()
