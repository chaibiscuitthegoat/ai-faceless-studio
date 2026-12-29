#!/usr/bin/env python3
"""Run a read-only integrity audit of DB-referenced private media objects."""
import json
import os
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app import media_storage
from app.media_integrity import audit_private_assets
from app.media_integrity_db import iter_asset_batches


def main() -> int:
    bucket = os.getenv("S3_BUCKET", "").strip()
    if not bucket:
        print(json.dumps({"status": "not_configured", "reason": "S3_BUCKET is required", "mutations_performed": 0}))
        return 2
    try:
        client = media_storage._client()
        settings = media_storage._settings()
        if settings["bucket"] != bucket:
            raise RuntimeError("Configured bucket changed during audit setup")

        def exists(key: str) -> bool:
            try:
                client.head_object(Bucket=bucket, Key=key)
                return True
            except Exception as exc:
                response = getattr(exc, "response", {})
                code = str(response.get("Error", {}).get("Code", ""))
                status = response.get("ResponseMetadata", {}).get("HTTPStatusCode")
                if code in {"404", "NoSuchKey", "NotFound"} or status == 404:
                    return False
                raise

        scanned = checked = findings_count = 0
        counts: dict[str, int] = {}
        findings: list[dict[str, str]] = []
        for batch in iter_asset_batches(250):
            report = audit_private_assets(batch, bucket, exists)
            scanned += report["assets_scanned"]
            checked += report["private_objects_checked"]
            findings_count += report["findings_count"]
            for issue, count in report["findings_by_issue"].items():
                counts[issue] = counts.get(issue, 0) + count
            if len(findings) < 500:
                findings.extend(report["findings"][:500 - len(findings)])

        print(json.dumps({
            "mode": "read-only", "assets_scanned": scanned,
            "private_objects_checked": checked, "findings_count": findings_count,
            "findings_by_issue": counts, "findings_sample": findings,
            "findings_sample_truncated": findings_count > len(findings),
            "orphan_object_scan": "skipped: current object keys do not provide a safe owner-scoped listing boundary",
            "mutations_performed": 0,
        }, indent=2, sort_keys=True))
        return 1 if findings_count else 0
    except Exception as exc:
        # Fail closed; do not print connection strings, credentials, or provider payloads.
        print(json.dumps({"status": "audit_failed", "reason": type(exc).__name__, "mutations_performed": 0}))
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
