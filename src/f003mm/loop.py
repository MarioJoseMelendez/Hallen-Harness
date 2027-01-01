"""The Hallen loop: Einstein returns plans; code runs the steps."""

from __future__ import annotations

import asyncio
from contextlib import nullcontext
import inspect
import json
import os
import sqlite3
from base64 import b64encode
from pathlib import Path
from typing import Any

from pydantic_ai import BinaryContent, NativeOutput, ToolOutput
from pydantic_ai.exceptions import ModelRequestRejectedError, UnexpectedModelBehavior

from f003mm.agent import TASKS_INSTRUCTIONS, PLAN_INSTRUCTIONS, Plan, Step, Subtask, Tasks, agentTools, plan_instructions
from f003mm.utilities.idAssignment import addStep
from f003mm.utilities.models import SDK_TIMEOUT_SECONDS, TASKS_TIMEOUT_SECONDS, model_settings
from f003mm.utilities.workspace import resolve_inside
from f003mm.utilities.verification import (
    arguments,
    failure_report,
    failed_steps_were_retried,
    plan_problem,
    retry_wait,
    retryable,
)
from f003mm.worlds import setSpecialistSession, specialistTools, worldSpecialists, worldTools
from f003mm.utilities.toolCatalog import TOOL_CATALOG

DB_PATH = Path(__file__).resolve().parents[1] / "work.db"
MAX_ROUNDS = 20
SPECIALIST_NAMES = {tool.__name__ for tool in specialistTools}
TOOL_MAP = {tool.__name__: tool for tool in agentTools}
TOOL_TYPES = {
    entry["tool"].__name__: entry.get("type", "execute")
    for entry in worldTools
}
TOOL_TYPES.update({tool.__name__: "execute" for tool in specialistTools})
TOOL_TYPES.update({
    "listDirectory": "read",
    "currentDirectory": "read",
    "parentDirectory": "read",
    "enterDirectory": "read",
    "callTavily": "network",
    "callOpenAlex": "network",
    "callWikiData": "network",
})


def _jsonable(value: Any) -> Any:
    if isinstance(value, BinaryContent):
        return {
            "type": "binary",
            "media_type": value.media_type,
            "base64": b64encode(value.data).decode("ascii"),
        }
    if isinstance(value, (bytes, bytearray)):
        return {"type": "bytes", "base64": b64encode(bytes(value)).decode("ascii")}
    if isinstance(value, dict):
        return {str(key): _jsonable(item) for key, item in value.items()}
    if isinstance(value, (list, tuple)):
        return [_jsonable(item) for item in value]
    if value is None or isinstance(value, (str, int, float, bool)):
        return value
    return {"type": "repr", "value": repr(value)}


# TODO: base64 inflates images by ~33% and repr is not reversible; store file paths or BLOBs if results get large.
def _dump(value: Any) -> str:
    return json.dumps(_jsonable(value), ensure_ascii=False)


def _prompt_result(value: Any) -> str:
    text = _dump(value)
    if len(text) <= 2_000:
        return text
    return text[:1_000] + "\n... evidence truncated ...\n" + text[-1_000:]


def _build_prompt(task: str, steps: list[Step]) -> str:
    latest_steps = []
    seen_calls = set()
    for step in reversed(steps):
        call = (step.tool, tuple(step.arguments or []))
        if call not in seen_calls:
            latest_steps.append(step)
            seen_calls.add(call)
    steps_text = "\n\n".join(
        f"- stepID: {step.stepID}\n  tool: {step.tool}\n  goal: {step.goal}\n"
        f"  arguments: {_dump(step.arguments)}\n  result: {_prompt_result(step.result)}"
        for step in reversed(latest_steps)
    ) or "(none)"
    workspace = Path(os.environ.get("HALLEN_WORKSPACE") or Path.cwd()).resolve()
    return (
        f"Task:\n{task}\n\nSelected working workspace:\n{workspace}\n"
        "The attached/ path is a virtual alias for the session's attached files.\n\n"
        "Evidence:\n"
        f"{steps_text}"
    )


