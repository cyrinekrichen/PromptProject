"""SQLite storage for chat sessions (built-in sqlite3, file sessions.db next to the code)."""

import json
import sqlite3
from datetime import datetime
from pathlib import Path

DB_PATH = Path(__file__).with_name("sessions.db")

SCHEMA = """
CREATE TABLE IF NOT EXISTS sessions (
    id          INTEGER PRIMARY KEY AUTOINCREMENT,
    title       TEXT NOT NULL,
    created_at  TEXT NOT NULL,
    updated_at  TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS messages (
    id          INTEGER PRIMARY KEY AUTOINCREMENT,
    session_id  INTEGER NOT NULL REFERENCES sessions(id) ON DELETE CASCADE,
    role        TEXT NOT NULL,          -- user / assistant / tool
    content     TEXT NOT NULL DEFAULT '',
    tool_calls  TEXT,                   -- JSON list, only for assistant messages that call tools
    tool_name   TEXT,                   -- only for tool results
    created_at  TEXT NOT NULL
);
-- Which WhatsApp number owns a session (sessions from the terminal app have no row).
CREATE TABLE IF NOT EXISTS whatsapp_sessions (
    session_id  INTEGER PRIMARY KEY REFERENCES sessions(id) ON DELETE CASCADE,
    phone       TEXT NOT NULL
);
-- Web pages blocked or flagged by the prompt injection defense (never the page text).
CREATE TABLE IF NOT EXISTS injection_log (
    id          INTEGER PRIMARY KEY AUTOINCREMENT,
    created_at  TEXT NOT NULL,
    url         TEXT NOT NULL,
    risk        TEXT NOT NULL,          -- low / medium / high
    action      TEXT NOT NULL,          -- blocked / neutralized / hidden_stripped / dropped_result
    reasons     TEXT NOT NULL,          -- JSON list of pattern names
    source      TEXT NOT NULL           -- fetch_page / web_search
);
"""


def _now():
    return datetime.now().isoformat(timespec="seconds")


def _connect():
    # A fresh connection per call keeps this safe to use from the UI's worker thread.
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    conn.executescript(SCHEMA)
    return conn


def make_title(text, max_len=40):
    """Build a session title from the first user message (no model call)."""
    first_line = text.strip().splitlines()[0] if text.strip() else "New session"
    title = " ".join(first_line.split())
    return title if len(title) <= max_len else title[: max_len - 1] + "…"


def create_session(title):
    with _connect() as conn:
        now = _now()
        cur = conn.execute(
            "INSERT INTO sessions (title, created_at, updated_at) VALUES (?, ?, ?)",
            (title, now, now),
        )
        return cur.lastrowid


def list_sessions():
    """All sessions, most recently used first."""
    with _connect() as conn:
        rows = conn.execute(
            "SELECT * FROM sessions ORDER BY updated_at DESC, id DESC"
        ).fetchall()
        return [dict(r) for r in rows]


def load_messages(session_id):
    """All messages of a session in order, with tool_calls decoded from JSON."""
    with _connect() as conn:
        rows = conn.execute(
            "SELECT * FROM messages WHERE session_id = ? ORDER BY id", (session_id,)
        ).fetchall()
    messages = []
    for r in rows:
        m = dict(r)
        m["tool_calls"] = json.loads(m["tool_calls"]) if m["tool_calls"] else None
        messages.append(m)
    return messages


def add_message(session_id, role, content, tool_calls=None, tool_name=None):
    with _connect() as conn:
        now = _now()
        conn.execute(
            "INSERT INTO messages (session_id, role, content, tool_calls, tool_name, created_at)"
            " VALUES (?, ?, ?, ?, ?, ?)",
            (session_id, role, content or "",
             json.dumps(tool_calls) if tool_calls else None, tool_name, now),
        )
        conn.execute("UPDATE sessions SET updated_at = ? WHERE id = ?", (now, session_id))


def rename_session(session_id, title):
    with _connect() as conn:
        conn.execute("UPDATE sessions SET title = ? WHERE id = ?", (title, session_id))


def delete_session(session_id):
    """Delete a session and all its messages."""
    with _connect() as conn:
        # SQLite doesn't enforce ON DELETE CASCADE unless foreign keys are enabled,
        # so remove the messages explicitly.
        conn.execute("DELETE FROM messages WHERE session_id = ?", (session_id,))
        conn.execute("DELETE FROM whatsapp_sessions WHERE session_id = ?", (session_id,))
        conn.execute("DELETE FROM sessions WHERE id = ?", (session_id,))


def get_session(session_id):
    """One session as a dict, or None if it doesn't exist."""
    with _connect() as conn:
        row = conn.execute("SELECT * FROM sessions WHERE id = ?", (session_id,)).fetchone()
        return dict(row) if row else None


# ---------- prompt injection log ----------

def log_injection(url, risk, action, reasons, source):
    """Record a blocked/flagged page. Only metadata: never page content or secrets."""
    with _connect() as conn:
        conn.execute(
            "INSERT INTO injection_log (created_at, url, risk, action, reasons, source)"
            " VALUES (?, ?, ?, ?, ?, ?)",
            (_now(), str(url)[:500], risk, action, json.dumps(list(reasons)), source),
        )


def list_injection_log(limit=50):
    """Most recent injection log entries, newest first."""
    with _connect() as conn:
        rows = conn.execute(
            "SELECT * FROM injection_log ORDER BY id DESC LIMIT ?", (limit,)
        ).fetchall()
        return [dict(r) for r in rows]


# ---------- WhatsApp ownership ----------

def link_whatsapp_session(session_id, phone):
    """Mark a session as belonging to a WhatsApp number."""
    with _connect() as conn:
        conn.execute(
            "INSERT OR REPLACE INTO whatsapp_sessions (session_id, phone) VALUES (?, ?)",
            (session_id, phone),
        )


def list_whatsapp_sessions(phone, limit=10):
    """Sessions owned by a WhatsApp number, most recently used first."""
    with _connect() as conn:
        rows = conn.execute(
            "SELECT s.* FROM sessions s JOIN whatsapp_sessions w ON w.session_id = s.id"
            " WHERE w.phone = ? ORDER BY s.updated_at DESC, s.id DESC LIMIT ?",
            (phone, limit),
        ).fetchall()
        return [dict(r) for r in rows]


def whatsapp_session_owner(session_id):
    """Phone number that owns a session, or None."""
    with _connect() as conn:
        row = conn.execute(
            "SELECT phone FROM whatsapp_sessions WHERE session_id = ?", (session_id,)
        ).fetchone()
        return row["phone"] if row else None
