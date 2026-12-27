"""Explicit, owner-approved migration of legacy SQLite records.

Dry-run is the default. Applying changes requires exact record IDs and creates
a SQLite backup before updating any ownership fields.
"""
from __future__ import annotations

import argparse
import sqlite3
from datetime import datetime, timezone
from pathlib import Path
from typing import Sequence

from app import storage


def migrate_legacy_records(
    owner_id: str,
    project_ids: Sequence[str],
    asset_ids: Sequence[str],
    *,
    apply: bool = False,
) -> dict[str, object]:
    owner_id = owner_id.strip()
    projects = list(dict.fromkeys(item.strip() for item in project_ids if item.strip()))
    assets = list(dict.fromkeys(item.strip() for item in asset_ids if item.strip()))
    if not owner_id:
        raise ValueError("An explicit authenticated account owner ID is required.")
    if not projects and not assets:
        raise ValueError("Select at least one exact project ID or asset ID.")

    with storage.connect() as db:
        project_rows = {}
        if projects:
            placeholders = ",".join("?" for _ in projects)
            project_rows = {
                row["id"]: row
                for row in db.execute(
                    f"SELECT id, owner_id FROM projects WHERE id IN ({placeholders})",
                    projects,
                ).fetchall()
            }
        missing_projects = sorted(set(projects) - set(project_rows))
        already_owned_projects = sorted(
            key for key, row in project_rows.items() if row["owner_id"] is not None
        )
        if missing_projects or already_owned_projects:
            raise ValueError(
                f"Projects must exist and be unassigned. Missing: {missing_projects}; "
                f"already assigned: {already_owned_projects}"
            )

        asset_rows = {}
        if assets:
            placeholders = ",".join("?" for _ in assets)
            asset_rows = {
                row["id"]: row
                for row in db.execute(
                    f"SELECT id, owner_id, project_id FROM assets WHERE id IN ({placeholders})",
                    assets,
                ).fetchall()
            }
        missing_assets = sorted(set(assets) - set(asset_rows))
        already_owned_assets = sorted(
            key for key, row in asset_rows.items() if row["owner_id"] is not None
        )
        if missing_assets or already_owned_assets:
            raise ValueError(
                f"Assets must exist and be unassigned. Missing: {missing_assets}; "
                f"already assigned: {already_owned_assets}"
            )

        selected_projects = set(projects)
        for asset_id, row in asset_rows.items():
            linked_project = row["project_id"]
            if linked_project and linked_project not in selected_projects:
                linked = db.execute(
                    "SELECT owner_id FROM projects WHERE id = ?", (linked_project,)
                ).fetchone()
                if linked is None or linked["owner_id"] != owner_id:
                    raise ValueError(
                        f"Asset {asset_id} links to a project not included in this "
                        "migration and not owned by the target account."
                    )

    result: dict[str, object] = {
        "owner_id": owner_id,
        "project_ids": projects,
        "asset_ids": assets,
        "applied": False,
        "backup_path": None,
    }
    if not apply:
        return result

    database_path = Path(storage.DB_PATH)
    if not database_path.exists():
        raise ValueError("Database file does not exist; nothing was migrated.")
    backup_path = database_path.with_name(
        f"{database_path.name}.pre-owner-migration-"
        f"{datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%SZ')}.bak"
    )
    source = sqlite3.connect(database_path)
    backup = sqlite3.connect(backup_path)
    try:
        source.backup(backup)
    finally:
        backup.close()
        source.close()

    try:
        with storage.connect() as db:
            db.execute("BEGIN IMMEDIATE")
            if projects:
                placeholders = ",".join("?" for _ in projects)
                db.execute(
                    f"UPDATE projects SET owner_id = ? WHERE owner_id IS NULL "
                    f"AND id IN ({placeholders})",
                    [owner_id, *projects],
                )
            if assets:
                placeholders = ",".join("?" for _ in assets)
                db.execute(
                    f"UPDATE assets SET owner_id = ? WHERE owner_id IS NULL "
                    f"AND id IN ({placeholders})",
                    [owner_id, *assets],
                )
    except Exception:
        backup_path.unlink(missing_ok=True)
        raise

    result["applied"] = True
    result["backup_path"] = str(backup_path)
    return result


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--owner-id", required=True, help="Supabase auth user UUID (sub).")
    parser.add_argument("--project-id", action="append", default=[], help="Exact legacy project ID; repeat for multiple.")
    parser.add_argument("--asset-id", action="append", default=[], help="Exact legacy asset ID; repeat for multiple.")
    parser.add_argument("--apply", action="store_true", help="Apply after validation; otherwise perform a dry run.")
    args = parser.parse_args()
    result = migrate_legacy_records(
        args.owner_id, args.project_id, args.asset_id, apply=args.apply
    )
    print(result)
    if not args.apply:
        print("Dry run only. Review the exact IDs, then rerun with --apply to create a backup and migrate.")


if __name__ == "__main__":
    main()
