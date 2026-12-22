"""The command-line arguments that make a program open a folder."""

from pathlib import Path, PureWindowsPath

GODOT_PROJECT = "project.godot"
# The Godot project may sit a level or two below the repository root.
_GODOT_LOOKUPS = (GODOT_PROJECT, f"*/{GODOT_PROJECT}", f"*/*/{GODOT_PROJECT}")


def folder_arguments(program: str, folder: Path) -> list[str]:
    """VS Code, PhpStorm and most editors take the folder itself; Godot takes the folder
    that holds project.godot (without one it shows its project list)."""
    if "godot" not in PureWindowsPath(program).name.lower():
        return [str(folder)]
    for pattern in _GODOT_LOOKUPS:
        if found := next(folder.glob(pattern), None):
            return ["--editor", "--path", str(found.parent)]
    return []
