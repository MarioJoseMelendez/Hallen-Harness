"""Persistent Hallen sessions and their workspaces."""

from __future__ import annotations

import json
import os
import random
import shutil
import sqlite3
import subprocess
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path

from f003mm.utilities.paths import DATA_ROOT

APP_ROOT = DATA_ROOT
WORK_ROOT = APP_ROOT / "sessions"
REGISTRY_DB = APP_ROOT / "sessions.db"
LEGACY_WORK_ROOT = Path(__file__).resolve().parents[1] / "f003mm" / "work"


@dataclass
class Session:
    id: str
    name: str
    workspace: Path
    attached: Path
    provider_id: str | None = None
    workdir: Path | None = None
    created_at: str | None = None

    @property
    def work_root(self) -> Path:
        """The selected folder where tools operate.

        A missing value is the session root.  It must never recreate the old
        ``session/work`` default after a legacy row or a manually constructed
        Session is loaded.
        """
        return self.workdir or self.workspace


def session_display_names(sessions: list[Session]) -> dict[str, str]:
    """Give duplicate session names a visible ``(2)``, ``(3)`` suffix."""
    counts: dict[str, int] = {}
    labels: dict[str, str] = {}
    # The original session keeps the base name.  The TUI list itself is sorted
    # by updated_at, so use creation time here instead of the display order.
    for session in sorted(sessions, key=lambda item: (item.created_at or "", item.id)):
        name = session.name or "session"
        key = name.casefold()
        counts[key] = counts.get(key, 0) + 1
        labels[session.id] = name if counts[key] == 1 else f"{name} ({counts[key]})"
    return labels


def _now() -> str:
    return datetime.now(timezone.utc).isoformat()


def _merge_directory(source: Path, destination: Path) -> None:
    destination.mkdir(parents=True, exist_ok=True)
    for child in list(source.iterdir()):
        target = destination / child.name
        if target.exists() and child.is_dir() and target.is_dir():
            _merge_directory(child, target)
            child.rmdir()
        elif not target.exists():
            shutil.move(str(child), str(target))


def _ensure_attached_alias(session_dir: Path, workdir: Path) -> Path:
    """Keep attached in the session; tools expose it virtually in workdir."""
    attached = session_dir / "attached"
    attached.mkdir(parents=True, exist_ok=True)
    workdir.mkdir(parents=True, exist_ok=True)
    if workdir.resolve() == session_dir.resolve():
        return attached

    alias = workdir / "attached"
    if alias.exists() or alias.is_symlink():
        try:
            if alias.resolve() == attached.resolve():
                return attached
        except FileNotFoundError:
            pass
        if alias.is_dir() and not alias.is_symlink():
            # Migrate the physical folder created by the previous implementation.
            _merge_directory(alias, attached)
            shutil.rmtree(alias)
        elif alias.is_symlink() or alias.is_file():
            alias.unlink()
    try:
        alias.symlink_to(attached, target_is_directory=True)
    except OSError:
        linked = False
        if os.name == "nt":
            result = subprocess.run(
                ["cmd", "/c", "mklink", "/J", str(alias), str(attached)],
                capture_output=True,
                text=True,
            )
            linked = result.returncode == 0
        if not linked:
            # A synchronized directory keeps the same virtual layout when the
            # OS refuses symlinks/junctions (common on locked-down Windows).
            alias.mkdir(parents=True, exist_ok=True)
            shutil.copytree(attached, alias, dirs_exist_ok=True)
    return attached


def _merge_into_work(session_dir: Path) -> Path:
    """Flatten the legacy session/work folder into the session root."""
    legacy_work = session_dir / "work"
    if legacy_work.is_dir():
        for child in list(legacy_work.iterdir()):
            if child.name == "attached":
                continue
            destination = session_dir / child.name
            if destination.exists():
                if child.is_dir() and destination.is_dir():
                    _merge_directory(child, destination)
                    child.rmdir()
                continue
            shutil.move(str(child), str(destination))
        alias = legacy_work / "attached"
        if alias.is_symlink() or alias.is_file():
            alias.unlink()
        if legacy_work.exists() and not any(legacy_work.iterdir()):
            legacy_work.rmdir()
    _ensure_attached_alias(session_dir, session_dir)
    return session_dir


