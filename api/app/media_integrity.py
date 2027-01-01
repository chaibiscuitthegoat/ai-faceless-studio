"""Read-only audit helpers for private media references."""
from typing import Any, Callable


_ALLOWED = {
    "image": {"images": {"png", "jpg", "webp"}},
    "video": {"videos": {"mp4"}, "renders": {"mp4"}},
    "audio": {"audio": {"mp3", "wav", "ogg", "aac", "flac"}},
    "document": {"renders": {"srt", "json"}},
}


def _private_reference(
    asset: dict[str, Any], bucket: str
) -> tuple[str | None, str | None]:
    metadata = asset.get("metadata")
    if not isinstance(metadata, dict):
        return None, "invalid_metadata"

    key = metadata.get("storage_key")
    source_url = str(asset.get("source_url") or "")

    if not key:
        if source_url.startswith("s3://") or metadata.get("durable") is True:
            return None, "missing_storage_key"
        return None, None

    if not isinstance(key, str) or not key or key.startswith("/") or "\\" in key:
        return None, "invalid_storage_key"

    parts = key.split("/")
    if (
        len(parts) != 4
        or parts[0] != "projects"
        or parts[1] in {"", ".", ".."}
    ):
        return None, "invalid_storage_key"

    project_id = str(asset.get("project_id") or "unassigned")
    if parts[1] != project_id:
        return None, "invalid_storage_key"

    directory = parts[2]
    filename = parts[3]

    if "." not in filename:
        return None, "invalid_storage_key"

    asset_id = str(asset.get("id") or "")
    extension = filename.rsplit(".", 1)[-1].lower()
    expected = _ALLOWED.get(str(asset.get("asset_type") or ""), {}).get(
        directory, set()
    )

    if (
        not asset_id
        or not filename.startswith(asset_id + ".")
        or extension not in expected
    ):
        return None, "invalid_storage_key"

    if not bucket or source_url != f"s3://{bucket}/{key}":
        return None, "source_url_mismatch"

    return key, None


def audit_private_assets(
    assets: list[dict[str, Any]],
    bucket: str,
    object_exists: Callable[[str], bool],
) -> dict[str, Any]:
    """Inspect DB references only. Never mutates records or storage objects."""
    findings: list[dict[str, str]] = []
    checked = 0

    for asset in assets:
        key, problem = _private_reference(asset, bucket)
        if problem:
            findings.append({
                "asset_id": str(asset.get("id") or "unknown"),
                "issue": problem,
            })
            continue

        if key is None:
            continue

        checked += 1
        if not object_exists(key):
            findings.append({
                "asset_id": str(asset.get("id") or "unknown"),
                "issue": "missing_object",
            })

    counts: dict[str, int] = {}
    for finding in findings:
        issue = finding["issue"]
        counts[issue] = counts.get(issue, 0) + 1

    return {
        "mode": "read-only",
        "assets_scanned": len(assets),
        "private_objects_checked": checked,
        "findings_count": len(findings),
        "findings_by_issue": counts,
        "findings": findings,
        "orphan_object_scan": (
            "skipped: current object keys do not provide "
            "a safe owner-scoped listing boundary"
        ),
        "mutations_performed": 0,
    }
