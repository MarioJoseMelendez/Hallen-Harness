"""runBash tool: one bash command in a fresh subshell."""

from __future__ import annotations

import asyncio
import os
import re
import shutil
import subprocess
import tempfile
from dataclasses import dataclass
from functools import lru_cache
from pathlib import Path

from pydantic_ai import ModelRetry, RunContext

from f003mm.utilities.workspace import workspace_root


MAX_COMMAND_LENGTH = 32_000


@dataclass
class BashDeps:
    """Working directory for runBash."""

    cwd: str = "."


@lru_cache(maxsize=1)
def _usable_bash() -> str | None:
    executable = "bash.exe" if os.name == "nt" else "bash"
    seen: set[str] = set()
    for folder in os.environ.get("PATH", "").split(os.pathsep):
        candidate = Path(folder) / executable
        key = str(candidate).casefold()
        if key in seen or not candidate.is_file():
            continue
        seen.add(key)
        # System32\bash.exe is the WSL launcher, not a Bash runtime.  It can
        # block while WSL is being upgraded, so never select it for a tool call.
        if os.name == "nt" and candidate.parent.name.casefold() == "system32":
            continue
        try:
            probe = subprocess.run(
                [str(candidate), "-c", "printf hallen"],
                capture_output=True,
                text=True,
                timeout=2,
            )
        except (OSError, subprocess.TimeoutExpired):
            continue
        if probe.returncode == 0 and probe.stdout == "hallen":
            return str(candidate)
    return None


def _mirror_directory(source: Path, target: Path) -> None:
    target.mkdir(parents=True, exist_ok=True)
    for child in list(target.iterdir()):
        if not (source / child.name).exists():
            if child.is_dir() and not child.is_symlink():
                shutil.rmtree(child)
            else:
                child.unlink()
    for child in source.iterdir():
        destination = target / child.name
        if child.is_dir() and not child.is_symlink():
            if destination.exists() and not destination.is_dir():
                destination.unlink()
            _mirror_directory(child, destination)
        else:
            if destination.exists() and destination.is_dir():
                shutil.rmtree(destination)
            shutil.copy2(child, destination)


def _sync_attached(cwd: Path, *, to_alias: bool) -> None:
    raw = os.environ.get("HALLEN_ATTACHED")
    if not raw:
        return
    attached = Path(raw).expanduser().resolve()
    alias = (cwd / "attached").resolve()
    if alias == attached:
        return
    _mirror_directory(attached if to_alias else alias, alias if to_alias else attached)


def _workspace_escape_error(command: str) -> str | None:
    if re.search(r"(?<!\.)\.\.(?:[\\/]|$)", command):
        return "command blocked: parent traversal is outside the selected workspace"
    if re.search(r"(?im)(?:^|[;&|]\s*)(?:cd|pushd|set-location|sl)\s*(?:$|[-~])", command):
        return "command blocked: changing to the home or previous directory is outside the selected workspace"
    if re.search(r"(?im)(?:^|[;&|]\s*)(?:cd|pushd|set-location|sl)\s+(?:[\\/]|[A-Za-z]:[\\/]|~)", command):
        return "command blocked: changing to an absolute path is outside the selected workspace"
    return None


async def runBash(ctx: RunContext[BashDeps], command: str) -> dict[str, object]:
    """Run one bash command in the working directory and return its output.

    Every call is a fresh subshell: cd and environment changes do not persist.
    Returns output, returncode and error ("" when there was no error).
    """
    if len(command) > MAX_COMMAND_LENGTH:
        raise ModelRetry(
            f"Command is too long ({len(command)} characters; maximum {MAX_COMMAND_LENGTH}). "
            "Write the code to a file in small pieces and run it with a short command."
        )
    cwd = workspace_root(ctx.deps.cwd)
    if error := _workspace_escape_error(command):
        return {"output": "", "returncode": 2, "error": error}
    if os.name == "nt":
        # TODO: switch Windows back to the async subprocess path once the
        # supported Python/console combination no longer hangs on spawn.
        return runCommand(command, str(cwd), 120)
    try:
        _sync_attached(cwd, to_alias=True)
    except OSError as error:
        return {"output": "", "returncode": 1, "error": f"could not prepare attached alias: {error}"}

    bash = _usable_bash()
    if bash:
        argv = [bash, "-c", command]
        use_shell = False
    elif os.name == "nt":
        argv = command
        use_shell = True
    else:
        argv = ["/bin/sh", "-c", command]
        use_shell = False
    environment = os.environ.copy()
    environment["HALLEN_WORKSPACE"] = str(cwd)
    try:
        with tempfile.TemporaryFile() as stdout_file, tempfile.TemporaryFile() as stderr_file:
            process = subprocess.Popen(
                argv,
                shell=use_shell,
                cwd=str(cwd),
                env=environment,
                stdin=subprocess.DEVNULL,
                stdout=stdout_file,
                stderr=stderr_file,
            )
            deadline = asyncio.get_running_loop().time() + 120
            while process.poll() is None:
                if asyncio.get_running_loop().time() >= deadline:
                    process.kill()
                    process.wait(timeout=5)
                    return {"output": "", "returncode": -1, "error": "command timed out after 120 seconds"}
                await asyncio.sleep(0.05)
            stdout_file.seek(0)
            stderr_file.seek(0)
            stdout = stdout_file.read().decode("utf-8", errors="replace")
            stderr = stderr_file.read().decode("utf-8", errors="replace")
    except OSError as error:
        return {"output": "", "returncode": 1, "error": str(error)}

    try:
        _sync_attached(cwd, to_alias=False)
    except OSError as error:
        return {
            "output": stdout,
            "returncode": 1,
            "error": f"command completed but attached sync failed: {error}",
        }
    output = stdout
    error = stderr.strip() if process.returncode != 0 else ""
    if process.returncode != 0 and not error:
        error = f"command exited with code {process.returncode}"
    return {"output": output, "returncode": process.returncode, "error": error}


def runCommand(command: str, cwd: str = ".", timeout: int = 120) -> dict[str, object]:
    """Run one command and return output, returncode and error as data."""
    cwd_path = workspace_root(cwd)
    if error := _workspace_escape_error(command):
        return {"output": "", "returncode": 2, "error": error}
    try:
        _sync_attached(cwd_path, to_alias=True)
    except OSError as error:
        return {"output": "", "returncode": 1, "error": f"could not prepare attached alias: {error}"}
    bash = _usable_bash()
    environment = os.environ.copy()
    environment["HALLEN_WORKSPACE"] = str(cwd_path)
    try:
        result = subprocess.run(
            [bash, "-c", command] if bash else command,
            shell=not bash,
            cwd=str(cwd_path),
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            timeout=timeout,
            env=environment,
        )
    except subprocess.TimeoutExpired as e:
        output = e.output or ""
        if isinstance(output, bytes):
            output = output.decode("utf-8", errors="replace")
        return {"output": output, "returncode": -1, "error": str(e)}
    except OSError as e:
        return {"output": "", "returncode": 1, "error": str(e)}
    try:
        _sync_attached(cwd_path, to_alias=False)
    except OSError as error:
        return {
            "output": result.stdout,
            "returncode": 1,
            "error": f"command completed but attached sync failed: {error}",
        }
    error = result.stderr.strip() if result.returncode != 0 else ""
    if result.returncode != 0 and not error:
        error = f"command exited with code {result.returncode}"
    return {"output": result.stdout, "returncode": result.returncode, "error": error}
