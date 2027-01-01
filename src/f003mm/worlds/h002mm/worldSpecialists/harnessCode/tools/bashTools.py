"""runBash tool: one bash command in a fresh subshell."""

from __future__ import annotations

import asyncio
import os
import shutil
import subprocess
from dataclasses import dataclass

from pydantic_ai import ModelRetry, RunContext

from f003mm.utilities.workspace import workspace_root


MAX_COMMAND_LENGTH = 32_000


@dataclass
class BashDeps:
    """Working directory for runBash."""

    cwd: str = "."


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
    bash = shutil.which("bash") if os.name == "nt" else None
    environment = os.environ.copy()
    environment["HALLEN_WORKSPACE"] = str(cwd)
    args = [bash, "-c", command] if bash else command
    proc = await asyncio.create_subprocess_exec(
        *args,
        cwd=str(cwd),
        env=environment,
        stdout=asyncio.subprocess.PIPE,
        stderr=asyncio.subprocess.PIPE,
    ) if bash else await asyncio.create_subprocess_shell(
        command,
        cwd=ctx.deps.cwd,
        stdout=asyncio.subprocess.PIPE,
        stderr=asyncio.subprocess.PIPE,
    )
    async def stop() -> None:
        if os.name == "nt":
            subprocess.run(
                ["taskkill", "/T", "/F", "/PID", str(proc.pid)],
                capture_output=True,
            )
        else:
            proc.kill()
        try:
            await asyncio.wait_for(proc.wait(), 5)
        except TimeoutError:
            pass

    try:
        stdout, _ = await asyncio.wait_for(proc.communicate(), 120)
    except asyncio.TimeoutError:
        await stop()
        return {"output": "", "returncode": -1, "error": "Command timed out after 120 seconds"}
    except asyncio.CancelledError:
        await stop()
        raise
    return {
        "output": stdout.decode("utf-8", errors="replace"),
        "returncode": proc.returncode,
        "error": "",
    }


def runCommand(command: str, cwd: str = ".", timeout: int = 120) -> dict[str, object]:
    """Run one command and return output, returncode and error as data."""
    cwd_path = workspace_root(cwd)
    bash = shutil.which("bash") if os.name == "nt" else None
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
        )
    except subprocess.TimeoutExpired as e:
        output = e.output or ""
        if isinstance(output, bytes):
            output = output.decode("utf-8", errors="replace")
        return {"output": output, "returncode": -1, "error": str(e)}
    return {"output": result.stdout, "returncode": result.returncode, "error": ""}
