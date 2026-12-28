from pathlib import Path
import unittest


ROOT = Path(__file__).resolve().parents[2]
CADDYFILE = ROOT / "Caddyfile"


class CaddySecurityHeaderTests(unittest.TestCase):
    def test_baseline_browser_security_headers_are_present(self):
        config = CADDYFILE.read_text(encoding="utf-8")
        required = (
            'Strict-Transport-Security "max-age=31536000"',
            'X-Content-Type-Options "nosniff"',
            'Referrer-Policy "strict-origin-when-cross-origin"',
            'X-Frame-Options "DENY"',
            "Content-Security-Policy",
            "-Server",
        )
        for directive in required:
            with self.subTest(directive=directive):
                self.assertIn(directive, config)

    def test_api_and_health_routes_remain_routed_to_api(self):
        config = CADDYFILE.read_text(encoding="utf-8")
        self.assertIn("reverse_proxy @api api:8000", config)
        self.assertIn("reverse_proxy @health api:8000", config)
        self.assertIn("reverse_proxy web:3000", config)


if __name__ == "__main__":
    unittest.main()
