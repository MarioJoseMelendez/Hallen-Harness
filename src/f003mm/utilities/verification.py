"""Model retries and checks for the root-agent output contract."""

from __future__ import annotations

import inspect
from typing import Any

from pydantic_ai.exceptions import (
    ModelConnectionError,
    ModelNotFoundError,
    ModelOverloadedError,
    ModelRateLimitError,
    ModelRequestRejectedError,
    ModelServerError,
    ModelTimeoutError,
    ModelUnavailableError,
)


def retryable(error: Exception) -> bool:
    try:
        if isinstance(error, ModelNotFoundError):
            return False
        return isinstance(
            error,
            (
                ModelConnectionError,
                ModelOverloadedError,
                ModelRateLimitError,
                ModelRequestRejectedError,
                ModelServerError,
                ModelTimeoutError,
                ModelUnavailableError,
            ),
        )
    except Exception:
        return False


def retry_wait(error: Exception) -> int:
    try:
        return 60 if isinstance(error, ModelRateLimitError) else 30
    except Exception:
        return 30


def arguments(step: Any, tool: Any) -> tuple[dict[str, Any], str | None]:
    try:
        if step.arguments is None:
            return {}, "missing arguments"
        parameters = [
            (name, parameter)
            for name, parameter in inspect.signature(tool).parameters.items()
            if name not in ("ctx", "self")
            and parameter.kind not in (parameter.VAR_POSITIONAL, parameter.VAR_KEYWORD)
        ]
        if len(step.arguments) > len(parameters):
            return {}, f"too many arguments for tool {step.tool!r}"
        values = {
            name: step.arguments[position]
            for position, (name, _) in enumerate(parameters[: len(step.arguments)])
        }
        return values, None
    except Exception as error:
        return {}, f"arguments verification failed: {type(error).__name__}: {error}"


def step_problem(step: Any, tools: dict[str, Any]) -> str | None:
    try:
        tool = tools.get(step.tool)
        if not step.goal or not step.goal.strip():
            return None
        if tool is None:
            return f"unknown tool: {step.tool}"
        values, problem = arguments(step, tool)
        if problem is not None:
            return problem
        parameters = {
            name: parameter
            for name, parameter in inspect.signature(tool).parameters.items()
            if name not in ("ctx", "self")
            and parameter.kind not in (parameter.VAR_POSITIONAL, parameter.VAR_KEYWORD)
        }
        for name, parameter in parameters.items():
            if parameter.default is parameter.empty and name not in values:
                return f"missing argument {name!r} for tool {step.tool!r}"
        return None
    except Exception as error:
        return f"step verification failed: {type(error).__name__}: {error}"


def plan_problem(
    plan: list[Any],
    tools: dict[str, Any],
    previous_steps: list[Any] | None = None,
) -> str | None:
    try:
        if not plan:
            return "plan must contain at least one step"
        for step in plan:
            if step.retry:
                previous = next(
                    (item for item in previous_steps or [] if item.stepID == step.stepID), None
                )
                if previous is None or not (isinstance(previous.result, dict) and previous.result.get("error")):
                    continue
                continue
            problem = step_problem(step, tools)
            if problem is not None:
                return problem
        return None
    except Exception as error:
        return f"plan verification failed: {type(error).__name__}: {error}"


def failed_steps_were_retried(steps: list[Any]) -> bool:
    try:
        for position, step in enumerate(steps):
            if not isinstance(step.result, dict) or not step.result.get("error"):
                continue
            retry_succeeded = any(
                later.tool == step.tool
                and later.arguments == step.arguments
                and (not isinstance(later.result, dict) or not later.result.get("error"))
                for later in steps[position + 1 :]
            )
            if not retry_succeeded:
                return False
        return True
    except Exception:
        return False


def unresolved_failed_steps(steps: list[Any]) -> list[Any]:
    """Return failed steps that have no later successful retry of the same call."""
    unresolved: list[Any] = []
    try:
        for position, step in enumerate(steps):
            if not isinstance(step.result, dict) or not step.result.get("error"):
                continue
            recovered = any(
                later.tool == step.tool
                and later.arguments == step.arguments
                and (not isinstance(later.result, dict) or not later.result.get("error"))
                for later in steps[position + 1 :]
            )
            if not recovered:
                unresolved.append(step)
    except Exception:
        return list(steps)
    return unresolved


def failure_report(steps: list[Any]) -> str:
    """Build a truthful final response when a tool failure remains unresolved."""
    failures = unresolved_failed_steps(steps)
    if not failures:
        return ""
    details = []
    for step in failures:
        result = step.result if isinstance(step.result, dict) else {}
        details.append(f"- {step.tool}: {result.get('error', 'unknown tool failure')}")
    return (
        "I could not complete the requested work because a tool failed. "
        "I have not confirmed that the requested files or changes exist.\n"
        + "\n".join(details)
    )
