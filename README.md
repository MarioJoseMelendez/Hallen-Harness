# Hallen Harness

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

## Run

```text
hallen                 # open the TUI
hallen --setup         # create data/config directories
hallen --init NAME PROMPT
```

Each session owns a workspace. Human-provided files are copied to its
`attached/` folder, while tools write inside its `work/` folder. Conversation
history and session metadata remain separate from tool outputs.

## Development

```bash
python -m pip install -e .
python -m py_compile src/f003mm/*.py src/tui/*.py
```

Tests are under `tests/`. The production repository does not contain the
benchmark suite or R&D reports.
