"""The default Hallen loop: plan, execute, and repeat without Tasks segmentation."""

from __future__ import annotations

from typing import Any

from pydantic_ai import NativeOutput

from f003mm.agent import PLAN_INSTRUCTIONS, Plan, Step
from f003mm.loop import (
    MAX_ROUNDS,
    TOOL_MAP,
    _build_prompt,
    _execute_step,
    _failed,
    _run,
    _same_call,
    _write_db,
)
from f003mm.utilities.idAssignment import addStep
from f003mm.utilities.verification import failure_report, failed_steps_were_retried, plan_problem
from f003mm.worlds import setSpecialistSession


async def run_default(
    agent,
    task: str,
    session_id: str,
    on_retry=None,
    on_context=None,
) -> str:
    """Run the original plan-only loop without an initial Tasks call."""
    setSpecialistSession(session_id)
    steps: list[Step] = []
    retry_counts: dict[tuple[int, tuple[Any, ...]], int] = {}
    if on_context is not None:
        on_context(_build_prompt(task, steps))

    resolved = False
    for _ in range(1, MAX_ROUNDS + 1):
        plan = await _run(
            agent,
            _build_prompt(task, steps)
            + "\n\nReturn a Plan only. Return an empty plan when no more tool work is needed. Do not return a final answer.",
            NativeOutput(Plan),
            on_retry,
            validate=lambda output: (
                "initial plan cannot be empty"
                if not output.plan and not steps
                else None if not output.plan else plan_problem(output.plan, TOOL_MAP, steps)
            ),
            instructions=PLAN_INSTRUCTIONS + "\nA plan may contain a single step.",
            structured_type=Plan,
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
                index = next((i for i, item in enumerate(steps) if item.stepID == step.stepID), None)
                if index is None or not _failed(steps[index]):
                    continue
                previous = steps[index]
                args = tuple(step.arguments if step.arguments is not None else (previous.arguments or []))
                key = (previous.stepID, args)
                if retry_counts.get(key, 0) >= 1:
                    previous.result = {"error": f"retry exhausted for stepID {previous.stepID}"}
                    exhausted_retry = True
                    continue
                retry_counts[key] = retry_counts.get(key, 0) + 1
                step.tool = previous.tool
                step.goal = f"retry: {previous.goal}"
                step.arguments = previous.arguments if step.arguments is None else step.arguments
                step.result = None
                steps[index] = step
                await _execute_step(step)
                actionable = True
            else:
                duplicate = next((item for item in reversed(steps) if _same_call(step, item)), None)
                if duplicate is not None and not _failed(duplicate):
                    step.result = duplicate.result
                    addStep(steps, step)
                    continue
                addStep(steps, step)
                await _execute_step(step)
                actionable = True
            if on_context is not None:
                on_context(_build_prompt(task, steps))
        if exhausted_retry and not actionable:
            resolved = True
            break
        if failed_steps_were_retried(steps):
            continue

    if not resolved:
        raise RuntimeError("plan loop reached maximum rounds")
    _write_db(session_id, steps)
    failure = failure_report(steps)
    if failure:
        return failure
    return await _run(
        agent,
        _build_prompt(task, steps) + "\n\nAll planned tool work is complete. Answer the human's task using the evidence.",
        str,
        on_retry,
        validate=lambda output: None if output.strip() else "final answer is empty",
    )
