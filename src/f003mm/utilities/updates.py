"""Opt-in GitHub release checks and the explicit update command."""

from __future__ import annotations

import json
import re
import subprocess
import sys
import time
import tomllib
from dataclasses import dataclass
from importlib.metadata import PackageNotFoundError, version
from pathlib import Path
from urllib.error import HTTPError, URLError
from urllib.parse import urlparse
from urllib.request import Request, urlopen

from f003mm.utilities.paths import DATA_ROOT

# Set this to the public repository URL. It can also be supplied at runtime
# with HALLEN_GITHUB_REPO without changing the source.
GITHUB_REPOSITORY_URL = "https://github.com/MarioJoseMelendez/Hallen-Harness"
PACKAGE_NAME = "f003mm"
CACHE_FILE = DATA_ROOT / "update-check.json"
CHECK_INTERVAL_SECONDS = 24 * 60 * 60
LAST_UPDATE_ERROR = ""


@dataclass(frozen=True)
class UpdateInfo:
    current: str
    latest: str
    url: str


def _local_project_version() -> str:
    for parent in Path(__file__).resolve().parents:
        project_file = parent / "pyproject.toml"
        try:
            with project_file.open("rb") as file:
                value = tomllib.load(file).get("project", {}).get("version")
            if value:
                return str(value)
        except (FileNotFoundError, OSError, tomllib.TOMLDecodeError, AttributeError):
            continue
    return ""


def installed_version() -> str:
    local_version = _local_project_version()
    if local_version:
        return local_version
    try:
        return version(PACKAGE_NAME)
    except PackageNotFoundError:
        return "0.0.0"


def _version_tuple(value: str) -> tuple[int, ...]:
    numbers = re.findall(r"\d+", value)
    return tuple(int(number) for number in numbers) or (0,)


def _dotenv_value(name: str) -> str:
    import os

    direct = os.environ.get(name, "").strip()
    if direct:
        return direct
    candidates = [Path.cwd() / ".env"]
    candidates.extend(parent / ".env" for parent in Path(__file__).resolve().parents)
    for path in candidates:
        try:
            for raw in path.read_text(encoding="utf-8").splitlines():
                line = raw.strip()
                if not line or line.startswith("#") or "=" not in line:
                    continue
                key, value = line.split("=", 1)
                if key.strip() != name:
                    continue
                return value.strip().strip('"').strip("'")
        except OSError:
            continue
    return ""


def _repo_url() -> str:
    return (_dotenv_value("HALLEN_GITHUB_REPO") or GITHUB_REPOSITORY_URL).strip()


def _api_url(repository_url: str) -> str:
    parsed = urlparse(repository_url)
    if parsed.netloc != "github.com":
        raise ValueError("HALLEN_GITHUB_REPO must be a github.com repository URL")
    parts = [part for part in parsed.path.split("/") if part]
    if len(parts) < 2:
        raise ValueError("HALLEN_GITHUB_REPO must include owner and repository")
    return f"https://api.github.com/repos/{parts[0]}/{parts[1].removesuffix('.git')}/releases/latest"


def _read_cache() -> dict:
    try:
        return json.loads(CACHE_FILE.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}


def check_for_update(*, force: bool = False) -> UpdateInfo | None:
    global LAST_UPDATE_ERROR
    LAST_UPDATE_ERROR = ""
    repository_url = _repo_url()
    if not repository_url:
        LAST_UPDATE_ERROR = "GitHub repository is not configured."
        return None
    cache = _read_cache()
    if not force and time.time() - float(cache.get("checked_at", 0)) < CHECK_INTERVAL_SECONDS:
        latest = str(cache.get("latest", ""))
        if latest and _version_tuple(latest) > _version_tuple(installed_version()):
            return UpdateInfo(installed_version(), latest, str(cache.get("url", repository_url)))
        return None

    try:
        api_url = _api_url(repository_url)
    except ValueError as error:
        LAST_UPDATE_ERROR = str(error)
        return None
    headers = {"Accept": "application/vnd.github+json", "User-Agent": "Hallen"}
    token = _dotenv_value("HALLEN_GITHUB_TOKEN") or _dotenv_value("GITHUB_TOKEN") or _dotenv_value("GH_TOKEN")
    if token:
        headers["Authorization"] = f"Bearer {token}"
    request = Request(api_url, headers=headers)
    try:
        with urlopen(request, timeout=4) as response:
            payload = json.loads(response.read().decode("utf-8"))
    except HTTPError as error:
        if error.code in (401, 403, 404):
            LAST_UPDATE_ERROR = "GitHub repository is inaccessible; configure HALLEN_GITHUB_TOKEN for a private repository."
        else:
            LAST_UPDATE_ERROR = f"GitHub update check failed ({error.code})."
        return None
    except (OSError, URLError, ValueError) as error:
        LAST_UPDATE_ERROR = f"GitHub update check failed: {error}"
        return None
    latest = str(payload.get("tag_name", "")).lstrip("v")
    release_url = str(payload.get("html_url", repository_url))
    DATA_ROOT.mkdir(parents=True, exist_ok=True)
    CACHE_FILE.write_text(
        json.dumps({"checked_at": time.time(), "latest": latest, "url": release_url}),
        encoding="utf-8",
    )
    current = installed_version()
    return UpdateInfo(current, latest, release_url) if _version_tuple(latest) > _version_tuple(current) else None


def update_command() -> list[str]:
    return [sys.executable, "-m", "pip", "install", "--upgrade", PACKAGE_NAME]


def update_command_for(info: UpdateInfo) -> list[str]:
    """Return a cross-platform pip command for the detected GitHub release."""
    repository_url = _repo_url()
    parsed = urlparse(repository_url)
    parts = [part for part in parsed.path.split("/") if part]
    if parsed.netloc == "github.com" and len(parts) >= 2:
        owner, repository = parts[0], parts[1].removesuffix(".git")
        archive = f"https://github.com/{owner}/{repository}/archive/refs/tags/v{info.latest}.zip"
        return [sys.executable, "-m", "pip", "install", "--upgrade", archive]
    return update_command()


def install_update(info: UpdateInfo) -> subprocess.CompletedProcess[str]:
    return subprocess.run(update_command_for(info), text=True, capture_output=True, check=False)