def _connection() -> sqlite3.Connection:
    APP_ROOT.mkdir(parents=True, exist_ok=True)
    connection = sqlite3.connect(REGISTRY_DB)
    connection.row_factory = sqlite3.Row
    connection.execute(
        "CREATE TABLE IF NOT EXISTS sessions ("
        "id TEXT PRIMARY KEY, name TEXT NOT NULL, provider_id TEXT, "
        "workspace TEXT NOT NULL, workdir TEXT, created_at TEXT NOT NULL, updated_at TEXT NOT NULL)"
    )
    columns = {row[1] for row in connection.execute("PRAGMA table_info(sessions)")}
    if "workdir" not in columns:
        connection.execute("ALTER TABLE sessions ADD COLUMN workdir TEXT")
    legacy_rows = connection.execute("SELECT workspace, workdir FROM sessions").fetchall()
    for row in legacy_rows:
        session_dir = Path(row[0])
        stored_workdir = Path(row[1]) if row[1] else None
        old_workdir = stored_workdir is None or stored_workdir == session_dir or stored_workdir == session_dir / "work"
        if session_dir.is_dir() and old_workdir:
            workdir = _merge_into_work(session_dir)
            connection.execute(
                "UPDATE sessions SET workdir = ? WHERE workspace = ?",
                (str(workdir), str(session_dir)),
            )
    connection.commit()
    return connection


def _migrate_legacy() -> None:
    """Copy old in-repository sessions into the user data directory."""
    if not LEGACY_WORK_ROOT.is_dir():
        return
    try:
        records = json.loads((LEGACY_WORK_ROOT / "sessions.json").read_text(encoding="utf-8"))
    except (OSError, ValueError):
        records = []
    if not isinstance(records, list):
        records = []

    connection = _connection()
    try:
        for record in records:
            if not isinstance(record, dict) or not record.get("id") or not record.get("name"):
                continue
            session_id = str(record["id"])
            source = LEGACY_WORK_ROOT / session_id
            destination = WORK_ROOT / session_id
            if not source.is_dir():
                continue
            if not destination.exists():
                WORK_ROOT.mkdir(parents=True, exist_ok=True)
                shutil.copytree(source, destination)
            workdir = _merge_into_work(destination)
            timestamp = _now()
            connection.execute(
                "INSERT OR IGNORE INTO sessions "
                "(id, name, provider_id, workspace, workdir, created_at, updated_at) "
                "VALUES (?, ?, ?, ?, ?, ?, ?)",
                (session_id, str(record["name"]), record.get("provider_id"), str(destination), str(workdir), timestamp, timestamp),
            )
        connection.commit()
    finally:
        connection.close()


def _build(row: sqlite3.Row) -> Session:
    workspace = Path(row["workspace"])
    stored_workdir = Path(row["workdir"]) if row["workdir"] else workspace
    workdir = workspace if stored_workdir == workspace / "work" else stored_workdir
    attached = _ensure_attached_alias(workspace, workdir)
    return Session(
        row["id"],
        row["name"],
        workspace,
        attached,
        row["provider_id"],
        workdir,
        row["created_at"],
    )


def count_files(folder: Path) -> int:
    if not folder.is_dir():
        return 0
    return sum(1 for path in folder.rglob("*") if path.is_file())


def create_session(
    name: str,
    root: Path | None = None,
    provider_id: str | None = None,
    workdir: Path | None = None,
) -> Session:
    """Create a session record and choose an independent tools workspace."""
    _migrate_legacy()
    root = (root or WORK_ROOT).expanduser().resolve()
    root.mkdir(parents=True, exist_ok=True)
    requested_workdir = workdir.expanduser().resolve() if workdir is not None else None
    connection = _connection()
    try:
        taken = {row[0] for row in connection.execute("SELECT id FROM sessions")}
        while True:
            session_id = f"hallen-id{random.randint(0, 999999):06d}"
            if session_id not in taken and not (root / session_id).exists():
                break
        workspace = root / session_id
        workspace.mkdir(parents=True)
        work_root = requested_workdir or workspace
        work_root.mkdir(parents=True, exist_ok=True)
        attached = _ensure_attached_alias(workspace, work_root)
        timestamp = _now()
        connection.execute(
            "INSERT INTO sessions (id, name, provider_id, workspace, workdir, created_at, updated_at) "
            "VALUES (?, ?, ?, ?, ?, ?, ?)",
            (session_id, name.strip(), provider_id, str(workspace), str(work_root), timestamp, timestamp),
        )
        connection.commit()
        return Session(session_id, name.strip(), workspace, attached, provider_id, work_root, timestamp)
    finally:
        connection.close()


def list_sessions(root: Path | None = None) -> list[Session]:
    _migrate_legacy()
    connection = _connection()
    try:
        rows = connection.execute("SELECT * FROM sessions ORDER BY updated_at DESC").fetchall()
    finally:
        connection.close()
    return [_build(row) for row in rows if Path(row["workspace"]).is_dir()]


def attach_file(session: Session, source: str | Path) -> Path:
    src = Path(source).expanduser()
    if not src.is_file():
        raise ValueError(f"not a file: {source}")
    session.attached.mkdir(parents=True, exist_ok=True)
    dest = session.attached / src.name
    shutil.copy2(src, dest)
    return dest
