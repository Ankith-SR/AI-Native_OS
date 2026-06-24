"""
Minimal persistent memory: a key-value store for facts, plus a log of every
action ever executed. No embeddings, no vector DB. v0 doesn't need semantic
search yet — add it later if recall-by-meaning turns out to matter.
"""

import sqlite3
import time
from pathlib import Path
from typing import Optional

DB_PATH = Path(__file__).resolve().parent.parent / "data" / "memory.db"


class Memory:
    def __init__(self, db_path: Path = DB_PATH):
        db_path.parent.mkdir(parents=True, exist_ok=True)
        self.conn = sqlite3.connect(db_path)
        self._init_schema()

    def _init_schema(self):
        self.conn.execute("""
            CREATE TABLE IF NOT EXISTS facts (
                key TEXT PRIMARY KEY,
                value TEXT NOT NULL,
                updated_at REAL NOT NULL
            )
        """)
        self.conn.execute("""
            CREATE TABLE IF NOT EXISTS action_log (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                timestamp REAL NOT NULL,
                user_intent TEXT NOT NULL,
                action_type TEXT NOT NULL,
                action_json TEXT NOT NULL,
                success INTEGER NOT NULL,
                message TEXT NOT NULL
            )
        """)
        self.conn.commit()

    def remember(self, key: str, value: str):
        self.conn.execute(
            "INSERT INTO facts (key, value, updated_at) VALUES (?, ?, ?) "
            "ON CONFLICT(key) DO UPDATE SET value=excluded.value, updated_at=excluded.updated_at",
            (key, value, time.time()),
        )
        self.conn.commit()

    def recall(self, key: str) -> Optional[str]:
        row = self.conn.execute("SELECT value FROM facts WHERE key = ?", (key,)).fetchone()
        return row[0] if row else None

    def log_action(self, user_intent: str, action_type: str, action_json: str, success: bool, message: str):
        self.conn.execute(
            "INSERT INTO action_log (timestamp, user_intent, action_type, action_json, success, message) "
            "VALUES (?, ?, ?, ?, ?, ?)",
            (time.time(), user_intent, action_type, action_json, int(success), message),
        )
        self.conn.commit()

    def recent_history(self, limit: int = 10):
        return self.conn.execute(
            "SELECT timestamp, user_intent, action_type, success, message "
            "FROM action_log ORDER BY id DESC LIMIT ?",
            (limit,),
        ).fetchall()