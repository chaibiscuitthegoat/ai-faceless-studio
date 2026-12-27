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
                world_reference TEXT,
                owner_id TEXT
            )
        """)
        columns = {row["name"] for row in db.execute("PRAGMA table_info(projects)").fetchall()}
        for column in ("character_reference", "world_reference", "owner_id"):
            if column not in columns:
                db.execute(f"ALTER TABLE projects ADD COLUMN {column} TEXT")

        db.execute("""
            CREATE TABLE IF NOT EXISTS assets (
                id TEXT PRIMARY KEY,
                project_id TEXT,
                name TEXT NOT NULL,
                asset_type TEXT NOT NULL,
                source_url TEXT NOT NULL,
                provider TEXT NOT NULL DEFAULT 'external',
                prompt TEXT NOT NULL DEFAULT '',
                created_at TEXT NOT NULL,
                metadata TEXT NOT NULL DEFAULT '{}',
                owner_id TEXT,
                FOREIGN KEY(project_id) REFERENCES projects(id) ON DELETE SET NULL
            )
        """)
        asset_columns = {row["name"] for row in db.execute("PRAGMA table_info(assets)").fetchall()}
        if "owner_id" not in asset_columns:
            db.execute("ALTER TABLE assets ADD COLUMN owner_id TEXT")
        db.execute("CREATE INDEX IF NOT EXISTS idx_assets_project_created ON assets(project_id, created_at DESC)")
        db.execute("CREATE INDEX IF NOT EXISTS idx_projects_owner_created ON projects(owner_id, created_at DESC)")
        db.execute("CREATE INDEX IF NOT EXISTS idx_assets_owner_created ON assets(owner_id, created_at DESC)")


def create_project(project_id: str, name: str, brief: str, created_at: str, owner_id: str | None = None) -> dict[str, Any]:
    with connect() as db:
        db.execute(
            "INSERT INTO projects (id, name, brief, created_at, owner_id) VALUES (?, ?, ?, ?, ?)",
            (project_id, name, brief, created_at, owner_id),
        )
        row = db.execute("SELECT * FROM projects WHERE id = ?", (project_id,)).fetchone()
    return dict(row)


def list_projects(owner_id: str | None = None) -> list[dict[str, Any]]:
    with connect() as db:
        if owner_id is None:
            rows = db.execute("SELECT * FROM projects WHERE owner_id IS NULL ORDER BY created_at DESC").fetchall()
        else:
            rows = db.execute("SELECT * FROM projects WHERE owner_id = ? ORDER BY created_at DESC", (owner_id,)).fetchall()
    return [dict(row) for row in rows]


def get_project(project_id: str, owner_id: str | None = None) -> dict[str, Any] | None:
    import json
    with connect() as db:
        if owner_id is None:
            row = db.execute("SELECT * FROM projects WHERE id = ? AND owner_id IS NULL", (project_id,)).fetchone()
        else:
            row = db.execute("SELECT * FROM projects WHERE id = ? AND owner_id = ?", (project_id, owner_id)).fetchone()
    if row is None:
        return None
    project = dict(row)
    for field in ("character_reference", "world_reference"):
        raw = project.get(field)
        project[field] = json.loads(raw) if raw else None
    return project


def save_project_reference(project_id: str, reference_kind: str, profile: dict[str, Any], owner_id: str | None = None) -> dict[str, Any] | None:
    import json
    if reference_kind not in ("character", "world"):
        raise ValueError("Unsupported reference kind")
    column = f"{reference_kind}_reference"
    with connect() as db:
        cursor = db.execute(f"UPDATE projects SET {column} = ? WHERE id = ? AND owner_id IS ?", (json.dumps(profile), project_id, owner_id))
        if cursor.rowcount == 0:
            return None
    return get_project(project_id, owner_id)


def create_asset(asset: dict[str, Any]) -> dict[str, Any]:
    import json
    with connect() as db:
        if asset.get("project_id"):
            project = db.execute("SELECT id FROM projects WHERE id = ? AND owner_id IS ?", (asset["project_id"], asset.get("owner_id"))).fetchone()
            if project is None:
                raise ValueError("Project not found")
        db.execute(
            """INSERT INTO assets (id, project_id, name, asset_type, source_url, provider, prompt, created_at, metadata, owner_id)
               VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)""",
            (
                asset["id"], asset.get("project_id"), asset["name"], asset["asset_type"],
                asset["source_url"], asset.get("provider", "external"), asset.get("prompt", ""),
                asset["created_at"], json.dumps(asset.get("metadata") or {}), asset.get("owner_id"),
            ),
        )
        row = db.execute("SELECT * FROM assets WHERE id = ?", (asset["id"],)).fetchone()
    result = dict(row)
    result["metadata"] = json.loads(result["metadata"])
    return result


def list_assets(project_id: str | None = None, owner_id: str | None = None) -> list[dict[str, Any]]:
    import json
    with connect() as db:
        if owner_id is None and project_id:
            rows = db.execute("SELECT * FROM assets WHERE project_id = ? AND owner_id IS NULL ORDER BY created_at DESC", (project_id,)).fetchall()
        elif owner_id is None:
            rows = db.execute("SELECT * FROM assets WHERE owner_id IS NULL ORDER BY created_at DESC").fetchall()
        elif project_id:
            rows = db.execute("SELECT * FROM assets WHERE project_id = ? AND owner_id = ? ORDER BY created_at DESC", (project_id, owner_id)).fetchall()
        else:
            rows = db.execute("SELECT * FROM assets WHERE owner_id = ? ORDER BY created_at DESC", (owner_id,)).fetchall()
    assets = []
    for row in rows:
        asset = dict(row)
        asset["metadata"] = json.loads(asset["metadata"])
        assets.append(asset)
    return assets


def get_asset(asset_id: str, owner_id: str | None = None) -> dict[str, Any] | None:
    import json
    with connect() as db:
        if owner_id is None:
            row = db.execute("SELECT * FROM assets WHERE id = ? AND owner_id IS NULL", (asset_id,)).fetchone()
        else:
            row = db.execute("SELECT * FROM assets WHERE id = ? AND owner_id = ?", (asset_id, owner_id)).fetchone()
    if row is None:
        return None
    asset = dict(row)
    asset["metadata"] = json.loads(asset["metadata"])
    return asset



def update_asset(asset_id: str, updates: dict[str, Any], owner_id: str | None = None) -> dict[str, Any] | None:
    import json
    values = {key: value for key, value in updates.items() if key in {'name', 'project_id'}}
    if not values:
        return get_asset(asset_id, owner_id)
    if 'name' in values:
        values['name'] = str(values['name']).strip()
        if not values['name']:
            raise ValueError('Asset name cannot be empty')
    with connect() as db:
        if 'project_id' in values and values['project_id']:
            project = db.execute('SELECT id FROM projects WHERE id = ? AND owner_id IS ?', (values['project_id'], owner_id)).fetchone()
            if project is None:
                raise ValueError('Project not found')
        assignments = ', '.join(f'{column} = ?' for column in values)
        db.execute(f'UPDATE assets SET {assignments} WHERE id = ? AND owner_id IS ?', (*values.values(), asset_id, owner_id))
    return get_asset(asset_id, owner_id)


def update_project(project_id: str, updates: dict[str, Any], owner_id: str) -> dict[str, Any] | None:
    values = {key: value for key, value in updates.items() if key in {"name", "brief"}}
    if not values:
        return get_project(project_id, owner_id)
    if "name" in values:
        values["name"] = str(values["name"]).strip()
        if not values["name"]:
            raise ValueError("Project name cannot be empty")
    if "brief" in values:
        values["brief"] = str(values["brief"]).strip()
        if len(values["brief"]) < 3:
            raise ValueError("Project brief must contain at least 3 characters")
    with connect() as db:
        assignments = ", ".join(f"{column} = ?" for column in values)
        cursor = db.execute(
            f"UPDATE projects SET {assignments} WHERE id = ? AND owner_id = ?",
            (*values.values(), project_id, owner_id),
        )
        if cursor.rowcount == 0:
            return None
    return get_project(project_id, owner_id)


def delete_project(project_id: str, owner_id: str) -> bool:
    with connect() as db:
        row = db.execute(
            "SELECT id FROM projects WHERE id = ? AND owner_id = ?",
            (project_id, owner_id),
        ).fetchone()
        if row is None:
            return False
        # Preserve the owner's assets; deleting a project only unassigns them.
        db.execute(
            "UPDATE assets SET project_id = NULL WHERE project_id = ? AND owner_id = ?",
            (project_id, owner_id),
        )
        db.execute(
            "DELETE FROM projects WHERE id = ? AND owner_id = ?",
            (project_id, owner_id),
        )
    return True


def delete_asset(asset_id: str, owner_id: str) -> dict[str, Any] | None:
    """Delete one owner's asset row and return its prior record."""
    import json
    with connect() as db:
        row = db.execute(
            "SELECT * FROM assets WHERE id = ? AND owner_id = ?",
            (asset_id, owner_id),
        ).fetchone()
        if row is None:
            return None
        asset = dict(row)
        asset["metadata"] = json.loads(asset["metadata"])
        db.execute(
            "DELETE FROM assets WHERE id = ? AND owner_id = ?",
            (asset_id, owner_id),
        )
    return asset
