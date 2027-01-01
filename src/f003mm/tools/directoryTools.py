"""Directory tools for the principal agent, bounded to the selected workspace."""

from __future__ import annotations

import os
from pathlib import Path
from typing import Any

from f003mm.utilities.workspace import attached_root, display_relative, is_inside, resolve_inside, workspace_root

_currentDir: Path | None = None


def _workspace() -> Path:
    """The selected workspace every directory tool is confined to."""
    return workspace_root()


def _current() -> Path:
    global _currentDir
    workspace = _workspace()
    if _currentDir is None or not is_inside(workspace, _currentDir):
        cwd = Path.cwd().resolve()
        _currentDir = cwd if is_inside(workspace, cwd) else workspace
    return _currentDir


def _relative(path: Path) -> str:
    return display_relative(_workspace(), path)


def _resolve(raw: str) -> Path:
    path = Path(raw).expanduser()
    if not path.is_absolute():
        path = _current() / path
    return resolve_inside(_workspace(), path)


def _entries(directory: Path) -> list[dict[str, Any]]:
    children = sorted(directory.iterdir(), key=lambda p: (not p.is_dir(), p.name.lower()))
    entries = [
        {
            "name": child.name,
            "type": "dir" if child.is_dir() else "file",
            "size": child.stat().st_size if child.is_file() else None,
        }
        for child in children
    ]
    attached = attached_root()
    if directory == _workspace() and attached is not None and attached.is_dir() and not any(
        item["name"] == "attached" for item in entries
    ):
        entries.insert(0, {"name": "attached", "type": "dir", "size": None})
    return entries


def _result(path: Path, entries: list[dict[str, Any]]) -> dict[str, Any]:
    return {"status": "success", "source": "directory", "path": _relative(path), "results": entries, "error": None}


def _error(raw: str, error: str) -> dict[str, Any]:
    return {"status": "error", "source": "directory", "path": raw, "results": [], "error": error}


def listDirectory(path: str = ".") -> dict[str, Any]:
    """List the entries of a directory inside the selected workspace.

    Args:
        path: Directory path relative to the current directory (default ".").

    Returns:
        Dict with status, source, path (relative to the selected workspace), results (entries) and error.
    """
    try:
        target = _resolve(path)
        if not target.is_dir():
            raise ValueError(f"not a directory: {path}")
        return _result(target, _entries(target))
    except (OSError, ValueError) as e:
        return _error(path, str(e))


def enterDirectory(path: str) -> dict[str, Any]:
    """Enter a directory inside the selected workspace and list it.

    Args:
        path: Directory path relative to the current directory.

    Returns:
        Dict with status, source, path (relative to the selected workspace), results (entries of the new current directory) and error.
    """
    global _currentDir
    try:
        target = _resolve(path)
        if not target.is_dir():
            raise ValueError(f"not a directory: {path}")
        _currentDir = target
        return _result(target, _entries(target))
    except (OSError, ValueError) as e:
        return _error(path, str(e))


def parentDirectory() -> dict[str, Any]:
    """Move to the parent directory and list it; never above the selected workspace root."""
    global _currentDir
    current = _current()
    attached = attached_root()
    if current == _workspace() or (attached is not None and current == attached):
        return _error(".", "already at the current workspace root")
    _currentDir = current.parent
    return _result(_currentDir, _entries(_currentDir))


def currentDirectory() -> dict[str, Any]:
    """Report the current directory (relative to the selected workspace) and list it."""
    current = _current()
    return _result(current, _entries(current))
