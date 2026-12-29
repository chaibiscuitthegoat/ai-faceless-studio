#!/usr/bin/env python3
"""Read-only integrity and freshness audit for PostgreSQL custom-format backups."""
from __future__ import annotations

import argparse
import hashlib
import math
import os
import re
import subprocess
import sys
from datetime import datetime, timezone
from pathlib import Path

BACKUP_NAME = re.compile(r"^ai-faceless-studio-[0-9]{8}T[0-9]{6}Z\.dump$")


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--directory", type=Path, default=Path("backups"))
    parser.add_argument(
        "--max-age-hours",
        type=float,
        default=None,
        help="Optional freshness threshold; stale newest backup is a finding.",
    )
    parser.add_argument(
        "--max-backups",
        type=int,
        default=None,
        help="Optional cap on newest backup files inspected.",
    )
    args = parser.parse_args()
    if args.max_age_hours is not None and (not math.isfinite(args.max_age_hours) or args.max_age_hours <= 0):
        parser.error("--max-age-hours must be greater than zero")
    if args.max_backups is not None and args.max_backups <= 0:
        parser.error("--max-backups must be greater than zero")
    return args


def checksum_matches(backup: Path, checksum: Path) -> bool:
    if checksum.is_symlink() or not checksum.is_file():
        return False
    try:
        line = checksum.read_text(encoding="utf-8").strip()
        match = re.fullmatch(r"([0-9a-fA-F]{64})  " + re.escape(backup.name), line)
        if not match:
            return False
        digest = hashlib.sha256()
        with backup.open("rb") as stream:
            for chunk in iter(lambda: stream.read(1024 * 1024), b""):
                digest.update(chunk)
        return digest.hexdigest().lower() == match.group(1).lower()
    except (OSError, UnicodeError):
        return False


def main() -> int:
    args = parse_args()
    directory = args.directory
    if directory.is_symlink() or not directory.is_dir():
        print("ERROR: backup directory is missing, not a directory, or a symlink.", file=sys.stderr)
        return 2
    if not shutil_which("pg_restore"):
        print("ERROR: pg_restore is required for archive validation.", file=sys.stderr)
        return 2

    try:
        candidates = sorted(
            (
                path for path in directory.iterdir()
                if BACKUP_NAME.fullmatch(path.name)
                and not path.is_symlink()
                and path.is_file()
            ),
            key=lambda path: path.stat().st_mtime,
            reverse=True,
        )
    except OSError as exc:
        print(f"ERROR: cannot inspect backup directory ({exc.__class__.__name__}).", file=sys.stderr)
        return 2

    if args.max_backups is not None:
        candidates = candidates[: args.max_backups]
    if not candidates:
        print("ERROR: no eligible PostgreSQL backup files found.")
        return 2

    checked = 0
    findings: list[str] = []
    newest_age_hours = max(
        0.0, (datetime.now(timezone.utc).timestamp() - candidates[0].stat().st_mtime) / 3600
    )
    for backup in candidates:
        checked += 1
        try:
            if backup.stat().st_size == 0:
                findings.append(f"{backup.name}: empty backup")
                continue
        except OSError:
            findings.append(f"{backup.name}: cannot stat backup")
            continue
        checksum = backup.with_name(backup.name + ".sha256")
        if not checksum_matches(backup, checksum):
            findings.append(f"{backup.name}: missing or invalid SHA-256 checksum")
            continue
        try:
            result = subprocess.run(
                ["pg_restore", "--list", str(backup)],
                capture_output=True,
                text=True,
                check=False,
                timeout=120,
            )
        except (OSError, subprocess.TimeoutExpired):
            print("ERROR: pg_restore could not complete archive validation.", file=sys.stderr)
            return 2
        if result.returncode != 0:
            findings.append(f"{backup.name}: PostgreSQL archive validation failed")

    if args.max_age_hours is not None and newest_age_hours > args.max_age_hours:
        findings.append(
            f"newest backup is {newest_age_hours:.1f} hours old "
            f"(threshold {args.max_age_hours:.1f} hours)"
        )

    print(f"Backups inspected: {checked}")
    print(f"Newest backup age: {newest_age_hours:.1f} hours")
    print(f"Integrity findings: {len(findings)}")
    for finding in findings[:50]:
        print(f"- {finding}")
    if len(findings) > 50:
        print(f"- ... {len(findings) - 50} additional findings omitted")
    if args.max_backups is not None and checked == args.max_backups:
        print("Scope: bounded to the newest requested backups; older files were not inspected.")
    return 1 if findings else 0


def shutil_which(command: str) -> str | None:
    """Small PATH lookup without importing a process-spawning helper."""
    for entry in os.environ.get("PATH", "").split(os.pathsep):
        candidate = Path(entry or ".") / command
        if candidate.is_file() and os.access(candidate, os.X_OK):
            return str(candidate)
    return None


if __name__ == "__main__":
    raise SystemExit(main())
