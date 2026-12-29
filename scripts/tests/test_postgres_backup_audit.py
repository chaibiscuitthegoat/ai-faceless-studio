from __future__ import annotations

import hashlib
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

SCRIPT = Path(__file__).resolve().parents[1] / "audit-postgres-backups.py"


class PostgresBackupAuditTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.directory = Path(self.temp.name) / "backups"
        self.directory.mkdir()
        self.backup = self.directory / "ai-faceless-studio-20261229T080000Z.dump"
        self.backup.write_bytes(b"valid-ish postgres archive fixture")
        digest = hashlib.sha256(self.backup.read_bytes()).hexdigest()
        self.checksum = self.backup.with_name(self.backup.name + ".sha256")
        self.checksum.write_text(f"{digest}  {self.backup.name}\n", encoding="utf-8")

    def run_audit(self, *args, which=True, restore_returncode=0):
        import runpy

        fake_bin = Path(self.temp.name) / "bin"
        fake_bin.mkdir(exist_ok=True)
        executable = fake_bin / "pg_restore"
        executable.write_text("#!/bin/sh\\nexit 0\\n", encoding="utf-8")
        executable.chmod(0o700)
        old_path = os.environ.get("PATH", "")
        os.environ["PATH"] = str(fake_bin) if which else ""
        with patch(
            "subprocess.run",
            return_value=subprocess.CompletedProcess(["pg_restore"], restore_returncode, "", "bad archive"),
        ) as run:
            old_argv = sys.argv
            sys.argv = [str(SCRIPT), "--directory", str(self.directory), *args]
            try:
                with self.assertRaises(SystemExit) as exit_context:
                    runpy.run_path(str(SCRIPT), run_name="__main__")
            finally:
                sys.argv = old_argv
                os.environ["PATH"] = old_path
        return exit_context.exception.code, run

    def test_clean_backup_passes_checksum_and_archive_validation(self):
        code, run = self.run_audit()
        self.assertEqual(code, 0)
        run.assert_called_once()
        self.assertEqual(run.call_args.args[0][:2], ["pg_restore", "--list"])

    def test_checksum_mismatch_is_reported_without_archive_validation(self):
        self.checksum.write_text("0" * 64 + "  " + self.backup.name + "\n", encoding="utf-8")
        code, run = self.run_audit()
        self.assertEqual(code, 1)
        run.assert_not_called()

    def test_invalid_archive_is_a_finding(self):
        code, _ = self.run_audit(restore_returncode=1)
        self.assertEqual(code, 1)

    def test_stale_backup_is_reported_when_threshold_requested(self):
        import time
        old = time.time() - 48 * 3600
        os.utime(self.backup, (old, old))
        digest = hashlib.sha256(self.backup.read_bytes()).hexdigest()
        self.checksum.write_text(f"{digest}  {self.backup.name}\n", encoding="utf-8")
        code, _ = self.run_audit("--max-age-hours", "24")
        self.assertEqual(code, 1)

    def test_missing_pg_restore_is_operational_error(self):
        code, run = self.run_audit(which=False)
        self.assertEqual(code, 2)
        run.assert_not_called()

    def test_symlink_backup_is_not_followed(self):
        link = self.directory / "ai-faceless-studio-20261229T080001Z.dump"
        link.symlink_to(self.backup)
        code, run = self.run_audit()
        self.assertEqual(code, 0)
        run.assert_called_once()

    def test_symlink_checksum_is_not_followed(self):
        target = self.directory / "checksum-target"
        target.write_text(self.checksum.read_text(encoding="utf-8"), encoding="utf-8")
        self.checksum.unlink()
        self.checksum.symlink_to(target)
        code, run = self.run_audit()
        self.assertEqual(code, 1)
        run.assert_not_called()

    def test_empty_backup_is_reported(self):
        self.backup.write_bytes(b"")
        code, run = self.run_audit()
        self.assertEqual(code, 1)
        run.assert_not_called()

    def test_non_finite_freshness_threshold_is_rejected(self):
        import runpy

        old_argv = sys.argv
        sys.argv = [str(SCRIPT), "--directory", str(self.directory), "--max-age-hours", "inf"]
        try:
            with self.assertRaises(SystemExit) as exit_context:
                runpy.run_path(str(SCRIPT), run_name="__main__")
        finally:
            sys.argv = old_argv
        self.assertEqual(exit_context.exception.code, 2)

    def test_no_backups_is_operational_error(self):
        self.backup.unlink()
        self.checksum.unlink()
        code, run = self.run_audit()
        self.assertEqual(code, 2)
        run.assert_not_called()


if __name__ == "__main__":
    unittest.main()
