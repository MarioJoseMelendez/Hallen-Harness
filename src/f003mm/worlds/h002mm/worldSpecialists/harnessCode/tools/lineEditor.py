"""editLines tool: delete or replace a range of lines in one file."""

from __future__ import annotations

from pathlib import Path

from pydantic_ai import RunContext

from f003mm.utilities.workspace import resolve_inside

from .bashTools import BashDeps


def editLines(ctx: RunContext[BashDeps], file: str, start: int, end: int, text: str = "") -> dict[str, object]:
    """Replace lines start-end (inclusive) in file with the lines of text.

    file is relative to the working directory unless absolute. Empty text
    deletes the range. Returns file, start, end, the first 10 removed and
    added lines, and their full counts.
    """
    path = resolve_inside(ctx.deps.cwd, file)
    return applyEdit(path, start, end, text)


def applyEdit(path: Path, start: int, end: int, text: str = "") -> dict[str, object]:
    """Apply one line-range edit to path and return what changed, truncated to 10 lines each side."""
    if not path.exists():
        return {"file": path.name, "error": f"{path.name} does not exist; create it with runBash first"}
    content = path.read_bytes().decode("utf-8")
    lines = content.splitlines(keepends=True)
    if not 1 <= start <= end <= len(lines):
        return {"file": path.name, "error": f"lines must be between 1 and {len(lines)}, got {start}-{end}"}
    ending = "\r\n" if "\r\n" in content else "\n"
    removed = [line.rstrip("\r\n") for line in lines[start - 1 : end]]
    added = text.splitlines()
    result = "".join(lines[: start - 1] + [line + ending for line in added] + lines[end:])
    if not content.endswith(("\n", "\r")) and result.endswith(ending):
        result = result[: -len(ending)]
    path.write_bytes(result.encode("utf-8"))
    return {
        "file": path.name,
        "start": start,
        "end": end,
        "removed": removed[:10],
        "added": added[:10],
        "removed_count": len(removed),
        "added_count": len(added),
    }
