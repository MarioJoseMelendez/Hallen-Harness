"""Small user-level settings store for the TUI onboarding and preferences."""

from __future__ import annotations

import json

from f003mm.utilities.paths import CONFIG_ROOT

SETTINGS_FILE = CONFIG_ROOT / "settings.json"


def load_settings() -> dict:
    try:
        value = json.loads(SETTINGS_FILE.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}
    return value if isinstance(value, dict) else {}


def save_settings(settings: dict) -> None:
    CONFIG_ROOT.mkdir(parents=True, exist_ok=True)
    SETTINGS_FILE.write_text(json.dumps(settings, indent=2, ensure_ascii=False), encoding="utf-8")


def onboarding_complete() -> bool:
    return bool(load_settings().get("onboarding_completed"))
