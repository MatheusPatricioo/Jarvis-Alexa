import re
from dataclasses import dataclass


@dataclass(frozen=True)
class Repo:
    """A GitHub repository as the search API describes it."""

    full_name: str
    stars: int
    license: str
    """The SPDX id ("MIT"), or "" when the repository declares none."""
    description: str
    clone_url: str
    html_url: str

    def folder_name(self) -> str:
        """The repository's name, with only letters, digits, dot, dash and underscore."""
        name = re.sub(r"[^A-Za-z0-9._-]", "-", self.full_name.rsplit("/", 1)[-1]).strip(".-")
        return name or "repositorio"