async def _execute_step(step: Step) -> None:
    tool = TOOL_MAP.get(step.tool)
    if tool is None:
        step.result = {"error": f"unknown tool: {step.tool}"}
        return
    values, problem = arguments(step, tool)
    if problem is not None:
        step.result = {"error": problem}
        return
    if step.tool in SPECIALIST_NAMES:
        task = values.get("task", "")
        values["task"] = f"{step.goal}\n\n{task}".strip()
    try:
        if inspect.iscoroutinefunction(tool):
            step.result = await tool(**values)
        else:
            step.result = tool(**values)
    except Exception as error:
        step.result = {"error": f"{type(error).__name__}: {error}"}


def _same_call(first: Step, second: Step) -> bool:
    return first.tool == second.tool and first.arguments == second.arguments


def _is_retry(step: Step) -> bool:
    return step.retry


def _failed(step: Step) -> bool:
    return isinstance(step.result, dict) and bool(step.result.get("error"))


async def _run(
    agent,
    prompt: str,
    output_type,
    on_retry=None,
    validate=None,
    instructions=None,
    structured_type=None,
    timeout_seconds: int = SDK_TIMEOUT_SECONDS,
):
    current_prompt = prompt
    problem = ""
    settings = model_settings(os.environ.get("HALLEN_MODEL", ""), os.environ.get("HALLEN_THINKING"))
    modes = [output_type]
    if structured_type is not None:
        modes = [ToolOutput(structured_type), NativeOutput(structured_type), str]
    mode = 0
    for attempt in range(1, MAX_ROUNDS + 1):
        wait_seconds = 0
        try:
            override = agent.override(instructions=instructions) if instructions else nullcontext()
            with override:
                result = await asyncio.wait_for(
                    agent.run(
                        current_prompt,
                        output_type=modes[mode],
                        retries={"output": 0},
                        model_settings=settings,
                    ),
                    timeout=timeout_seconds,
                )
        except asyncio.TimeoutError:
            problem = f"model request timed out after {timeout_seconds}s"
        except UnexpectedModelBehavior as error:
            if not str(error).startswith("Exceeded maximum output retries"):
                raise
            if mode < len(modes) - 1:
                mode += 1
                current_prompt = prompt
                continue
            problem = f"output did not match the contract: {error}"
        except Exception as error:
            if isinstance(error, ModelRequestRejectedError) and mode < len(modes) - 1:
                mode += 1
                current_prompt = prompt
                continue
            if not retryable(error):
                raise
            problem = f"model request failed: {type(error).__name__}: {error}"
            wait_seconds = retry_wait(error)
        else:
            output = result.output
            if structured_type is not None and mode == len(modes) - 1:
                try:
                    output = structured_type.model_validate_json(output)
                except Exception as error:
                    problem = f"text JSON did not match the contract: {type(error).__name__}: {error}"
                    output = None
            else:
                problem = validate(output) if validate is not None else None
            if problem is None:
                return output
        if attempt < MAX_ROUNDS:
            if os.environ.get("HALLEN_DEBUG"):
                print(f"  [root] retry {attempt}/{MAX_ROUNDS - 1}: {problem}", flush=True)
            if on_retry is not None:
                try:
                    on_retry(attempt, MAX_ROUNDS - 1)
                except Exception:
                    pass
            if wait_seconds:
                await asyncio.sleep(wait_seconds)
            current_prompt = (
                f"{prompt}\n\nYour previous answer failed validation: {problem}\n"
                "Return a corrected answer that satisfies the contract."
            )
    raise RuntimeError(f"model kept failing the output contract: {problem}")


