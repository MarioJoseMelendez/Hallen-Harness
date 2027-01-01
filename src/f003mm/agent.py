import os
from typing import Any

from pydantic import BaseModel
from pydantic.json_schema import SkipJsonSchema
from pydantic_ai import Agent

from f003mm.utilities.models import model_from_environment, model_from_provider
from f003mm.utilities.toolCatalog import TOOLS_CONTEXT, agentTools
from f003mm.worlds import specialistTools, worldTools


class Step(BaseModel):
    stepID: int | None = None
    retry: bool = False
    tool: str | None = None
    goal: str | None = None
    arguments: list[str | int | float | bool | None] | None = None
    result: SkipJsonSchema[Any] = None


class Plan(BaseModel):
    plan: list[Step]


class Subtask(BaseModel):
    id: int
    task: str
    max_calls: int
    allowed_tool_types: list[str]
    depends_on: list[int] = []
    entregable: list[str] = []


class Tasks(BaseModel):
    task: str
    subtasks: list[Subtask]


class Conversation(BaseModel):
    message: str | None = None
    run: bool | None = None
    task: str | None = None


ROOT_INSTRUCTIONS = """You are a scientific agent working on the human's task.
Reason from the evidence you receive. Never invent data, numbers, tool results,
files or completed work. Tool errors, non-zero return codes, status=error
results, and missing deliverables are authoritative failures. You have permission
and responsibility to tell the human that work failed; never describe a failed
operation as completed. Ask the human when required information is missing."""


CONVERSATION_INSTRUCTIONS = """Classify the user's latest message before any work loop starts.
Return only the Conversation JSON object.
Use the supplied conversation history to resolve references such as "again", "retry
that", or "do it once more". Reuse the latest relevant task instead of asking the
user to repeat it. Do not reuse an old task when the user starts a new subject.
Use run=false (or omit run) and put the natural-language reply in message when the
user is asking, discussing, or clarifying without asking Hallen to do work.
Use run=true only when the user is asking Hallen to perform work. When run=true,
put the exact executable task in task. Include message only when a conversational
acknowledgement is useful. Never put the task in message alone.
"""


TASKS_INSTRUCTIONS = """You decompose the human's task into independent subtasks.
Return only the requested JSON Tasks object, never prose or tool calls.
The general task is the user's task. Divide it by concrete deliverables or by
dependencies: a subtask may depend on earlier subtask ids whose results it needs.
Every entregable is a relative path inside the selected working workspace, never an absolute
path and never a path containing '..'. Use an empty entregable list when a subtask
only analyzes, decides, or verifies without creating a file.
Every subtask must include max_calls, the maximum number of tool calls allowed for
that subtask. Use the smallest number that can complete it. The root must finish
the subtask within that budget; max_calls counts actual tool executions, including
retries.
allowed_tool_types lists the only tool types the subtask may use. Use read for
inspection, write for file changes, execute for code or specialist work, and
network for external calls.

The contract is:
{"task":"general task","subtasks":[
  {"id":1,"task":"clean the attached data","max_calls":2,"allowed_tool_types":["read","write"],"depends_on":[],"entregable":["clean/data.csv"]},
  {"id":2,"task":"train the model from the cleaned data","max_calls":3,"allowed_tool_types":["read","execute","write"],"depends_on":[1],"entregable":["model/model.pkl","model/train.py"]}
]}

Example for an analysis-only subtask:
{"id":1,"task":"inspect the attached workbook and decide which columns are usable","max_calls":1,"allowed_tool_types":["read"],"depends_on":[],"entregable":[]}

Use unique integer ids. Include every phase needed for the general task. Do not
execute the task and do not return a Plan; return only Tasks."""


