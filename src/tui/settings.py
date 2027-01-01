"""Persistent Hallen TUI settings."""

from __future__ import annotations

import json

from f003mm.utilities.paths import CONFIG_ROOT

SETTINGS_FILE = CONFIG_ROOT / "settings.json"
DEFAULT_MODE = "default"
TASKS_MODE = "tasks"


def runner_for_mode(mode: str, default_runner, tasks_runner):
    """Return exactly one execution loop for the persisted mode."""
    return tasks_runner if mode == TASKS_MODE else default_runner


def load_mode() -> str:
    try:
        value = json.loads(SETTINGS_FILE.read_text(encoding="utf-8")).get("mode", DEFAULT_MODE)
    except (OSError, ValueError, AttributeError):
        return DEFAULT_MODE
    return value if value in {DEFAULT_MODE, TASKS_MODE} else DEFAULT_MODE


def save_mode(mode: str) -> str:
    if mode not in {DEFAULT_MODE, TASKS_MODE}:
        raise ValueError("unknown execution mode")
    try:
        settings = json.loads(SETTINGS_FILE.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        settings = {}
    if not isinstance(settings, dict):
        settings = {}
    settings["mode"] = mode
    CONFIG_ROOT.mkdir(parents=True, exist_ok=True)
    SETTINGS_FILE.write_text(json.dumps(settings, indent=2, ensure_ascii=False), encoding="utf-8")
    return mode