def _tasks_problem(tasks: Tasks) -> str | None:
    try:
        if not tasks.task.strip():
            return "Tasks.task cannot be empty"
        if not tasks.subtasks:
            return "Tasks.subtasks cannot be empty"
        ids = [subtask.id for subtask in tasks.subtasks]
        if len(ids) != len(set(ids)):
            return "subtask ids must be unique"
        known = set(ids)
        for subtask in tasks.subtasks:
            if not subtask.task.strip():
                return f"subtask {subtask.id} task cannot be empty"
            if subtask.max_calls < 1:
                return f"subtask {subtask.id} max_calls must be at least 1"
            if not subtask.allowed_tool_types:
                return f"subtask {subtask.id} allowed_tool_types cannot be empty"
            if subtask.id in subtask.depends_on:
                return f"subtask {subtask.id} cannot depend on itself"
            if any(dependency not in known for dependency in subtask.depends_on):
                return f"subtask {subtask.id} has an unknown dependency"
            for raw in subtask.entregable:
                path = Path(raw)
                if not raw or path.is_absolute() or ".." in path.parts:
                    return f"subtask {subtask.id} has an invalid relative entregable path"
        visiting: set[int] = set()
        visited: set[int] = set()
        by_id = {subtask.id: subtask for subtask in tasks.subtasks}

        def visit(subtask_id: int) -> bool:
            if subtask_id in visiting:
                return False
            if subtask_id in visited:
                return True
            visiting.add(subtask_id)
            if not all(visit(dependency) for dependency in by_id[subtask_id].depends_on):
                return False
            visiting.remove(subtask_id)
            visited.add(subtask_id)
            return True

        if not all(visit(subtask_id) for subtask_id in ids):
            return "subtask dependencies cannot contain a cycle"
        return None
    except Exception as error:
        return f"Tasks verification failed: {type(error).__name__}: {error}"


def _task_override(
    subtask: Subtask,
    workspace: Path,
    calls_used: int = 0,
    missing: list[str] | None = None,
) -> str:
    paths = subtask.entregable or ["(none: this subtask has no file deliverable)"]
    calls_left = max(subtask.max_calls - calls_used, 0)
    text = (
        f"Current subtask: {subtask.task}\n"
        f"Work only on this subtask. Working workspace: {workspace}\n"
        f"Subtask tool-call budget: {subtask.max_calls}. Calls used: {calls_used}. Calls left: {calls_left}.\n"
        f"Allowed tool types: {', '.join(subtask.allowed_tool_types)}.\n"
        "You must finish this subtask within the calls left. Do not spend a call on a duplicate action.\n"
        "Human-provided files are under attached/.\n"
        "Required entregables (relative to the workspace):\n"
        + "\n".join(f"- {path}" for path in paths)
        + "\nDo not declare the subtask complete until you have checked its result."
    )
    if missing:
        text += (
            "\nThe deterministic check did not find these entregables at the declared paths:\n"
            + "\n".join(f"- {path}" for path in missing)
            + "\nCreate or repair them at exactly those relative paths, then verify they exist."
        )
    return text


def _allowed_tool_problem(plan: Plan, allowed_tool_types: list[str]) -> str | None:
    for step in plan.plan:
        if not step.tool or not step.goal or not step.goal.strip():
            continue
        tool_type = TOOL_TYPES.get(step.tool)
        if tool_type is not None and tool_type not in allowed_tool_types:
            return (
                f"tool {step.tool} has type {tool_type}, which is not allowed for this subtask; "
                f"allowed types: {', '.join(allowed_tool_types)}"
            )
    return None


def _tool_context_for_types(allowed_tool_types: list[str] | None) -> str:
    if allowed_tool_types is None:
        return json.dumps(TOOL_CATALOG, ensure_ascii=False, indent=2)
    catalog = [entry for entry in TOOL_CATALOG if entry.get("type") in allowed_tool_types]
    return json.dumps(catalog, ensure_ascii=False, indent=2)


def _check_deliverables(subtasks: list[Subtask], workspace: Path) -> dict[str, Any]:
    checked: list[str] = []
    missing: list[str] = []
    for subtask in subtasks:
        for raw in subtask.entregable:
            checked.append(raw)
            try:
                path = resolve_inside(workspace, raw)
            except ValueError:
                missing.append(raw)
                continue
            if not path.exists():
                missing.append(raw)
    return {"checked": checked, "missing": missing, "passed": not missing}


