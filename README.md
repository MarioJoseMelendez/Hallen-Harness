<div align="center">

<img src="docs/assets/falen-logo.svg" alt="Hallen" width="96" />

<h1>Hallen</h1>

<p><strong>Make science for everyone</strong></p>

<p>
  <img alt="Python 3.11+" src="https://img.shields.io/badge/python-3.11%2B-FF80AA?style=flat-square&logo=python&logoColor=white" />
  <img alt="PydanticAI 2.80" src="https://img.shields.io/badge/PydanticAI-2.80.0-E92063?style=flat-square" />
  <img alt="Status production" src="https://img.shields.io/badge/status-production-0a0a0a?style=flat-square" />
  <img alt="Repository private" src="https://img.shields.io/badge/repository-private-0a0a0a?style=flat-square" />
</p>

</div>

---

Hallen is a scientific agent and terminal UI. It gives one root agent a
workspace-scoped set of tools, persistent sessions and an optional specialist
for focused evidence work.

This repository is the production distribution. Research benchmarks and R&D
reports remain in the development repository and are intentionally not included
here.

## Install for users

Windows PowerShell:

```powershell
python -m pip install "git+https://github.com/MarioJoseMelendez/Hallen-Harness.git"; hallen --setup; hallen
```

macOS/Linux:

```bash
python3 -m pip install "git+https://github.com/MarioJoseMelendez/Hallen-Harness.git" && hallen --setup && hallen
```

`hallen --setup` creates the platform-native data and configuration folders.
Sessions are stored under the user's data directory, not in the repository:

- Windows: `%LOCALAPPDATA%\\F003MM\\Hallen`
- macOS: `~/Library/Application Support/F003MM/Hallen`
- Linux: `${XDG_DATA_HOME:-~/.local/share}/F003MM/Hallen`

Provider keys are stored with the operating-system credential store when
available. The TUI also supports provider and model configuration in Settings.

Release settings are available in the TUI under Settings: the GitHub repository,
private-release token, Tavily key, and OpenAlex email are saved locally (secrets
use the operating system credential store). Legacy environment variables and a
source-checkout `.env` remain supported, but are disabled by default. Use
`--env true` explicitly when a command should read them:

```text
hallen --env true --check-updates
hallen --env true --update
hallen --env true run
```

Without `--env true`, Settings is the source of truth and the token is never
stored in the repository.

## Run

```text
hallen                 # open the TUI
hallen --setup         # create data/config directories
hallen --init NAME PROMPT
```

Each session owns a conversation data root. Human-provided files stay in its
session-owned `attached/` folder. By default tools write in the session root;
when the user selects a custom folder, that folder becomes the tools root and
`attached/` is exposed there as a virtual alias. Tools cannot navigate above
the selected root, while normal work inside it remains unrestricted.

On Windows, shell commands currently run synchronously with a 120-second
timeout because asynchronous subprocess creation can hang in some supported
console/Python combinations. This is tracked in the tool's `TODO`; Linux and
macOS use the asynchronous path.

## Development

```bash
python -m pip install -e .
python -m py_compile src/f003mm/*.py src/tui/*.py
```

Tests are under `tests/`. The production repository does not contain the
benchmark suite or R&D reports.
