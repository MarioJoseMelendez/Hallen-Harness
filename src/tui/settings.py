"""Persistent Hallen TUI settings."""

from __future__ import annotations

import json

from f003mm.utilities.paths import CONFIG_ROOT

SETTINGS_FILE = CONFIG_ROOT / "settings.json"
DEFAULT_MODE = "default"
TASKS_MODE = "tasks"


def load_mode() -> str:
    try:
        value = json.loads(SETTINGS_FILE.read_text(encoding="utf-8")).get("mode", DEFAULT_MODE)
    except (OSError, ValueError, AttributeError):
        return DEFAULT_MODE
    return value if value in {DEFAULT_MODE, TASKS_MODE} else DEFAULT_MODE


def save_mode(mode: str) -> str:
    if mode not in {DEFAULT_MODE, TASKS_MODE}:
        raise ValueError("unknown execution mode")
    CONFIG_ROOT.mkdir(parents=True, exist_ok=True)
    SETTINGS_FILE.write_text(json.dumps({"mode": mode}, indent=2), encoding="utf-8")
    return mode
