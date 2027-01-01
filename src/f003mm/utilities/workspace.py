"""Resolve paths inside Hallen's selected working workspace."""

from __future__ import annotations

import os
from pathlib import Path


def workspace_root(value: str | Path | None = None) -> Path:
    """Return the canonical root used by tools for the active session."""
    raw = value if value is not None else os.environ.get("HALLEN_WORKSPACE")
    return Path(raw or Path.cwd()).expanduser().resolve()


def attached_root() -> Path | None:
    """Return the session-owned attached directory exposed through a workspace alias."""
    raw = os.environ.get("HALLEN_ATTACHED")
    return Path(raw).expanduser().resolve() if raw else None


def _relative_parts(path: Path, root: Path) -> tuple[str, ...] | None:
    try:
        return path.relative_to(root).parts
    except ValueError:
        return None


def is_inside(root: str | Path, value: str | Path) -> bool:
    """Whether a resolved path is inside the workspace or its attached alias."""
    root_path = workspace_root(root)
    path = Path(value).expanduser().resolve()
    if path.is_relative_to(root_path):
        return True
    attached = attached_root()
    return attached is not None and path.is_relative_to(attached)


def resolve_inside(root: str | Path, value: str | Path) -> Path:
    """Resolve *value* inside the workspace, allowing only its attached alias."""
    root_path = workspace_root(root)
    candidate = Path(value).expanduser()
    if not candidate.is_absolute():
        candidate = root_path / candidate
    resolved = candidate.resolve()
    attached = attached_root()
    if resolved.is_relative_to(root_path):
        parts = _relative_parts(resolved, root_path) or ()
        if parts and parts[0] == "attached" and attached is not None:
            mapped = (attached.joinpath(*parts[1:])).resolve()
            if mapped.is_relative_to(attached):
                return mapped
        return resolved
    if attached is not None and resolved.is_relative_to(attached):
        return resolved
    if candidate.is_relative_to(root_path / "attached") and attached is not None:
        mapped = (attached / candidate.relative_to(root_path / "attached")).resolve()
        if mapped.is_relative_to(attached):
            return mapped
    if not resolved.is_relative_to(root_path):
        raise ValueError(f"outside the workspace: {value}")
    return resolved


def display_relative(root: str | Path, value: str | Path) -> str:
    """Return a stable workspace-relative path, including the attached alias."""
    root_path = workspace_root(root)
    path = Path(value).expanduser().resolve()
    attached = attached_root()
    if attached is not None and path.is_relative_to(attached):
        relative = path.relative_to(attached).as_posix()
        return f"attached/{relative}" if relative not in {"", "."} else "attached"
    if path.is_relative_to(root_path):
        relative = path.relative_to(root_path).as_posix()
        return relative if relative not in {"", "."} else "."
    raise ValueError(f"outside the workspace: {value}")
