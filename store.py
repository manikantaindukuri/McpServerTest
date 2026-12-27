"""The shared core: every rule about employees and notes lives here.

website.py (for people) and mcp_server.py (for AI agents) both call these
functions, so both doors lead to the same room.
"""

import os
import sqlite3
from contextlib import closing
from pathlib import Path

DB_PATH = Path(os.environ.get("DESK_DB", Path(__file__).parent / "data" / "desk.db"))

SCHEMA = """
CREATE TABLE IF NOT EXISTS users (
    id INTEGER PRIMARY KEY,
    username TEXT NOT NULL UNIQUE COLLATE NOCASE,
    password_hash TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS employees (
    id INTEGER PRIMARY KEY,
    name TEXT NOT NULL,
    email TEXT NOT NULL UNIQUE COLLATE NOCASE,
    role TEXT NOT NULL,
    created_at TEXT NOT NULL DEFAULT (datetime('now'))
);
CREATE TABLE IF NOT EXISTS notes (
    id INTEGER PRIMARY KEY,
    employee_id INTEGER NOT NULL REFERENCES employees(id),
    body TEXT NOT NULL,
    done INTEGER NOT NULL DEFAULT 0,
    created_at TEXT NOT NULL DEFAULT (datetime('now'))
);
CREATE TABLE IF NOT EXISTS activity (
    id INTEGER PRIMARY KEY,
    source TEXT NOT NULL,      -- 'website' or 'mcp'
    actor TEXT NOT NULL,       -- the signed-in user, or the MCP tool's name
    summary TEXT NOT NULL,
    created_at TEXT NOT NULL DEFAULT (datetime('now'))
);
"""


class DeskError(Exception):
    """A problem worth explaining to whoever asked, person or agent."""


def connect():
    DB_PATH.parent.mkdir(parents=True, exist_ok=True)
    db = sqlite3.connect(DB_PATH, timeout=10)
    db.row_factory = sqlite3.Row
    db.execute("PRAGMA foreign_keys = ON")
    db.executescript(SCHEMA)
    return closing(db)


def _required(value, label):
    value = (value or "").strip()
    if not value:
        raise DeskError(f"{label} is required.")
    return value


def _log(db, source, actor, summary):
    db.execute(
        "INSERT INTO activity (source, actor, summary) VALUES (?, ?, ?)",
        (source, actor, summary),
    )


# ---------- employees ----------

def list_employees(search=""):
    like = f"%{search.strip()}%"
    with connect() as db:
        rows = db.execute(
            """SELECT e.id, e.name, e.email, e.role,
                      COUNT(n.id) AS notes,
                      COALESCE(SUM(n.done = 0), 0) AS open_notes
               FROM employees e LEFT JOIN notes n ON n.employee_id = e.id
               WHERE e.name LIKE ? OR e.email LIKE ? OR e.role LIKE ?
               GROUP BY e.id ORDER BY e.name COLLATE NOCASE""",
            (like, like, like),
        ).fetchall()
    return [dict(r) for r in rows]


def get_employee(employee_id):
    with connect() as db:
        row = db.execute(
            "SELECT id, name, email, role, created_at FROM employees WHERE id = ?",
            (employee_id,),
        ).fetchone()
        if row is None:
            raise DeskError(f"There is no employee with id {employee_id}.")
        notes = db.execute(
            "SELECT id, body, done, created_at FROM notes WHERE employee_id = ? ORDER BY done, id",
            (employee_id,),
        ).fetchall()
    return {**dict(row), "notes": [{**dict(n), "done": bool(n["done"])} for n in notes]}


def add_employee(name, email, role, *, source, actor):
    name = _required(name, "Name")
    email = _required(email, "Email")
    role = _required(role, "Role")
    if "@" not in email:
        raise DeskError(f"'{email}' is not an email address.")
    with connect() as db, db:
        try:
            employee_id = db.execute(
                "INSERT INTO employees (name, email, role) VALUES (?, ?, ?)",
                (name, email, role),
            ).lastrowid
        except sqlite3.IntegrityError:
            raise DeskError(f"An employee with the email {email} already exists.") from None
        _log(db, source, actor, f"Added employee {name} ({role})")
    return get_employee(employee_id)


# ---------- notes ----------

def add_note(employee_id, body, *, source, actor):
    body = _required(body, "Note text")
    employee = get_employee(employee_id)
    with connect() as db, db:
        note_id = db.execute(
            "INSERT INTO notes (employee_id, body) VALUES (?, ?)", (employee_id, body)
        ).lastrowid
        _log(db, source, actor, f"Assigned a note to {employee['name']}: {body}")
    return {"id": note_id, "employee_id": employee_id, "employee": employee["name"],
            "body": body, "done": False}


def set_note_done(note_id, done, *, source, actor):
    with connect() as db, db:
        row = db.execute(
            """SELECT n.employee_id, n.body, e.name FROM notes n
               JOIN employees e ON e.id = n.employee_id WHERE n.id = ?""",
            (note_id,),
        ).fetchone()
        if row is None:
            raise DeskError(f"There is no note with id {note_id}.")
        db.execute("UPDATE notes SET done = ? WHERE id = ?", (int(done), note_id))
        verb = "Finished" if done else "Reopened"
        _log(db, source, actor, f"{verb} a note for {row['name']}: {row['body']}")
    return {"id": note_id, "employee_id": row["employee_id"], "employee": row["name"],
            "body": row["body"], "done": bool(done)}


# ---------- activity ----------

def list_activity(limit=100):
    with connect() as db:
        rows = db.execute(
            "SELECT * FROM activity ORDER BY id DESC LIMIT ?", (limit,)
        ).fetchall()
    return [dict(r) for r in rows]


def latest_activity_id():
    with connect() as db:
        return db.execute("SELECT COALESCE(MAX(id), 0) FROM activity").fetchone()[0]


# ---------- website users (not exposed over MCP) ----------

def create_user(username, password_hash):
    username = _required(username, "Username")
    with connect() as db, db:
        try:
            db.execute(
                "INSERT INTO users (username, password_hash) VALUES (?, ?)",
                (username, password_hash),
            )
        except sqlite3.IntegrityError:
            raise DeskError("That username is taken.") from None
    return find_user(username)


def find_user(username):
    with connect() as db:
        row = db.execute(
            "SELECT * FROM users WHERE username = ?", ((username or "").strip(),)
        ).fetchone()
    return dict(row) if row else None
