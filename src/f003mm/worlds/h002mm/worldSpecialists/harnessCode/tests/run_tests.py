"""Plain tests, one call each. Run with: python tests/run_tests.py"""

import asyncio
import os
import sys
import tempfile
from pathlib import Path
from types import SimpleNamespace

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
# Importing rootAgent builds the google provider, which requires an API key to
# exist; the test agent below runs on TestModel and never calls google.
os.environ.setdefault("GOOGLE_API_KEY", "test-key-for-import-only")

from agent import INSTRUCTIONS, rootAgent
from pydantic_ai import Agent, ModelRetry
from pydantic_ai.models.test import TestModel
from tools.bashTools import MAX_COMMAND_LENGTH, BashDeps, runBash, runCommand
from tools.lineEditor import applyEdit, editLines


def test_runCommand_echo():
    result = runCommand("echo hola")
    assert result["output"].strip() == "hola" and result["returncode"] == 0 and result["error"] == "", result


def test_runBash_rejects_long_command():
    ctx = SimpleNamespace(deps=BashDeps(cwd="."))
    try:
        asyncio.run(runBash(ctx, "x" * (MAX_COMMAND_LENGTH + 1)))
    except ModelRetry as error:
        assert "too long" in str(error)
    else:
        raise AssertionError("expected ModelRetry")


def test_agent_system_runs_with_test_model():
    agent = Agent(
        TestModel(call_tools=[], custom_output_text="listo"),
        instructions=INSTRUCTIONS,
        tools=[runBash, editLines],
        deps_type=BashDeps,
    )
    result = agent.run_sync("tarea", deps=BashDeps(cwd="."))
    assert result.output == "listo", result.output


def test_line_editor_replaces_one_line():
    with tempfile.TemporaryDirectory() as tmp:
        target = Path(tmp) / "a.py"
        target.write_text("one\ntwo\nthree\n")
        result = applyEdit(target, 2, 2, "TWO")
        assert (result["removed"], result["added"], target.read_text()) == (["two"], ["TWO"], "one\nTWO\nthree\n")


if __name__ == "__main__":
    for test in (
        test_runCommand_echo,
        test_runBash_rejects_long_command,
        test_agent_system_runs_with_test_model,
        test_line_editor_replaces_one_line,
    ):
        test()
        print(f"ok {test.__name__}")