import os
import sqlite3
from pathlib import Path
from typing import Any

DB_PATH = Path(os.getenv("DATABASE_PATH", str(Path(__file__).resolve().parents[2] / "studio.db")))
DB_PATH.parent.mkdir(parents=True, exist_ok=True)


def connect() -> sqlite3.Connection:
    connection = sqlite3.connect(DB_PATH)
    connection.row_factory = sqlite3.Row
    return connection


def initialize() -> None:
    with connect() as db:
        db.execute("""
            CREATE TABLE IF NOT EXISTS projects (
                id TEXT PRIMARY KEY,
                name TEXT NOT NULL,
                brief TEXT NOT NULL,
                status TEXT NOT NULL DEFAULT 'draft',
                created_at TEXT NOT NULL,
                character_reference TEXT,
                world_reference TEXT
            )
        """)
        columns = {row["name"] for row in db.execute("PRAGMA table_info(projects)").fetchall()}
        for column in ("character_reference", "world_reference"):
            if column not in columns:
                db.execute(f"ALTER TABLE projects ADD COLUMN {column} TEXT")


def create_project(project_id: str, name: str, brief: str, created_at: str) -> dict[str, Any]:
    with connect() as db:
        db.execute(
            "INSERT INTO projects (id, name, brief, created_at) VALUES (?, ?, ?, ?)",
            (project_id, name, brief, created_at),
        )
        row = db.execute("SELECT * FROM projects WHERE id = ?", (project_id,)).fetchone()
    return dict(row)


def list_projects() -> list[dict[str, Any]]:
    with connect() as db:
        rows = db.execute("SELECT * FROM projects ORDER BY created_at DESC").fetchall()
    return [dict(row) for row in rows]


def get_project(project_id: str) -> dict[str, Any] | None:
    import json
    with connect() as db:
        row = db.execute("SELECT * FROM projects WHERE id = ?", (project_id,)).fetchone()
    if row is None:
        return None
    project = dict(row)
    for field in ("character_reference", "world_reference"):
        raw = project.get(field)
        project[field] = json.loads(raw) if raw else None
    return project


def save_project_reference(project_id: str, reference_kind: str, profile: dict[str, Any]) -> dict[str, Any] | None:
    import json
    if reference_kind not in ("character", "world"):
        raise ValueError("Unsupported reference kind")
    column = f"{reference_kind}_reference"
    with connect() as db:
        cursor = db.execute(f"UPDATE projects SET {column} = ? WHERE id = ?", (json.dumps(profile), project_id))
        if cursor.rowcount == 0:
            return None
    return get_project(project_id)