def _plan_problem(plan: Plan, steps: list[Step], allowed_tool_types: list[str] | None) -> str | None:
    if not plan.plan:
        return "initial plan cannot be empty" if not steps else None
    problem = plan_problem(plan.plan, TOOL_MAP, steps)
    if problem is not None:
        return problem
    if allowed_tool_types is not None:
        return _allowed_tool_problem(plan, allowed_tool_types)
    return None


def _write_subtasks(workspace: Path, records: list[dict[str, Any]]) -> None:
    (workspace / "subtasks.json").write_text(
        json.dumps(records, indent=2, ensure_ascii=False), encoding="utf-8"
    )


def _write_db(session_id: str, steps: list[Step]) -> None:
    connection = sqlite3.connect(DB_PATH)
    try:
        with connection:
            connection.execute(
                "CREATE TABLE IF NOT EXISTS steps ("
                "session_id TEXT, stepID INTEGER, tool TEXT, goal TEXT, arguments TEXT, result TEXT)"
            )
            for step in steps:
                connection.execute(
                    "INSERT INTO steps (session_id, stepID, tool, goal, arguments, result) VALUES (?, ?, ?, ?, ?, ?)",
                    (session_id, step.stepID, step.tool, step.goal, _dump(step.arguments), _dump(step.result)),
                )
    finally:
        connection.close()


