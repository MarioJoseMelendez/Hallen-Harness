"""Worlds loader for direct tools, specialist tools, and specialist agents."""

from __future__ import annotations

import asyncio
import importlib
import os
import sys
import tomllib
from contextvars import ContextVar
from pathlib import Path

from f003mm.utilities.models import (
    SPECIALIST_TIMEOUT_SECONDS,
    model_settings,
)


def _import_from(folder: str, module_name: str, extra: str):
    """Import module_name with folder (and extra) temporarily on sys.path."""
    added = []
    for p in (folder, extra):
        if p not in sys.path:
            sys.path.insert(0, p)
            added.append(p)
    try:
        return importlib.import_module(module_name)
    finally:
        for p in added:
            sys.path.remove(p)


def _load_manifests(root: Path) -> tuple[list[dict], list[dict], dict[str, list[dict]]]:
    """Load the .world manifest at the root of each child folder of root.

    Each worldTool entry gains its resolved callable under "tool", imported
    from the worldTools/ folder. Each specialist entry gains its resolved
    agent under "rootAgent" (and its deps type under "depsType"), imported
    from worldSpecialists/<name>/. Its nested specialistTools are resolved
    into the entry's "toolset" and are never added to the root worldTools.
    """
    worldTools: list[dict] = []
    worldSpecialists: list[dict] = []
    specialistToolsets: dict[str, list[dict]] = {}
    src = str(root.parents[1])
    for manifest in sorted(root.glob("*/*.world")):
        world = tomllib.loads(manifest.read_text(encoding="utf-8"))
        for tool in world.get("worldTools", []):
            entry = dict(tool)
            module_name, function = entry["handler"].split(":")
            module = _import_from(str(manifest.parent), module_name, src)
            entry["tool"] = getattr(module, function)
            worldTools.append(entry)
        for specialist in world.get("worldSpecialists", []):
            entry = dict(specialist)
            module_name, variable = entry["handler"].split(":")
            folder = str(manifest.parent / "worldSpecialists" / entry["name"])
            toolset: list[dict] = []
            for raw_tool in entry.pop("specialistTools", []):
                tool_entry = dict(raw_tool)
                tool_module_name, function = tool_entry["handler"].split(":")
                tool_module = _import_from(folder, tool_module_name, src)
                tool_entry["tool"] = getattr(tool_module, function)
                toolset.append(tool_entry)
            # Building the agent builds its model provider, which requires
            # a key to exist; a real key from the environment wins.
            os.environ.setdefault("GOOGLE_API_KEY", "test-key-for-import-only")
            module = _import_from(folder, module_name, src)
            entry["rootAgentFactory"] = getattr(module, "create_root_agent", None)
            entry["rootAgent"] = getattr(module, variable)
            entry["depsType"] = getattr(module, "BashDeps", None)
            entry["toolset"] = toolset
            specialistToolsets[entry["name"]] = toolset
            worldSpecialists.append(entry)
    return worldTools, worldSpecialists, specialistToolsets


SPECIALIST_USAGE: list[dict] = []
SPECIALIST_TRACE: list[dict] = []
SPECIALIST_HISTORY: dict[tuple[str, str], list] = {}
SPECIALIST_TOOLSETS: dict[str, list[dict]] = {}
_SESSION: ContextVar[str] = ContextVar("specialist_session", default="")


def setSpecialistSession(session_id: str) -> None:
    """The session whose specialists keep their own conversation context."""
    _SESSION.set(session_id)


def resetSpecialists() -> None:
    """Drop every specialist conversation, e.g. between fresh benchmark attempts."""
    SPECIALIST_HISTORY.clear()
    SPECIALIST_TRACE.clear()


def _specialist_tool(entry: dict):
    """Wrap one specialist's rootAgent as a tool function described by its .world entry."""

    async def delegate(task: str) -> str:
        factory = entry.get("rootAgentFactory")
        # A specialist client is session work, not process-global state.  Build
        # a fresh one for every call while the current async loop is active.
        toolset = [item["tool"] for item in entry.get("toolset", [])]
        agent = factory(tools=toolset) if factory is not None else entry["rootAgent"]
        key = (_SESSION.get(), entry["name"])
        history = SPECIALIST_HISTORY.get(key)
        workspace = os.environ.get("HALLEN_WORKSPACE") or os.getcwd()
        try:
            if entry.get("depsType") is not None:
                deps = entry["depsType"](cwd=workspace)
                result = await asyncio.wait_for(
                    agent.run(task, deps=deps, message_history=history, model_settings=_specialist_model_settings()),
                    SPECIALIST_TIMEOUT_SECONDS,
                )
            else:
                result = await asyncio.wait_for(
                    agent.run(task, message_history=history, model_settings=_specialist_model_settings()),
                    SPECIALIST_TIMEOUT_SECONDS,
                )
        except Exception as error:
            SPECIALIST_TRACE.append({
                "specialist": entry["name"],
                "task": task,
                "error": f"{type(error).__name__}: {error}",
            })
            raise
        SPECIALIST_HISTORY[key] = list(result.all_messages())
        usage = getattr(result, "usage", None)
        if usage is not None:
            SPECIALIST_USAGE.append({
                "specialist": entry["name"],
                "requests": getattr(usage, "requests", None),
                "input_tokens": getattr(usage, "input_tokens", None),
                "output_tokens": getattr(usage, "output_tokens", None),
            })
        SPECIALIST_TRACE.append({
            "specialist": entry["name"],
            "task": task,
            "output": result.output,
        })
        return result.output

    delegate.__name__ = entry["name"]
    delegate.__doc__ = (
        entry["description"]
        + "\n\nArgs:\n    task: What the specialist must do, with the context it needs."
    )
    return delegate


def _specialist_model_settings() -> dict:
    return model_settings(os.environ.get("HALLEN_SPECIALIST_MODEL", os.environ.get("HALLEN_MODEL", "")))


worldTools, worldSpecialists, SPECIALIST_TOOLSETS = _load_manifests(Path(__file__).parent)
specialistTools = [_specialist_tool(s) for s in worldSpecialists]

__all__ = [
    "worldTools",
    "worldSpecialists",
    "specialistTools",
    "SPECIALIST_USAGE",
    "SPECIALIST_TRACE",
    "SPECIALIST_HISTORY",
    "SPECIALIST_TOOLSETS",
    "setSpecialistSession",
    "resetSpecialists",
]
