"""GitHub: the public repository search (read only, no token) and `git clone`.

The search sends only the words searched, with a generic User-Agent. The clone downloads the
code and nothing else: no install script, build or hook of the repository runs.
"""

import http.client
import json
import shutil
import subprocess
import urllib.request
from pathlib import Path
from typing import Any
from urllib.parse import urlencode

from minerva_agent.domain.errors import GitHubUnavailableError
from minerva_agent.domain.github_repo import Repo

SEARCH_URL = "https://api.github.com/search/repositories"
CLONE_PREFIX = "https://github.com/"
NO_WINDOW = getattr(subprocess, "CREATE_NO_WINDOW", 0)
CLONE_TIMEOUT_S = 300


def parse_repos(data: dict[str, Any]) -> list[Repo]:
    return [
        Repo(
            full_name=item["full_name"],
            stars=int(item["stargazers_count"]),
            # NOASSERTION: a license file GitHub could not identify.
            license=((item.get("license") or {}).get("spdx_id") or "").replace("NOASSERTION", "não identificada"),
            description=(item.get("description") or "").strip(),
            clone_url=item["clone_url"],
            html_url=item["html_url"],
        )
        for item in data["items"]
    ]


def get_json(url: str, timeout_s: float) -> dict[str, Any]:
    request = urllib.request.Request(  # noqa: S310 - the URL is the fixed https SEARCH_URL
        url, headers={"Accept": "application/vnd.github+json", "User-Agent": "minerva-agent"}
    )
    with urllib.request.urlopen(request, timeout=timeout_s) as response:  # noqa: S310
        data: dict[str, Any] = json.loads(response.read())
        return data


class GitHubSearch:
    def __init__(self, timeout_s: float = 10.0) -> None:
        self._timeout_s = timeout_s

    def search(self, query: str, limit: int) -> list[Repo]:
        url = f"{SEARCH_URL}?{urlencode({'q': query, 'sort': 'stars', 'order': 'desc', 'per_page': limit})}"
        try:
            return parse_repos(get_json(url, self._timeout_s))[:limit]
        except (OSError, http.client.HTTPException) as error:
            raise GitHubUnavailableError("sem conexão com o GitHub") from error
        except (ValueError, KeyError, TypeError) as error:
            raise GitHubUnavailableError("resposta inesperada do GitHub") from error


class GitCloner:
    def clone(self, repo: Repo, folder: Path) -> list[str]:
        """A shallow clone into `folder` (which must not exist); returns the names of the
        files at the top of the repository."""
        git = shutil.which("git")
        if git is None:
            raise GitHubUnavailableError("o git não está instalado")
        if not repo.clone_url.startswith(CLONE_PREFIX):
            raise GitHubUnavailableError(f"endereço que não é do GitHub: {repo.clone_url}")
        try:
            subprocess.run(  # noqa: S603 - fixed git arguments, the URL checked above, no shell
                [git, "clone", "--depth", "1", "--no-recurse-submodules", "--", repo.clone_url, str(folder)],
                check=True,
                capture_output=True,
                timeout=CLONE_TIMEOUT_S,
                creationflags=NO_WINDOW,
            )
        except (OSError, subprocess.SubprocessError) as error:
            raise GitHubUnavailableError(f"o git clone falhou: {error}") from error
        return sorted(path.name for path in folder.iterdir() if path.name != ".git")