async def _run_planned_task(
    agent,
    task: str,
    steps: list[Step],
    retry_counts: dict[tuple[int, tuple[Any, ...]], int],
    on_retry=None,
    on_context=None,
    instructions: str = PLAN_INSTRUCTIONS,
    force_execution: bool = False,
    on_progress=None,
    max_calls: int | None = None,
    allowed_tool_types: list[str] | None = None,
) -> None:
    resolved = False
    calls_used = 0
    for round_number in range(1, MAX_ROUNDS + 1):
        if on_progress is not None:
            on_progress({"phase": "plan_request", "round": round_number})
        plan = await _run(
            agent,
            _build_prompt(task, steps)
            + (
                f"\n\nSubtask budget: {calls_used}/{max_calls} tool calls used; "
                f"{max_calls - calls_used} remaining."
                if max_calls is not None
                else ""
            )
            + "\n\nCurrent required output: return a Plan only. Return an empty plan when no more tool work is needed. Do not return a final answer.",
            NativeOutput(Plan),
            on_retry,
            validate=lambda output: _plan_problem(
                output,
                steps,
                allowed_tool_types,
            ),
            instructions=(plan_instructions(_tool_context_for_types(allowed_tool_types)) if allowed_tool_types is not None else instructions)
            + "\nA plan may contain a single step. The goal is to complete the indicated task.",
            structured_type=Plan,
        )
        if on_progress is not None:
            on_progress(
                {
                    "phase": "plan_received",
                    "round": round_number,
                    "tools": [step.tool for step in plan.plan],
                }
            )
        if not plan.plan:
            resolved = True
            break
        actionable = False
        exhausted_retry = False
        for step in plan.plan:
            if not step.goal or not step.goal.strip():
                continue
            if step.retry:
                if max_calls is not None and calls_used >= max_calls:
                    raise RuntimeError("subtask max_calls reached")
                index = next((index for index, item in enumerate(steps) if item.stepID == step.stepID), None)
                if index is None or not _failed(steps[index]):
                    continue
                previous = steps[index]
                step_id = previous.stepID
                requested_arguments = tuple(
                    step.arguments if step.arguments is not None else (previous.arguments or [])
                )
                retry_key = (step_id, requested_arguments) if step_id is not None else None
                if retry_key is not None and retry_counts.get(retry_key, 0) >= 1:
                    previous_error = previous.result.get("error") if isinstance(previous.result, dict) else previous.result
                    previous.result = {
                        "error": f"retry exhausted for stepID {step_id}: {previous_error}"
                    }
                    exhausted_retry = True
                    if on_context is not None:
                        on_context(_build_prompt(task, steps))
                    continue
                if retry_key is not None:
                    retry_counts[retry_key] = retry_counts.get(retry_key, 0) + 1
                step.tool = previous.tool
                step.goal = f"retry: {previous.goal}"
                if step.arguments is None:
                    step.arguments = previous.arguments
                step.result = None
                steps[index] = step
                if on_progress is not None:
                    on_progress({"phase": "tool_start", "stepID": step.stepID, "tool": step.tool})
                await _execute_step(step)
                calls_used += 1
                if on_progress is not None:
                    on_progress(
                        {
                            "phase": "tool_end",
                            "stepID": step.stepID,
                            "tool": step.tool,
                            "error": step.result.get("error") if isinstance(step.result, dict) else None,
                        }
                    )
                actionable = True
                if on_context is not None:
                    on_context(_build_prompt(task, steps))
                if max_calls is not None and calls_used >= max_calls:
                    if _failed(step):
                        raise RuntimeError("subtask max_calls reached after a failed tool call")
                    resolved = True
                    break
                continue
            duplicate = None
            if not _is_retry(step) and not force_execution:
                duplicate = next((item for item in reversed(steps) if _same_call(step, item)), None)
            if duplicate is not None and not _failed(duplicate):
                step.result = duplicate.result
                addStep(steps, step)
                if on_context is not None:
                    on_context(_build_prompt(task, steps))
                continue
            addStep(steps, step)
            if on_progress is not None:
                on_progress({"phase": "tool_start", "stepID": step.stepID, "tool": step.tool})
            await _execute_step(step)
            calls_used += 1
            if on_progress is not None:
                on_progress(
                    {
                        "phase": "tool_end",
                        "stepID": step.stepID,
                        "tool": step.tool,
                        "error": step.result.get("error") if isinstance(step.result, dict) else None,
                    }
                )
            actionable = True
            if on_context is not None:
                on_context(_build_prompt(task, steps))
            if max_calls is not None and calls_used >= max_calls:
                if _failed(step):
                    raise RuntimeError("subtask max_calls reached after a failed tool call")
                resolved = True
                break
        if resolved:
            break
        if exhausted_retry and not actionable:
            resolved = True
            break
        if failed_steps_were_retried(steps):
            continue
    if not resolved:
        raise RuntimeError("plan loop reached maximum rounds")
    return calls_used


