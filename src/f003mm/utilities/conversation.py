"""Persist the current Hallen work context and chat messages."""

from __future__ import annotations

import sqlite3
from pathlib import Path


def _connection(workspace: Path) -> sqlite3.Connection:
    connection = sqlite3.connect(workspace / "conversation.db")
    connection.execute(
        "CREATE TABLE IF NOT EXISTS messages ("
        "position INTEGER PRIMARY KEY, type TEXT CHECK(type IN ('workContext', 'user', 'ai')), content TEXT)"
    )
    return connection


def add_message(workspace: Path, message_type: str, content: str) -> None:
    connection = _connection(workspace)
    try:
        with connection:
            connection.execute("INSERT INTO messages (type, content) VALUES (?, ?)", (message_type, content))
    finally:
        connection.close()


def save_work_context(workspace: Path, content: str) -> None:
    connection = _connection(workspace)
    try:
        with connection:
            connection.execute("DELETE FROM messages WHERE type = 'workContext'")
            connection.execute("INSERT INTO messages (type, content) VALUES ('workContext', ?)", (content,))
    finally:
        connection.close()


def load_messages(workspace: Path) -> list[tuple[str, str]]:
    connection = _connection(workspace)
    try:
        return connection.execute(
            "SELECT type, content FROM messages WHERE type IN ('user', 'ai') ORDER BY position"
        ).fetchall()
    finally:
        connection.close()


def load_work_context(workspace: Path) -> str:
    connection = _connection(workspace)
    try:
        row = connection.execute(
            "SELECT content FROM messages WHERE type = 'workContext' ORDER BY position DESC LIMIT 1"
        ).fetchone()
        return row[0] if row else ""
    finally:
        connection.close()