PLAN_INSTRUCTIONS = f"""You return Plans for a scientific agent working in its selected working workspace.
Everything supplied by the human is under attached/. Return only the requested JSON
Plan, never prose or tool calls.
The root owns the human's task. A specialist step is only an evidence task: ask it
to answer one observable question, create one bounded artifact, or verify one
condition and print the evidence. Never send the whole human task to a specialist
or ask it to decide whether the task is complete. Use the returned evidence to plan
the next step yourself.
Keep steps small. After any step creates a requested file or result, plan a separate
verification step that checks it exists and meets every specification from the human
before reporting completion.
When no more tool work is needed,
return {{"plan":[]}}.
A new step has tool, goal and positional arguments. The arguments field is always a
JSON array, including when there is one value or no values. harnessCode takes one
value:
{{"tool":"harnessCode","goal":"analyze the file","arguments":["Use Python on attached/data.xlsx."]}}
For a tool with no parameters use {{"arguments":[]}}. Never use an object for
arguments. In the tool catalog, arguments is a list of descriptors in positional
order; in a Plan, arguments is the list of values in that same order.
Example tool catalog entry and Plan call for a directory tool:
catalog: {{"name":"listDirectory","arguments":[{{"name":"path","type":"str","required":false,"default":"."}}]}}
Plan: {{"plan":[{{"tool":"listDirectory","goal":"inspect the workspace","arguments":["."]}}]}}
Example tool catalog entry and Plan call for harnessCode:
catalog: {{"name":"harnessCode","arguments":[{{"name":"task","type":"str","required":true}}]}}
Plan: {{"plan":[{{"tool":"harnessCode","goal":"inspect the data","arguments":["Use pandas to inspect attached/train.csv and report its shape."]}}]}}
For harnessCode, the one array value is the complete task string. Do not put
{{"task":"..."}} inside arguments.
To retry a failed step, return only {{"stepID":3,"retry":true}}. Include
arguments only when changing them. The loop copies that step and adds retry: to
its goal. Each failed step call may be retried once when its arguments are unchanged.
If that retry fails, do not request the same step with the same arguments again;
continue with another step or return {{"plan":[]}}. Use only
these tools and their parameter order:
{TOOLS_CONTEXT}"""


def plan_instructions(tool_context: str) -> str:
    """Return plan instructions with only the catalog supplied for this subtask."""
    marker = "Use only\nthese tools and their parameter order:\n"
    prefix, separator, _ = PLAN_INSTRUCTIONS.partition(marker)
    return prefix + separator + tool_context


def create_root_agent(provider=None, model_name: str | None = None):
    """Create a root agent for the selected provider.

    Keeping this as a factory is important: the TUI can use a different model
    for each session without relying on import-time environment state.
    """
    if provider is not None:
        selected_model = model_name or provider.model
        qualified_model = f"{provider.protocol}:{selected_model}"
        os.environ["HALLEN_MODEL"] = qualified_model
        if provider.api_key:
            os.environ["HALLEN_MODEL_API_KEY"] = provider.api_key
        else:
            os.environ.pop("HALLEN_MODEL_API_KEY", None)
        if provider.base_url:
            os.environ["HALLEN_MODEL_BASE_URL"] = provider.base_url
        else:
            os.environ.pop("HALLEN_MODEL_BASE_URL", None)

        # The specialist follows the selected root provider by default.  A
        # separately configured specialist MODEL still wins.  Key/base URL
        # values alone do not make a separate specialist configuration: they
        # must not leave an old Gemini value behind when the root provider
        # changes between sessions.
        env_enabled = os.environ.get("HALLEN_USE_ENV", "false").strip().lower() in {"1", "true", "yes", "on"}
        specialist_model_is_explicit = env_enabled and bool(os.environ.get("HALLEN_SPECIALIST_MODEL"))
        if not specialist_model_is_explicit:
            os.environ["HALLEN_SPECIALIST_MODEL"] = qualified_model
            if provider.api_key:
                os.environ["HALLEN_SPECIALIST_MODEL_API_KEY"] = provider.api_key
            else:
                os.environ.pop("HALLEN_SPECIALIST_MODEL_API_KEY", None)
            if provider.base_url:
                os.environ["HALLEN_SPECIALIST_MODEL_BASE_URL"] = provider.base_url
            else:
                os.environ.pop("HALLEN_SPECIALIST_MODEL_BASE_URL", None)

    model = model_from_provider(provider, model_name) if provider is not None else model_from_environment(name_override=model_name)
    return Agent(
        model=model,
        name="einstein",
        description="Scientific agent: data analysis, data science and data engineering tasks inside its selected working workspace.",
        instructions=ROOT_INSTRUCTIONS,
        output_type=str,
    )


