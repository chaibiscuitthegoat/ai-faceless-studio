import importlib.util
import unittest
from pathlib import Path


SCRIPT = Path(__file__).resolve().parents[1] / "check-production-config.py"
SPEC = importlib.util.spec_from_file_location("check_production_config", SCRIPT)
MODULE = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(MODULE)
validate = MODULE.validate


class ProductionConfigTests(unittest.TestCase):
    def setUp(self):
        self.root = {
            "APP_DOMAIN": "studio.example.com",
            "POSTGRES_PASSWORD": "a-strong-unique-database-password-123",
            "NEXT_PUBLIC_API_BASE_URL": "https://studio.example.com",
            "NEXT_PUBLIC_SUPABASE_URL": "https://project.supabase.co",
            "NEXT_PUBLIC_SUPABASE_ANON_KEY": "public-anon-key-value",
            "CORS_ORIGINS": "https://studio.example.com",
        }
        self.api = {"SUPABASE_URL": "https://project.supabase.co"}

    def test_valid_minimal_configuration_passes_with_optional_warnings(self):
        errors, warnings = validate(self.root, self.api)
        self.assertEqual(errors, [])
        self.assertTrue(any("Private media storage" in item for item in warnings))

    def test_missing_required_value_fails(self):
        self.root["POSTGRES_PASSWORD"] = ""
        errors, _ = validate(self.root, self.api)
        self.assertTrue(any("POSTGRES_PASSWORD" in item for item in errors))

    def test_supabase_project_mismatch_fails(self):
        self.api["SUPABASE_URL"] = "https://another-project.supabase.co"
        errors, _ = validate(self.root, self.api)
        self.assertTrue(any("same Supabase project" in item for item in errors))

    def test_http_or_local_cors_origin_fails(self):
        self.root["CORS_ORIGINS"] = "http://studio.example.com"
        errors, _ = validate(self.root, self.api)
        self.assertTrue(any("CORS_ORIGINS" in item for item in errors))

    def test_provider_secret_in_root_env_fails(self):
        self.root["RUNWAYML_API_SECRET"] = "not-for-root-env"
        errors, _ = validate(self.root, self.api)
        self.assertTrue(any("RUNWAYML_API_SECRET" in item for item in errors))

    def test_scheduler_secret_in_root_env_fails(self):
        self.root["YOUTUBE_MONITOR_CRON_SECRET"] = "not-for-root-env"
        errors, _ = validate(self.root, self.api)
        self.assertTrue(any("YOUTUBE_MONITOR_CRON_SECRET" in item for item in errors))

    def test_supabase_service_role_key_in_root_env_fails(self):
        self.root["SUPABASE_SERVICE_ROLE_KEY"] = "not-for-root-env"
        errors, _ = validate(self.root, self.api)
        self.assertTrue(any("SUPABASE_SERVICE_ROLE_KEY" in item for item in errors))

    def test_common_provider_api_key_in_root_env_fails(self):
        self.root["OPENAI_API_KEY"] = "not-for-root-env"
        errors, _ = validate(self.root, self.api)
        self.assertTrue(any("OPENAI_API_KEY" in item for item in errors))

    def test_database_url_in_root_env_fails(self):
        self.root["DATABASE_URL"] = "postgresql://user:secret@db.example.com/studio"
        errors, _ = validate(self.root, self.api)
        self.assertTrue(any("DATABASE_URL" in item for item in errors))

    def test_secret_like_next_public_variable_is_rejected(self):
        self.root["NEXT_PUBLIC_OPENAI_API_KEY"] = "must-not-reach-browser"
        errors, _ = validate(self.root, self.api)
        self.assertTrue(any("NEXT_PUBLIC_OPENAI_API_KEY" in item for item in errors))

    def test_public_supabase_anon_key_is_allowed(self):
        errors, _ = validate(self.root, self.api)
        self.assertEqual(errors, [])

    def test_partial_storage_configuration_fails(self):
        self.api["S3_BUCKET"] = "private-bucket"
        errors, _ = validate(self.root, self.api)
        self.assertTrue(any("S3 storage configuration is partial" in item for item in errors))

    def test_partial_google_oauth_configuration_fails(self):
        self.api["GOOGLE_CLIENT_ID"] = "client-id"
        errors, _ = validate(self.root, self.api)
        self.assertTrue(any("Google/YouTube OAuth configuration is partial" in item for item in errors))

    def test_app_domain_with_port_fails(self):
        self.root["APP_DOMAIN"] = "studio.example.com:8443"
        errors, _ = validate(self.root, self.api)
        self.assertTrue(any("APP_DOMAIN must be a hostname only" in item for item in errors))

    def test_reverse_proxy_domain_mismatch_fails(self):
        self.root["NEXT_PUBLIC_API_BASE_URL"] = "https://api.example.com"
        errors, _ = validate(self.root, self.api)
        self.assertTrue(any("NEXT_PUBLIC_API_BASE_URL" in item for item in errors))

    def test_insecure_s3_endpoint_fails(self):
        self.api.update({
            "S3_BUCKET": "private-bucket",
            "S3_ACCESS_KEY_ID": "access",
            "S3_SECRET_ACCESS_KEY": "secret",
            "S3_ENDPOINT_URL": "http://storage.example.com",
        })
        errors, _ = validate(self.root, self.api)
        self.assertTrue(any("S3_ENDPOINT_URL must be an HTTPS URL" in item for item in errors))

    def test_youtube_redirect_must_match_application_host(self):
        self.api.update({
            "GOOGLE_CLIENT_ID": "client-id",
            "GOOGLE_CLIENT_SECRET": "client-secret",
            "GOOGLE_REDIRECT_URI": "https://other.example.com/api/youtube/oauth/callback",
            "YOUTUBE_TOKEN_ENCRYPTION_KEY": "valid-fernet-key",
            "YOUTUBE_OAUTH_STATE_SECRET": "long-random-state-secret",
        })
        errors, _ = validate(self.root, self.api)
        self.assertTrue(any("hostname must match APP_DOMAIN" in item for item in errors))

    def test_youtube_redirect_requires_exact_callback_path(self):
        self.api.update({
            "GOOGLE_CLIENT_ID": "client-id",
            "GOOGLE_CLIENT_SECRET": "client-secret",
            "GOOGLE_REDIRECT_URI": "https://studio.example.com/wrong-callback",
            "YOUTUBE_TOKEN_ENCRYPTION_KEY": "valid-fernet-key",
            "YOUTUBE_OAUTH_STATE_SECRET": "long-random-state-secret",
        })
        errors, _ = validate(self.root, self.api)
        self.assertTrue(any("exact /api/youtube/oauth/callback path" in item for item in errors))

    def test_payments_cannot_be_enabled_without_verified_gateway(self):
        self.api["STUDIO_PAYMENTS_ENABLED"] = "true"
        errors, _ = validate(self.root, self.api)
        self.assertTrue(any("must remain false" in item for item in errors))

    def test_invalid_payment_flag_fails(self):
        self.api["STUDIO_PAYMENTS_ENABLED"] = "sometimes"
        errors, _ = validate(self.root, self.api)
        self.assertTrue(any("must be either true or false" in item for item in errors))

    def test_short_admin_secret_fails(self):
        self.api["STUDIO_ADMIN_SECRET"] = "too-short"
        errors, _ = validate(self.root, self.api)
        self.assertTrue(any("at least 32 characters" in item for item in errors))

    def test_strict_production_requires_private_storage_and_admin_secret(self):
        errors, _ = validate(self.root, self.api, strict_production=True)
        self.assertTrue(any("requires complete private S3 storage" in item for item in errors))
        self.assertTrue(any("requires a unique STUDIO_ADMIN_SECRET" in item for item in errors))

    def test_strict_production_accepts_complete_storage_and_admin_secret(self):
        self.api.update({
            "S3_BUCKET": "private-bucket",
            "S3_ACCESS_KEY_ID": "access",
            "S3_SECRET_ACCESS_KEY": "secret",
            "STUDIO_ADMIN_SECRET": "a-unique-admin-secret-value-with-32-chars",
            "STUDIO_PAYMENTS_ENABLED": "false",
        })
        errors, _ = validate(self.root, self.api, strict_production=True)
        self.assertEqual(errors, [])


if __name__ == "__main__":
    unittest.main()
