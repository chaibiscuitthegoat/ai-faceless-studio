import os
from pathlib import Path
import subprocess
import tempfile
import unittest


ROOT = Path(__file__).resolve().parents[2]
SCRIPT = ROOT / "scripts" / "smoke-production.sh"


class ProductionSmokeScriptTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.bin_dir = Path(self.temp.name) / "bin"
        self.bin_dir.mkdir()
        self.log = Path(self.temp.name) / "curl.log"
        fake_curl = self.bin_dir / "curl"
        fake_curl.write_text(
            "#!/usr/bin/env bash\n"
            "for arg in \"$@\"; do url=\"$arg\"; done\n"
            "printf '%s\\n' \"$url\" >> \"$CURL_LOG\"\n"
            "printf '%s' \"$CURL_STATUS\"\n",
            encoding="utf-8",
        )
        fake_curl.chmod(0o755)

    def run_script(self, base_url=None, status="200"):
        env = os.environ.copy()
        env["PATH"] = str(self.bin_dir) + os.pathsep + env.get("PATH", "")
        env["CURL_LOG"] = str(self.log)
        env["CURL_STATUS"] = status
        if base_url is None:
            env.pop("BASE_URL", None)
        else:
            env["BASE_URL"] = base_url
        return subprocess.run(
            ["bash", str(SCRIPT)],
            env=env,
            text=True,
            capture_output=True,
            check=False,
        )

    def test_requires_https_origin(self):
        result = self.run_script("http://studio.example.com")
        self.assertEqual(result.returncode, 2)
        self.assertIn("HTTPS origin", result.stderr)

    def test_rejects_paths_and_credentials(self):
        for value in (
            "https://studio.example.com/path",
            "https://user:pass@studio.example.com",
            "https://studio.example.com?x=1",
        ):
            with self.subTest(value=value):
                result = self.run_script(value)
                self.assertEqual(result.returncode, 2)

    def test_checks_all_public_routes(self):
        result = self.run_script("https://studio.example.com")
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn("Production smoke checks passed.", result.stdout)
        self.assertEqual(
            self.log.read_text(encoding="utf-8").splitlines(),
            [
                "https://studio.example.com/",
                "https://studio.example.com/health/live",
                "https://studio.example.com/health/ready",
                "https://studio.example.com/api",
            ],
        )

    def test_non_success_http_status_fails(self):
        result = self.run_script("https://studio.example.com", status="503")
        self.assertEqual(result.returncode, 1)
        self.assertIn("HTTP 503", result.stderr)


if __name__ == "__main__":
    unittest.main()
