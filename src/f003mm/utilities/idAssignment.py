"""Assign IDs when steps are added to the context list."""

from __future__ import annotations

from f003mm.agent import Step, agentTools


def addStep(steps: list[Step], step: Step) -> Step:
    """Append a step to the list and give it the next stepID."""
    if step.tool not in {tool.__name__ for tool in agentTools}:
        step.stepID = min((item.stepID for item in steps), default=0) - 1
        steps.append(step)
        return step
    step.stepID = max((item.stepID for item in steps), default=0) + 1
    steps.append(step)
    return step

