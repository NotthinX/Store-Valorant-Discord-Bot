"""
storage.py
----------
Encrypted-at-rest storage for each Discord user's Riot session.
We NEVER store the raw password — only the session cookies/tokens
produced after a successful login, encrypted with a key that lives
only in your .env file (ENCRYPTION_KEY).

Uses a simple SQLite file (bot_data.db). Swap for Postgres later if
you outgrow it — the interface below is the only thing that would
need to change.
"""

import json
import os
import sqlite3
from contextlib import contextmanager

from cryptography.fernet import Fernet

DB_PATH = os.getenv("DB_PATH", "bot_data.db")
_fernet: Fernet | None = None


def init(encryption_key: str) -> None:
    """Call once at startup with ENCRYPTION_KEY from your .env."""
    global _fernet
    _fernet = Fernet(encryption_key.encode())
    with _connect() as conn:
        conn.execute(
            """
            CREATE TABLE IF NOT EXISTS sessions (
                discord_id TEXT PRIMARY KEY,
                riot_name  TEXT,
                encrypted_blob TEXT NOT NULL,
                notify_channel_id TEXT
            )
            """
        )
        conn.commit()


@contextmanager
def _connect():
    conn = sqlite3.connect(DB_PATH)
    try:
        yield conn
    finally:
        conn.close()


def save_session(discord_id: int, session_dict: dict, riot_name: str = "") -> None:
    blob = _fernet.encrypt(json.dumps(session_dict).encode()).decode()
    with _connect() as conn:
        conn.execute(
            """
            INSERT INTO sessions (discord_id, riot_name, encrypted_blob)
            VALUES (?, ?, ?)
            ON CONFLICT(discord_id) DO UPDATE SET
                riot_name = excluded.riot_name,
                encrypted_blob = excluded.encrypted_blob
            """,
            (str(discord_id), riot_name, blob),
        )
        conn.commit()


def load_session(discord_id: int) -> dict | None:
    with _connect() as conn:
        row = conn.execute(
            "SELECT encrypted_blob FROM sessions WHERE discord_id = ?",
            (str(discord_id),),
        ).fetchone()
    if not row:
        return None
    decrypted = _fernet.decrypt(row[0].encode())
    return json.loads(decrypted)


def delete_session(discord_id: int) -> None:
    with _connect() as conn:
        conn.execute("DELETE FROM sessions WHERE discord_id = ?", (str(discord_id),))
        conn.commit()


def set_notify_channel(discord_id: int, channel_id: int) -> None:
    with _connect() as conn:
        conn.execute(
            "UPDATE sessions SET notify_channel_id = ? WHERE discord_id = ?",
            (str(channel_id), str(discord_id)),
        )
        conn.commit()


def all_users_with_sessions() -> list[int]:
    with _connect() as conn:
        rows = conn.execute("SELECT discord_id FROM sessions").fetchall()
    return [int(r[0]) for r in rows]


def get_notify_channel(discord_id: int) -> int | None:
    with _connect() as conn:
        row = conn.execute(
            "SELECT notify_channel_id FROM sessions WHERE discord_id = ?",
            (str(discord_id),),
        ).fetchone()
    if row and row[0]:
        return int(row[0])
    return None
