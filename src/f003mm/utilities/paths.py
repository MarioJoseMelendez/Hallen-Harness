"""Operating-system-specific Hallen storage locations."""

from __future__ import annotations

from pathlib import Path

from platformdirs import user_config_dir, user_data_dir

APP_NAME = "Hallen"
APP_AUTHOR = "F003MM"

DATA_ROOT = Path(user_data_dir(APP_NAME, APP_AUTHOR))
CONFIG_ROOT = Path(user_config_dir(APP_NAME, APP_AUTHOR))


def setup_storage() -> tuple[Path, Path]:
    """Create the data and configuration roots and return both paths."""
    DATA_ROOT.mkdir(parents=True, exist_ok=True)
    CONFIG_ROOT.mkdir(parents=True, exist_ok=True)
    return DATA_ROOT, CONFIG_ROOT
