from pathlib import Path
import re
import unittest


ROOT = Path(__file__).resolve().parents[2]
BASE_COMPOSE = ROOT / "docker-compose.yml"
PRODUCTION_COMPOSE = ROOT / "docker-compose.production.yml"
API_ENV_EXAMPLE = ROOT / "api" / ".env.example"


def service_block(source: str, name: str) -> str:
    match = re.search(
        rf"^  {re.escape(name)}:\n(?P<body>.*?)(?=^  [a-zA-Z0-9_-]+:\n|^volumes:|\Z)",
        source,
        flags=re.MULTILINE | re.DOTALL,
    )
    if not match:
        raise AssertionError(f"Compose service {name!r} is missing")
    return match.group("body")


class ProductionTopologyTests(unittest.TestCase):
    def test_only_reverse_proxy_exposes_public_ports_in_production(self):
        base = BASE_COMPOSE.read_text(encoding="utf-8")
        overlay = PRODUCTION_COMPOSE.read_text(encoding="utf-8")
        for name in ("api", "web"):
            with self.subTest(service=name):
                self.assertIn("ports: !reset []", service_block(overlay, name))
        self.assertNotRegex(service_block(base, "db"), r"(?m)^\s+ports:")
        proxy = service_block(overlay, "caddy")
        self.assertIn('"80:80"', proxy)
        self.assertIn('"443:443"', proxy)

    def test_database_is_not_published_by_base_or_production_compose(self):
        base = BASE_COMPOSE.read_text(encoding="utf-8")
        overlay = PRODUCTION_COMPOSE.read_text(encoding="utf-8")
        self.assertNotRegex(service_block(base, "db"), r"(?m)^\s+ports:")
        # The overlay inherits the database service from the base file unchanged.
        # Assert it does not declare a separate database service or port mapping.
        self.assertNotRegex(overlay, r"(?m)^  db:\s*$")

    def test_billable_features_default_to_disabled(self):
        env = API_ENV_EXAMPLE.read_text(encoding="utf-8")
        required_defaults = (
            "STUDIO_PAYMENTS_ENABLED=false",
            "AUTO_STUDIO_GENERATION_ENABLED=false",
            "AUTO_STUDIO_SFX_ENABLED=false",
            "AUTO_STUDIO_MUSIC_ENABLED=false",
        )
        for setting in required_defaults:
            with self.subTest(setting=setting):
                self.assertRegex(env, rf"(?m)^{re.escape(setting)}$")


if __name__ == "__main__":
    unittest.main()
