"""Keyset-paginated, read-only asset access for integrity audits."""
import json
from collections.abc import Iterator
from typing import Any

from .storage import connect


def iter_asset_batches(batch_size: int = 250) -> Iterator[list[dict[str, Any]]]:
    if isinstance(batch_size, bool) or not isinstance(batch_size, int) or not 1 <= batch_size <= 1000:
        raise ValueError("batch_size must be an integer between 1 and 1000")
    last_id = ""
    while True:
        with connect() as db:
            rows = db.execute(
                "SELECT id, asset_type, source_url, metadata, project_id FROM assets WHERE id > ? ORDER BY id LIMIT ?",
                (last_id, batch_size),
            ).fetchall()
        if not rows:
            return
        batch = []
        for row in rows:
            item = dict(row)
            item["metadata"] = json.loads(item["metadata"] or "{}")
            batch.append(item)
        yield batch
        last_id = str(rows[-1]["id"])
