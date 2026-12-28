import os
import sqlite3
from datetime import datetime, timedelta, timezone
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
                folder_id TEXT,
                tags TEXT NOT NULL DEFAULT '[]',
                is_favorite INTEGER NOT NULL DEFAULT 0,
                FOREIGN KEY(project_id) REFERENCES projects(id) ON DELETE SET NULL
            )
        """)
        asset_columns = {row["name"] for row in db.execute("PRAGMA table_info(assets)").fetchall()}
        if "owner_id" not in asset_columns:
            db.execute("ALTER TABLE assets ADD COLUMN owner_id TEXT")
        if "folder_id" not in asset_columns:
            db.execute("ALTER TABLE assets ADD COLUMN folder_id TEXT")
        if "tags" not in asset_columns:
            db.execute("ALTER TABLE assets ADD COLUMN tags TEXT NOT NULL DEFAULT '[]'")
        if "is_favorite" not in asset_columns:
            db.execute("ALTER TABLE assets ADD COLUMN is_favorite INTEGER NOT NULL DEFAULT 0")
        db.execute("""
            CREATE TABLE IF NOT EXISTS asset_folders (
                id TEXT PRIMARY KEY,
                owner_id TEXT NOT NULL,
                name TEXT NOT NULL,
                created_at TEXT NOT NULL,
                UNIQUE(owner_id, name)
            )
        """)
        db.execute("CREATE INDEX IF NOT EXISTS idx_folders_owner_name ON asset_folders(owner_id, name)")
        db.execute("CREATE UNIQUE INDEX IF NOT EXISTS idx_asset_folders_owner_lower_name ON asset_folders(owner_id, lower(name))")
        db.execute("CREATE INDEX IF NOT EXISTS idx_assets_folder_owner ON assets(owner_id, folder_id)")
        db.execute("CREATE INDEX IF NOT EXISTS idx_assets_project_created ON assets(project_id, created_at DESC)")
        db.execute("CREATE INDEX IF NOT EXISTS idx_projects_owner_created ON projects(owner_id, created_at DESC)")
        db.execute("CREATE INDEX IF NOT EXISTS idx_assets_owner_created ON assets(owner_id, created_at DESC)")
        db.execute("""
            CREATE TABLE IF NOT EXISTS production_boards (
                project_id TEXT PRIMARY KEY,
                owner_id TEXT NOT NULL,
                title TEXT NOT NULL,
                status TEXT NOT NULL DEFAULT 'planning',
                items TEXT NOT NULL DEFAULT '[]',
                notes TEXT NOT NULL DEFAULT '',
                updated_at TEXT NOT NULL,
                FOREIGN KEY(project_id) REFERENCES projects(id) ON DELETE CASCADE
            )
        """)
        db.execute("CREATE INDEX IF NOT EXISTS idx_production_boards_owner_updated ON production_boards(owner_id, updated_at DESC)")
        db.execute("""CREATE TABLE IF NOT EXISTS auto_studio_jobs (
            id TEXT PRIMARY KEY, owner_id TEXT NOT NULL, prompt TEXT NOT NULL,
            style TEXT NOT NULL, output_format TEXT NOT NULL, status TEXT NOT NULL DEFAULT 'queued',
            stage TEXT NOT NULL DEFAULT 'queued', progress INTEGER NOT NULL DEFAULT 0,
            message TEXT NOT NULL DEFAULT 'Waiting to start.', details TEXT NOT NULL DEFAULT '{}',
            created_at TEXT NOT NULL, updated_at TEXT NOT NULL,
            attempt_count INTEGER NOT NULL DEFAULT 0, worker_id TEXT,
            lease_expires_at TEXT
        )""")
        columns = {row["name"] for row in db.execute("PRAGMA table_info(auto_studio_jobs)").fetchall()}
        for name, declaration in (("attempt_count", "INTEGER NOT NULL DEFAULT 0"), ("worker_id", "TEXT"), ("lease_expires_at", "TEXT")):
            if name not in columns:
                db.execute(f"ALTER TABLE auto_studio_jobs ADD COLUMN {name} {declaration}")
        db.execute("CREATE INDEX IF NOT EXISTS idx_auto_jobs_owner_created ON auto_studio_jobs(owner_id, created_at DESC)")
        db.execute("CREATE INDEX IF NOT EXISTS idx_auto_jobs_queue ON auto_studio_jobs(status, lease_expires_at)")
        db.execute("""
            CREATE TABLE IF NOT EXISTS chat_conversations (
                id TEXT PRIMARY KEY,
                owner_id TEXT NOT NULL,
                title TEXT NOT NULL DEFAULT 'New conversation',
                created_at TEXT NOT NULL,
                updated_at TEXT NOT NULL
            )
        """)
        db.execute("""
            CREATE TABLE IF NOT EXISTS chat_messages (
                id TEXT PRIMARY KEY,
                conversation_id TEXT NOT NULL,
                owner_id TEXT NOT NULL,
                role TEXT NOT NULL CHECK(role IN ('user', 'assistant')),
                content TEXT NOT NULL,
                provider TEXT,
                created_at TEXT NOT NULL,
                FOREIGN KEY(conversation_id) REFERENCES chat_conversations(id) ON DELETE CASCADE
            )
        """)
        db.execute("CREATE INDEX IF NOT EXISTS idx_chat_owner_updated ON chat_conversations(owner_id, updated_at DESC)")
        db.execute("CREATE INDEX IF NOT EXISTS idx_chat_messages_conversation ON chat_messages(conversation_id, created_at)")
        db.execute("""CREATE TABLE IF NOT EXISTS youtube_video_snapshots (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            owner_id TEXT NOT NULL,
            video_id TEXT NOT NULL,
            title TEXT NOT NULL,
            published_at TEXT NOT NULL,
            views INTEGER NOT NULL DEFAULT 0,
            likes INTEGER NOT NULL DEFAULT 0,
            comments INTEGER NOT NULL DEFAULT 0,
            observed_at TEXT NOT NULL
        )""")
        db.execute("CREATE INDEX IF NOT EXISTS idx_youtube_snapshots_owner_video_time ON youtube_video_snapshots(owner_id, video_id, observed_at DESC)")
        db.execute("""CREATE TABLE IF NOT EXISTS youtube_connections (
            owner_id TEXT PRIMARY KEY,
            encrypted_token TEXT NOT NULL,
            channel_id TEXT NOT NULL,
            channel_title TEXT NOT NULL,
            thumbnail_url TEXT,
            connected_at TEXT NOT NULL
        )""")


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
        if asset.get("folder_id"):
            folder = db.execute("SELECT id FROM asset_folders WHERE id = ? AND owner_id IS ?", (asset["folder_id"], asset.get("owner_id"))).fetchone()
            if folder is None:
                raise ValueError("Folder not found")
        db.execute(
            """INSERT INTO assets (id, project_id, name, asset_type, source_url, provider, prompt, created_at, metadata, owner_id, folder_id)
               VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)""",
            (
                asset["id"], asset.get("project_id"), asset["name"], asset["asset_type"],
                asset["source_url"], asset.get("provider", "external"), asset.get("prompt", ""),
                asset["created_at"], json.dumps(asset.get("metadata") or {}), asset.get("owner_id"), asset.get("folder_id"),
            ),
        )
        row = db.execute("SELECT * FROM assets WHERE id = ?", (asset["id"],)).fetchone()
    result = dict(row)
    result["metadata"] = json.loads(result["metadata"])
    result["tags"] = json.loads(result.get("tags") or "[]")
    result["is_favorite"] = bool(result.get("is_favorite", 0))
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
        asset["tags"] = json.loads(asset.get("tags") or "[]")
        asset["is_favorite"] = bool(asset.get("is_favorite", 0))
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
    asset["tags"] = json.loads(asset.get("tags") or "[]")
    asset["is_favorite"] = bool(asset.get("is_favorite", 0))
    return asset



def update_asset(asset_id: str, updates: dict[str, Any], owner_id: str | None = None) -> dict[str, Any] | None:
    import json
    values = {key: value for key, value in updates.items() if key in {'name', 'project_id', 'folder_id', 'tags', 'is_favorite'}}
    if not values:
        return get_asset(asset_id, owner_id)
    if 'name' in values:
        values['name'] = str(values['name']).strip()
        if not values['name']:
            raise ValueError('Asset name cannot be empty')
    if 'tags' in values:
        if not isinstance(values['tags'], list) or len(values['tags']) > 30:
            raise ValueError('Tags must be a list of at most 30 items')
        cleaned = []
        for tag in values['tags']:
            value = str(tag).strip().lower()[:32]
            if value and value not in cleaned:
                cleaned.append(value)
        values['tags'] = json.dumps(cleaned)
    if 'is_favorite' in values:
        values['is_favorite'] = 1 if values['is_favorite'] else 0
    with connect() as db:
        if 'project_id' in values and values['project_id']:
            project = db.execute('SELECT id FROM projects WHERE id = ? AND owner_id = ?', (values['project_id'], owner_id)).fetchone()
            if project is None:
                raise ValueError('Project not found')
        if 'folder_id' in values and values['folder_id']:
            folder = db.execute('SELECT id FROM asset_folders WHERE id = ? AND owner_id = ?', (values['folder_id'], owner_id)).fetchone()
            if folder is None:
                raise ValueError('Folder not found')
        assignments = ', '.join(f'{column} = ?' for column in values)
        db.execute(f'UPDATE assets SET {assignments} WHERE id = ? AND owner_id = ?', (*values.values(), asset_id, owner_id))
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



def create_asset_folder(folder_id: str, owner_id: str, name: str, created_at: str) -> dict[str, Any]:
    clean_name = str(name).strip()
    if not clean_name or len(clean_name) > 60:
        raise ValueError("Folder name must contain 1 to 60 characters")
    with connect() as db:
        existing = db.execute("SELECT id FROM asset_folders WHERE owner_id = ? AND lower(name) = lower(?)", (owner_id, clean_name)).fetchone()
        if existing:
            raise ValueError("A folder with that name already exists.")
        db.execute(
            "INSERT INTO asset_folders (id, owner_id, name, created_at) VALUES (?, ?, ?, ?)",
            (folder_id, owner_id, clean_name, created_at),
        )
        row = db.execute("SELECT * FROM asset_folders WHERE id = ? AND owner_id = ?", (folder_id, owner_id)).fetchone()
    return dict(row)


def list_asset_folders(owner_id: str) -> list[dict[str, Any]]:
    with connect() as db:
        rows = db.execute(
            """SELECT f.*, COUNT(a.id) AS asset_count
               FROM asset_folders f LEFT JOIN assets a
                 ON a.folder_id = f.id AND a.owner_id = f.owner_id
               WHERE f.owner_id = ?
               GROUP BY f.id ORDER BY f.name COLLATE NOCASE""",
            (owner_id,),
        ).fetchall()
    return [dict(row) for row in rows]


def update_asset_folder(folder_id: str, owner_id: str, name: str) -> dict[str, Any] | None:
    clean_name = str(name).strip()
    if not clean_name or len(clean_name) > 60:
        raise ValueError("Folder name must contain 1 to 60 characters")
    with connect() as db:
        existing = db.execute("SELECT id FROM asset_folders WHERE owner_id = ? AND lower(name) = lower(?) AND id != ?", (owner_id, clean_name, folder_id)).fetchone()
        if existing:
            raise ValueError("A folder with that name already exists.")
        cursor = db.execute(
            "UPDATE asset_folders SET name = ? WHERE id = ? AND owner_id = ?",
            (clean_name, folder_id, owner_id),
        )
        if cursor.rowcount == 0:
            return None
        row = db.execute("SELECT * FROM asset_folders WHERE id = ? AND owner_id = ?", (folder_id, owner_id)).fetchone()
    return dict(row)


def delete_asset_folder(folder_id: str, owner_id: str) -> bool:
    with connect() as db:
        row = db.execute(
            "SELECT id FROM asset_folders WHERE id = ? AND owner_id = ?",
            (folder_id, owner_id),
        ).fetchone()
        if row is None:
            return False
        # Folder deletion only clears organization; assets and media files remain intact.
        db.execute(
            "UPDATE assets SET folder_id = NULL WHERE folder_id = ? AND owner_id = ?",
            (folder_id, owner_id),
        )
        db.execute("DELETE FROM asset_folders WHERE id = ? AND owner_id = ?", (folder_id, owner_id))
    return True


def asset_library_stats(owner_id: str) -> dict[str, Any]:
    import json
    with connect() as db:
        rows = db.execute(
            "SELECT asset_type, source_url, metadata FROM assets WHERE owner_id = ?",
            (owner_id,),
        ).fetchall()
    by_type: dict[str, int] = {}
    total_bytes = 0
    duplicate_groups: dict[str, int] = {}
    for row in rows:
        by_type[row["asset_type"]] = by_type.get(row["asset_type"], 0) + 1
        metadata = json.loads(row["metadata"] or "{}")
        total_bytes += int(metadata.get("size_bytes") or 0)
        fingerprint = metadata.get("storage_key") or metadata.get("content_hash") or row["source_url"] or None
        if fingerprint:
            duplicate_groups[fingerprint] = duplicate_groups.get(fingerprint, 0) + 1
    return {
        "total_assets": len(rows),
        "estimated_bytes": total_bytes,
        "by_type": by_type,
        "duplicate_groups": sum(1 for count in duplicate_groups.values() if count > 1),
    }



def update_assets_bulk(asset_ids: list[str], updates: dict[str, Any], owner_id: str) -> list[dict[str, Any]]:
    import json
    ids = list(dict.fromkeys(asset_ids))
    values = {key: value for key, value in updates.items() if key in {"project_id", "folder_id", "is_favorite", "tags"}}
    if not ids or not values:
        raise ValueError("Choose assets and at least one update.")
    if "tags" in values:
        if not isinstance(values["tags"], list) or len(values["tags"]) > 30:
            raise ValueError("Tags must be a list of at most 30 items.")
        cleaned = []
        for tag in values["tags"]:
            value = str(tag).strip().lower()[:32]
            if value and value not in cleaned:
                cleaned.append(value)
        values["tags"] = json.dumps(cleaned)
    if "is_favorite" in values:
        values["is_favorite"] = 1 if values["is_favorite"] else 0
    placeholders = ",".join("?" for _ in ids)
    with connect() as db:
        if "project_id" in values and values["project_id"]:
            if db.execute("SELECT 1 FROM projects WHERE id = ? AND owner_id = ?", (values["project_id"], owner_id)).fetchone() is None:
                raise ValueError("Project not found.")
        if "folder_id" in values and values["folder_id"]:
            if db.execute("SELECT 1 FROM asset_folders WHERE id = ? AND owner_id = ?", (values["folder_id"], owner_id)).fetchone() is None:
                raise ValueError("Folder not found.")
        rows = db.execute(
            f"SELECT id FROM assets WHERE owner_id = ? AND id IN ({placeholders})",
            (owner_id, *ids),
        ).fetchall()
        if len(rows) != len(ids):
            raise ValueError("One or more assets were not found.")
        assignments = ", ".join(f"{column} = ?" for column in values)
        db.execute(
            f"UPDATE assets SET {assignments} WHERE owner_id = ? AND id IN ({placeholders})",
            (*values.values(), owner_id, *ids),
        )
        updated_rows = db.execute(
            f"SELECT * FROM assets WHERE owner_id = ? AND id IN ({placeholders})",
            (owner_id, *ids),
        ).fetchall()
    results = []
    for row in updated_rows:
        asset = dict(row)
        asset["metadata"] = json.loads(asset["metadata"] or "{}")
        asset["tags"] = json.loads(asset.get("tags") or "[]")
        asset["is_favorite"] = bool(asset.get("is_favorite", 0))
        results.append(asset)
    return results



def create_chat_conversation(conversation_id: str, owner_id: str, title: str, now: str) -> dict[str, Any]:
    with connect() as db:
        db.execute("INSERT INTO chat_conversations (id, owner_id, title, created_at, updated_at) VALUES (?, ?, ?, ?, ?)", (conversation_id, owner_id, title, now, now))
        row = db.execute("SELECT * FROM chat_conversations WHERE id = ? AND owner_id = ?", (conversation_id, owner_id)).fetchone()
    return dict(row)


def list_chat_conversations(owner_id: str) -> list[dict[str, Any]]:
    with connect() as db:
        rows = db.execute("""
            SELECT c.*, (SELECT content FROM chat_messages m WHERE m.conversation_id = c.id ORDER BY m.created_at DESC LIMIT 1) AS last_message,
            (SELECT COUNT(*) FROM chat_messages m WHERE m.conversation_id = c.id) AS message_count
            FROM chat_conversations c WHERE c.owner_id = ? ORDER BY c.updated_at DESC
        """, (owner_id,)).fetchall()
    return [dict(row) for row in rows]


def get_chat_conversation(conversation_id: str, owner_id: str) -> dict[str, Any] | None:
    with connect() as db:
        row = db.execute("SELECT * FROM chat_conversations WHERE id = ? AND owner_id = ?", (conversation_id, owner_id)).fetchone()
    return dict(row) if row else None


def list_chat_messages(conversation_id: str, owner_id: str, limit: int = 100) -> list[dict[str, Any]]:
    with connect() as db:
        rows = db.execute("SELECT id, role, content, provider, created_at FROM chat_messages WHERE conversation_id = ? AND owner_id = ? ORDER BY created_at DESC LIMIT ?", (conversation_id, owner_id, limit)).fetchall()
    return [dict(row) for row in reversed(rows)]


def add_chat_message(message_id: str, conversation_id: str, owner_id: str, role: str, content: str, provider: str | None, now: str) -> dict[str, Any]:
    with connect() as db:
        db.execute("INSERT INTO chat_messages (id, conversation_id, owner_id, role, content, provider, created_at) VALUES (?, ?, ?, ?, ?, ?, ?)", (message_id, conversation_id, owner_id, role, content, provider, now))
        db.execute("UPDATE chat_conversations SET updated_at = ? WHERE id = ? AND owner_id = ?", (now, conversation_id, owner_id))
        row = db.execute("SELECT id, role, content, provider, created_at FROM chat_messages WHERE id = ?", (message_id,)).fetchone()
    return dict(row)


def update_chat_title(conversation_id: str, owner_id: str, title: str) -> None:
    with connect() as db:
        db.execute("UPDATE chat_conversations SET title = ? WHERE id = ? AND owner_id = ?", (title[:80], conversation_id, owner_id))


def delete_chat_conversation(conversation_id: str, owner_id: str) -> bool:
    with connect() as db:
        db.execute("DELETE FROM chat_messages WHERE conversation_id = ? AND owner_id = ?", (conversation_id, owner_id))
        cursor = db.execute("DELETE FROM chat_conversations WHERE id = ? AND owner_id = ?", (conversation_id, owner_id))
        return cursor.rowcount > 0



def get_production_board(project_id: str, owner_id: str) -> dict[str, Any] | None:
    import json
    with connect() as db:
        row = db.execute(
            "SELECT * FROM production_boards WHERE project_id = ? AND owner_id = ?",
            (project_id, owner_id),
        ).fetchone()
    if row is None:
        return None
    result = dict(row)
    result["items"] = json.loads(result.get("items") or "[]")
    return result


def save_production_board(project_id: str, owner_id: str, title: str, status: str, items: list[dict[str, Any]], notes: str, updated_at: str) -> dict[str, Any]:
    import json
    with connect() as db:
        project = db.execute(
            "SELECT id FROM projects WHERE id = ? AND owner_id = ?",
            (project_id, owner_id),
        ).fetchone()
        if project is None:
            raise ValueError("Project not found.")
        asset_ids = list(dict.fromkeys(
            str(asset_id) for item in items for asset_id in item.get("asset_ids", [])
        ))
        if asset_ids:
            placeholders = ",".join("?" for _ in asset_ids)
            owned = db.execute(
                f"SELECT id FROM assets WHERE owner_id = ? AND id IN ({placeholders})",
                (owner_id, *asset_ids),
            ).fetchall()
            if len(owned) != len(asset_ids):
                raise ValueError("One or more linked assets were not found.")
        db.execute(
            """INSERT INTO production_boards (project_id, owner_id, title, status, items, notes, updated_at)
               VALUES (?, ?, ?, ?, ?, ?, ?)
               ON CONFLICT(project_id) DO UPDATE SET
                 title = excluded.title, status = excluded.status, items = excluded.items,
                 notes = excluded.notes, updated_at = excluded.updated_at
               WHERE production_boards.owner_id = excluded.owner_id""",
            (project_id, owner_id, title, status, json.dumps(items), notes, updated_at),
        )
    return get_production_board(project_id, owner_id)


def create_auto_job(job: dict[str, Any]) -> dict[str, Any]:
    import json
    with connect() as db:
        db.execute("INSERT INTO auto_studio_jobs (id,owner_id,prompt,style,output_format,status,stage,progress,message,details,created_at,updated_at) VALUES(?,?,?,?,?,?,?,?,?,?,?,?)",
          (job['id'],job['owner_id'],job['prompt'],job['style'],job['output_format'],job.get('status','queued'),job.get('stage','queued'),job.get('progress',0),job.get('message','Waiting to start.'),json.dumps(job.get('details') or {}),job['created_at'],job['updated_at']))
    return get_auto_job(job['id'],job['owner_id'])

def get_auto_job(job_id: str, owner_id: str) -> dict[str, Any] | None:
    import json
    with connect() as db:
        row = db.execute('SELECT * FROM auto_studio_jobs WHERE id=? AND owner_id=?',(job_id,owner_id)).fetchone()
    if row is None: return None
    result = dict(row)
    result['details'] = json.loads(result.get('details') or '{}')
    return result

def update_auto_job(job_id: str, owner_id: str, updates: dict[str, Any]) -> dict[str, Any] | None:
    import json
    allowed = {'status','stage','progress','message','details','updated_at'}
    values = {key:value for key,value in updates.items() if key in allowed}
    if not values: return get_auto_job(job_id,owner_id)
    if 'details' in values: values['details'] = json.dumps(values['details'])
    assignments = ', '.join(key+'=?' for key in values)
    with connect() as db: db.execute('UPDATE auto_studio_jobs SET '+assignments+' WHERE id=? AND owner_id=?',(*values.values(),job_id,owner_id))
    return get_auto_job(job_id,owner_id)

def list_auto_jobs(owner_id: str, limit: int = 20) -> list[dict[str, Any]]:
    import json
    with connect() as db:
        rows = db.execute('SELECT * FROM auto_studio_jobs WHERE owner_id=? ORDER BY created_at DESC LIMIT ?',(owner_id,max(1,min(50,limit)))).fetchall()
    result=[]
    for row in rows:
        item=dict(row); item['details']=json.loads(item.get('details') or '{}'); result.append(item)
    return result


def claim_next_auto_job(worker_id: str, lease_seconds: int = 1800) -> dict[str, Any] | None:
    from datetime import datetime, timedelta, timezone
    now = datetime.now(timezone.utc)
    lease = (now + timedelta(seconds=max(60, min(7200, lease_seconds)))).isoformat()
    with connect() as db:
        db.execute("BEGIN IMMEDIATE")
        row = db.execute("SELECT id,owner_id FROM auto_studio_jobs WHERE status='queued' ORDER BY created_at LIMIT 1").fetchone()
        if row is None:
            return None
        changed = db.execute(
            "UPDATE auto_studio_jobs SET status='running',stage='starting',message='Worker claimed the production job.',worker_id=?,lease_expires_at=?,attempt_count=attempt_count+1,updated_at=? WHERE id=? AND status='queued'",
            (worker_id, lease, now.isoformat(), row["id"])
        ).rowcount
        if not changed:
            return None
    return get_auto_job(row["id"], row["owner_id"])


def heartbeat_auto_job(job_id: str, owner_id: str, worker_id: str, lease_seconds: int = 1800) -> bool:
    now = datetime.now(timezone.utc)
    lease = (now + timedelta(seconds=max(60, min(7200, lease_seconds)))).isoformat()
    with connect() as db:
        changed = db.execute(
            "UPDATE auto_studio_jobs SET lease_expires_at=?,updated_at=? WHERE id=? AND owner_id=? AND worker_id=? AND status='running'",
            (lease, now.isoformat(), job_id, owner_id, worker_id)
        ).rowcount
    return bool(changed)


def request_auto_job_cancel(job_id: str, owner_id: str) -> dict[str, Any] | None:
    import json
    with connect() as db:
        row = db.execute("SELECT details,status FROM auto_studio_jobs WHERE id=? AND owner_id=?", (job_id, owner_id)).fetchone()
        if row is None:
            return None
        if row["status"] in ("completed", "failed", "cancelled", "interrupted"):
            return get_auto_job(job_id, owner_id)
        details = json.loads(row["details"] or "{}")
        if row["status"] == "queued":
            db.execute("UPDATE auto_studio_jobs SET status='cancelled',stage='cancelled',message='Queued production cancelled before starting.',updated_at=? WHERE id=? AND owner_id=?",
                       (datetime.now(timezone.utc).isoformat(), job_id, owner_id))
        else:
            details["cancel_requested"] = True
            db.execute("UPDATE auto_studio_jobs SET details=?,message='Cancellation requested; stopping at the next safe checkpoint.',updated_at=? WHERE id=? AND owner_id=?",
                       (json.dumps(details), datetime.now(timezone.utc).isoformat(), job_id, owner_id))
    return get_auto_job(job_id, owner_id)


def recover_stale_auto_jobs() -> dict[str, int]:
    now = datetime.now(timezone.utc).isoformat()
    recovered = interrupted = 0
    with connect() as db:
        db.execute("BEGIN IMMEDIATE")
        rows = db.execute("SELECT id,stage FROM auto_studio_jobs WHERE status='running' AND lease_expires_at IS NOT NULL AND lease_expires_at < ?", (now,)).fetchall()
        for row in rows:
            if row["stage"] in ("starting", "planning", "queued"):
                db.execute("UPDATE auto_studio_jobs SET status='queued',stage='queued',message='Recovered after worker interruption; safe to resume before media generation.',worker_id=NULL,lease_expires_at=NULL,updated_at=? WHERE id=?", (now, row["id"]))
                recovered += 1
            else:
                db.execute("UPDATE auto_studio_jobs SET status='interrupted',stage='interrupted',message='Worker stopped after production began. Review before retrying to avoid duplicate provider charges.',worker_id=NULL,lease_expires_at=NULL,updated_at=? WHERE id=?", (now, row["id"]))
                interrupted += 1
    return {"requeued_before_generation": recovered, "interrupted_after_generation_started": interrupted}
