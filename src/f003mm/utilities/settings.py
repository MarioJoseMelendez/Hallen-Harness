"""Small user-level settings store for the TUI onboarding and preferences."""

from __future__ import annotations

import json
import os
from pathlib import Path

from f003mm.utilities.paths import CONFIG_ROOT
from f003mm.utilities.providers import read_secure_value, save_secure_value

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


def _dotenv_file_value(name: str) -> str:
    """Read a value from a local .env file, if one exists."""
    candidates = [Path.cwd() / ".env"]
    candidates.extend(parent / ".env" for parent in Path(__file__).resolve().parents)
    for path in candidates:
        try:
            for raw in path.read_text(encoding="utf-8").splitlines():
                line = raw.strip()
                if not line or line.startswith("#") or "=" not in line:
                    continue
                key, value = line.split("=", 1)
                if key.strip() == name:
                    return value.strip().strip('"').strip("'")
        except OSError:
            continue
    return ""


def environment_value(name: str) -> str:
    """Read an environment value, retaining .env compatibility."""
    if not environment_enabled():
        return ""
    return os.environ.get(name, "").strip() or _dotenv_file_value(name)


def environment_enabled() -> bool:
    """Whether legacy environment/.env configuration was explicitly enabled."""
    return os.environ.get("HALLEN_USE_ENV", "false").strip().lower() in {"1", "true", "yes", "on"}


def configured_value(
    setting_key: str,
    *environment_names: str,
    secret: bool = False,
    default: str = "",
) -> str:
    """Resolve a TUI setting with process env and .env compatibility.

    Explicit process environment wins, followed by the saved TUI value, then
    the legacy .env file. This lets existing installations keep working while
    new installations are configured entirely from Settings.
    """
    if environment_enabled():
        for name in environment_names:
            direct = os.environ.get(name, "").strip()
            if direct:
                return direct
    if secret:
        value = read_secure_value(setting_key)
    else:
        value = str(load_settings().get(setting_key, "") or "").strip()
    if value:
        return value
    if environment_enabled():
        for name in environment_names:
            value = _dotenv_file_value(name)
            if value:
                return value
    return default


def save_secure_setting(setting_key: str, value: str) -> None:
    """Persist a Settings secret in the OS credential store."""
    save_secure_value(setting_key, value)
