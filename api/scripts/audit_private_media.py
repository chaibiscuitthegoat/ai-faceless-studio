#!/usr/bin/env python3
"""Run a read-only integrity audit of DB-referenced private media objects."""
import argparse
import json
import os
import sys
import time
from datetime import datetime, timezone
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app import media_storage
from app.media_integrity import audit_private_assets
from app.media_integrity_db import iter_asset_batches


def parse_args():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--batch-size", type=int, default=250, help="Database batch size (1-1000; default: 250)")
    parser.add_argument("--max-assets", type=int, default=0, help="Optional cap for a partial audit (0 means all assets)")
    parser.add_argument("--format", choices=("json", "text"), default="text", help="Report format (default: text)")
    args = parser.parse_args()
    if not 1 <= args.batch_size <= 1000:
        parser.error("--batch-size must be between 1 and 1000")
    if args.max_assets < 0 or args.max_assets > 1_000_000:
        parser.error("--max-assets must be between 0 and 1000000")
    return args


def main() -> int:
    args = parse_args()
    bucket = os.getenv("S3_BUCKET", "").strip()
    if not bucket:
        print(json.dumps({"status": "not_configured", "reason": "S3_BUCKET is required", "mutations_performed": 0}))
        return 2
    started = time.monotonic()
    generated_at = datetime.now(timezone.utc).isoformat()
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
        for batch in iter_asset_batches(args.batch_size):
            if args.max_assets and scanned + len(batch) > args.max_assets:
                batch = batch[:args.max_assets - scanned]
            if not batch:
                break
            report = audit_private_assets(batch, bucket, exists)
            scanned += report["assets_scanned"]
            checked += report["private_objects_checked"]
            findings_count += report["findings_count"]
            for issue, count in report["findings_by_issue"].items():
                counts[issue] = counts.get(issue, 0) + count
            if len(findings) < 500:
                findings.extend(report["findings"][:500 - len(findings)])
            if args.max_assets and scanned >= args.max_assets:
                break

        result = {
            "status": "findings" if findings_count else "clean",
            "mode": "read-only",
            "generated_at": generated_at,
            "duration_seconds": round(time.monotonic() - started, 3),
            "scope": "partial" if args.max_assets and scanned >= args.max_assets else "all_database_assets",
            "assets_scanned": scanned,
            "private_objects_checked": checked,
            "findings_count": findings_count,
            "findings_by_issue": counts,
            "findings_sample": findings,
            "findings_sample_truncated": findings_count > len(findings),
            "orphan_object_scan": "skipped: current object keys do not provide a safe owner-scoped listing boundary",
            "mutations_performed": 0,
        }
        if args.format == "json":
            print(json.dumps(result, indent=2, sort_keys=True))
        else:
            print("Private media integrity audit")
            print(f"Status: {result['status']} ({result['scope']})")
            print(f"Generated: {generated_at}")
            print(f"Assets scanned: {scanned}")
            print(f"Private objects checked: {checked}")
            print(f"Findings: {findings_count}")
            for issue, count in sorted(counts.items()):
                print(f"  - {issue}: {count}")
            print(f"Finding sample: {len(findings)} record(s)" + (" (truncated)" if result["findings_sample_truncated"] else ""))
            print(f"Orphan scan: {result['orphan_object_scan']}")
            print("Changes made: none (read-only)")
        return 1 if findings_count else 0
    except Exception as exc:
        # Fail closed; do not print connection strings, credentials, or provider payloads.
        print(json.dumps({"status": "audit_failed", "reason": type(exc).__name__, "mutations_performed": 0}))
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
