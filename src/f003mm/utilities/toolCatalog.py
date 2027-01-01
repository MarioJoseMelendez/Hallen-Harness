"""Collect every root-agent tool and specialist with its description and parameters."""

from __future__ import annotations

import inspect
import json
import sys
import typing
from pathlib import Path
from typing import Any

if __package__ in (None, ""):
    sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

from f003mm.tools import callOpenAlex, callTavily, callWikiData
from f003mm.tools.directoryTools import (
    currentDirectory,
    enterDirectory,
    listDirectory,
    parentDirectory,
)
from f003mm.worlds import specialistTools, worldTools


def _type_name(annotation: Any) -> str:
    if annotation is inspect.Parameter.empty:
        return "any"
    if annotation is str:
        return "str"
    if annotation is int:
        return "int"
    if annotation is float:
        return "float"
    if annotation is bool:
        return "bool"
    return str(annotation).replace("typing.", "")


def _parameters(tool: Any) -> list[dict[str, Any]]:
    try:
        hints = typing.get_type_hints(tool)
    except Exception:
        hints = {}
    parameters: list[dict[str, Any]] = []
    for name, parameter in inspect.signature(tool).parameters.items():
        if name in ("ctx", "self") or parameter.kind in (parameter.VAR_POSITIONAL, parameter.VAR_KEYWORD):
            continue
        entry: dict[str, Any] = {
            "type": _type_name(hints.get(name, parameter.annotation)),
            "required": parameter.default is inspect.Parameter.empty,
        }
        if parameter.default is not inspect.Parameter.empty:
            entry["default"] = parameter.default
        entry["name"] = name
        parameters.append(entry)
    return parameters


def _describe(tool: Any, kind: str, tool_type: str = "execute") -> dict[str, Any]:
    return {
        "name": tool.__name__,
        "kind": kind,
        "type": tool_type,
        "description": inspect.cleandoc(tool.__doc__ or ""),
        "arguments": _parameters(tool),
    }


def build_catalog() -> list[dict[str, Any]]:
    tools = [
        _describe(tool, "tool")
        for tool in (
            callTavily,
            callOpenAlex,
            callWikiData,
            listDirectory,
            enterDirectory,
            parentDirectory,
            currentDirectory,
        )
    ]
    tools.extend(_describe(item["tool"], "world tool", item.get("type", "execute")) for item in worldTools)
    tools.extend(_describe(tool, "specialist", "execute") for tool in specialistTools)
    return tools


agentTools = [
    callTavily,
    callOpenAlex,
    callWikiData,
    listDirectory,
    enterDirectory,
    parentDirectory,
    currentDirectory,
    *[t["tool"] for t in worldTools],
    *specialistTools,
]

TOOL_CATALOG = build_catalog()
TOOLS_CONTEXT = json.dumps(TOOL_CATALOG, ensure_ascii=False, indent=2)


if __name__ == "__main__":
    print(TOOLS_CONTEXT)