async def run(agent, task: str, session_id: str, on_retry=None, on_context=None, on_subtask=None) -> str:
    setSpecialistSession(session_id)
    workspace = Path(os.environ.get("HALLEN_WORKSPACE") or Path.cwd()).resolve()
    steps: list[Step] = []
    retry_counts: dict[tuple[int, tuple[Any, ...]], int] = {}
    if on_context is not None:
        on_context(_build_prompt(task, steps))
    tasks = await _run(
        agent,
        f"Human task:\n{task}\n\nReturn the initial Tasks decomposition only.",
        NativeOutput(Tasks),
        on_retry,
        validate=_tasks_problem,
        instructions=TASKS_INSTRUCTIONS,
        structured_type=Tasks,
        timeout_seconds=TASKS_TIMEOUT_SECONDS,
    )
    subtasks = list(tasks.subtasks)
    final_id = max(subtask.id for subtask in subtasks) + 1
    subtasks.append(
        Subtask(
            id=final_id,
            task="Verify every declared entregable and every original human specification.",
            max_calls=1,
            allowed_tool_types=["read", "write", "execute", "network"],
            depends_on=[subtask.id for subtask in subtasks],
            entregable=[],
        )
    )
    records = [
        {
            "id": subtask.id,
            "task": subtask.task,
            "max_calls": subtask.max_calls,
            "allowed_tool_types": subtask.allowed_tool_types,
            "calls_used": 0,
            "depends_on": subtask.depends_on,
            "entregable": subtask.entregable,
            "status": "pending",
        }
        for subtask in subtasks
    ]
    record_by_id = {record["id"]: record for record in records}

    def track(subtask: Subtask, status: str, **extra: Any) -> None:
        record = record_by_id[subtask.id]
        record["status"] = status
        record.update(extra)
        _write_subtasks(workspace, records)
        if on_subtask is not None:
            try:
                on_subtask(dict(record))
            except Exception:
                pass

    def progress(subtask: Subtask, event: dict[str, Any]) -> None:
        record = record_by_id[subtask.id]
        record.setdefault("events", []).append(event)
        record["phase"] = event.get("phase")
        if "stepID" in event:
            record["stepID"] = event["stepID"]
        if "tool" in event:
            record["tool"] = event["tool"]
        _write_subtasks(workspace, records)
        if on_subtask is not None:
            try:
                on_subtask(dict(record))
            except Exception:
                pass

    _write_subtasks(workspace, records)
    completed: set[int] = set()
    pending = list(subtasks)
    while pending:
        next_subtask = next(
            (
                subtask
                for subtask in pending
                if all(dependency in completed for dependency in subtask.depends_on)
            ),
            None,
        )
        if next_subtask is None:
            raise RuntimeError("subtask dependencies could not be scheduled")
        pending.remove(next_subtask)
        track(next_subtask, "running")
        try:
            calls_used = await _run_planned_task(
                agent,
                f"{task}\n\n{_task_override(next_subtask, workspace)}",
                steps,
                retry_counts,
                on_retry,
                on_context,
                on_progress=lambda event, current=next_subtask: progress(current, event),
                max_calls=next_subtask.max_calls,
                allowed_tool_types=next_subtask.allowed_tool_types,
            )
        except Exception as error:
            track(next_subtask, "failed", error=f"{type(error).__name__}: {error}")
            raise
        completed.add(next_subtask.id)
        track(next_subtask, "completed", calls_used=calls_used)

    check = _check_deliverables(subtasks, workspace)
    recovered: set[int] = set()
    while check["missing"]:
        missing_by_subtask = {
            subtask.id: [path for path in subtask.entregable if path in check["missing"]]
            for subtask in subtasks
            if any(path in check["missing"] for path in subtask.entregable)
        }
        candidates = [subtask for subtask in subtasks if subtask.id in missing_by_subtask and subtask.id not in recovered]
        if not candidates:
            break
        for subtask in candidates:
            track(subtask, "recovering", missing=missing_by_subtask[subtask.id])
            try:
                calls_used = await _run_planned_task(
                    agent,
                    f"{task}\n\n{_task_override(subtask, workspace, missing=missing_by_subtask[subtask.id])}",
                    steps,
                    retry_counts,
                    on_retry,
                    on_context,
                    force_execution=True,
                    on_progress=lambda event, current=subtask: progress(current, event),
                    max_calls=subtask.max_calls,
                    allowed_tool_types=subtask.allowed_tool_types,
                )
            except Exception as error:
                track(subtask, "failed", error=f"{type(error).__name__}: {error}")
                raise
            recovered.add(subtask.id)
            track(subtask, "completed", recovered=True, calls_used=calls_used)
        check = _check_deliverables(subtasks, workspace)

    if check["missing"]:
        for subtask in subtasks:
            missing = [path for path in subtask.entregable if path in check["missing"]]
            if missing:
                track(subtask, "failed", missing=missing)

    _write_db(session_id, steps)
    failure = failure_report(steps)
    if failure:
        return failure
    prompt = _build_prompt(task, steps)
    prompt += (
        "\n\nDeterministic deliverables check:\n"
        f"{_dump(check)}\n"
        "All planned tool work is complete. Answer the human's task using the evidence. "
        "If the deterministic check passed false, state that the work is incomplete and list missing paths."
    )
    return await _run(
        agent,
        prompt,
        str,
        on_retry,
        validate=lambda output: None if output.strip() else "final answer is empty",
    )
