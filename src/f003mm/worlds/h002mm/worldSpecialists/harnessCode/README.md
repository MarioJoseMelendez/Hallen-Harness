# H002MM — harnessCode

Coding agent harness on Pydantic AI. This replaces the copied `h001mm`
mini-SWE-agent harness: one `rootAgent`, two tools (`runBash`, `editLines`),
no specialists (the original had none).

## Structure

```text
harnessCode/
  agent.py                     rootAgent
  tools/bashTools.py           runBash tool -> runCommand(command, cwd)
  tools/lineEditor.py          editLines tool -> applyEdit(path, start, end, text)
  tests/run_tests.py           plain tests, one call each
```

## Use

```python
from agent import rootAgent
from tools.bashTools import BashDeps

result = rootAgent.run_sync(
    "Fix the failing test in src/app.py",
    deps=BashDeps(cwd="path/to/workspace"),
)

print(result.output)  # the model's final text answer
```

The model is set where `rootAgent` is built in `agent.py`
(`'google:gemini-3.5-flash'`); change it there. Errors are raised, not
returned as data.

## Editing files: line editor only

`rootAgent` edits existing files only with the `editLines` tool, which
deletes or replaces a range of lines and returns what changed:

```python
editLines(file="src/app.py", start=10, end=12, text="new line 1\nnew line 2")
editLines(file="src/app.py", start=10, end=10)  # text="" deletes the range
```

The agent instructions say this explicitly and forbid editing in place with
`sed`, `cat >`, `echo >` or a script. Creating a brand-new file is the only
exception.

## Tests

```bash
python tests/run_tests.py
```

## Phase 1 limits

No trajectory file, no step/cost/time limits, no specialists. One path:
`rootAgent` -> `runBash` + `editLines`.