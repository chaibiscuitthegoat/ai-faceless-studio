from pathlib import Path
import subprocess
import unittest


ROOT = Path(__file__).resolve().parents[2]
BACKUP = ROOT / "scripts" / "backup-postgres.sh"
RESTORE = ROOT / "scripts" / "restore-postgres.sh"


class BackupRestoreScriptTests(unittest.TestCase):
    def test_scripts_pass_bash_syntax_check(self):
        for script in (BACKUP, RESTORE):
            with self.subTest(script=script.name):
                result = subprocess.run(
                    ["bash", "-n", str(script)],
                    capture_output=True,
                    text=True,
                    check=False,
                )
                self.assertEqual(result.returncode, 0, result.stderr)

    def test_backup_validates_archive_before_publishing_and_checksums_it(self):
        source = BACKUP.read_text(encoding="utf-8")
        self.assertIn("pg_dump -Fc", source)
        self.assertIn("pg_restore --list", source)
        self.assertLess(source.index("pg_restore --list"), source.index('mv "$(basename "$temporary_file")"'))
        self.assertIn("sha256sum", source)
        self.assertIn('chmod 700 "$backup_dir"', source)
        self.assertIn("umask 077", source)

    def test_restore_requires_explicit_confirmation_and_checksum(self):
        source = RESTORE.read_text(encoding="utf-8")
        self.assertIn('"--confirm"', source)
        self.assertIn('"--confirm-target-db"', source)
        self.assertIn("configured_database", source)
        self.assertIn("Refusing restore: stop the $service service first", source)
        self.assertIn("pg_restore --list", source)
        self.assertIn('sha256sum --check', source)
        self.assertIn("pg_restore --clean --if-exists", source)
        self.assertIn("Refusing restore: stop the $service service first", source)

    def test_restore_rejects_missing_or_empty_backup(self):
        source = RESTORE.read_text(encoding="utf-8")
        self.assertIn('[[ ! -f "$backup_file" || ! -s "$backup_file" ]]', source)
        self.assertIn('[[ ! -f "$backup_file.sha256" ]]', source)


if __name__ == "__main__":
    unittest.main()
