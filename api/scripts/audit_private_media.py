#!/usr/bin/env python3
"""Run a read-only integrity audit of DB-referenced private media objects."""
import json
import os
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app import media_storage, storage
from app.media_integrity import audit_private_assets


def main() -> int:
    bucket = os.getenv("S3_BUCKET", "").strip()
    if not bucket:
        print(json.dumps({"status": "not_configured", "reason": "S3_BUCKET is required", "mutations_performed": 0}))
        return 2
    try:
        assets = storage.list_assets()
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

        report = audit_private_assets(assets, bucket, exists)
        print(json.dumps(report, indent=2, sort_keys=True))
        return 1 if report["findings_count"] else 0
    except Exception as exc:
        # Fail closed; do not print connection strings, credentials, or provider payloads.
        print(json.dumps({"status": "audit_failed", "reason": type(exc).__name__, "mutations_performed": 0}))
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
