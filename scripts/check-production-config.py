#!/usr/bin/env python3
"""Validate production environment files without printing secret values."""
from __future__ import annotations

import argparse
from pathlib import Path
from urllib.parse import urlsplit


PLACEHOLDERS = {
    "", "change-me", "changeme", "replace-me", "replace_with_a_long_unique_database_password",
    "your-secret-key", "your-project-url", "your-project.supabase.co", "your-anon-key",
    "your-public-anon-key", "replace-with-a-long-unique-database-password", "example",
}
ROOT_REQUIRED = (
    "APP_DOMAIN",
    "POSTGRES_PASSWORD",
    "NEXT_PUBLIC_API_BASE_URL",
    "NEXT_PUBLIC_SUPABASE_URL",
    "NEXT_PUBLIC_SUPABASE_ANON_KEY",
    "CORS_ORIGINS",
)
API_REQUIRED = ("SUPABASE_URL",)
ROOT_FORBIDDEN_SECRETS = (
    "AI_API_KEY", "IMAGE_API_KEY", "AUDIO_API_KEY", "RUNWAYML_API_SECRET",
    "VIDEO_GATEWAY_API_KEY", "ELEVENLABS_API_KEY", "S3_ACCESS_KEY_ID",
    "S3_SECRET_ACCESS_KEY", "GOOGLE_CLIENT_SECRET", "YOUTUBE_DATA_API_KEY",
    "YOUTUBE_TOKEN_ENCRYPTION_KEY", "YOUTUBE_OAUTH_STATE_SECRET",
    "YOUTUBE_MONITOR_CRON_SECRET", "SUPABASE_SERVICE_ROLE_KEY",
    "SUPABASE_SECRET_KEY", "OPENAI_API_KEY", "ANTHROPIC_API_KEY",
    "GOOGLE_API_KEY", "AWS_ACCESS_KEY_ID", "AWS_SECRET_ACCESS_KEY",
    "S3_SESSION_TOKEN", "YOUTUBE_API_KEY", "GOOGLE_REFRESH_TOKEN",
    "DATABASE_URL",
)

# Secret-like values must never be placed in Next.js NEXT_PUBLIC_* build variables.
# The public Supabase anon key is intentionally excluded; it is a publishable client key.
PUBLIC_SECRET_MARKERS = (
    "API_KEY", "API_SECRET", "SECRET_KEY", "SECRET_ACCESS_KEY", "SERVICE_ROLE_KEY",
    "PRIVATE_KEY", "ACCESS_KEY", "CLIENT_SECRET", "ACCESS_TOKEN", "REFRESH_TOKEN",
    "DATABASE_URL", "DATABASE_PASSWORD", "TOKEN_ENCRYPTION", "OAUTH_STATE_SECRET",
    "SESSION_SECRET", "MONITOR_CRON_SECRET",
)


def read_env(path: Path) -> dict[str, str]:
    values: dict[str, str] = {}
    for number, raw in enumerate(path.read_text(encoding="utf-8").splitlines(), 1):
        line = raw.strip()
        if not line or line.startswith("#"):
            continue
        if line.startswith("export "):
            line = line[7:].lstrip()
        if "=" not in line:
            raise ValueError(f"{path}:{number}: expected KEY=VALUE")
        key, value = line.split("=", 1)
        key, value = key.strip(), value.strip()
        if not key or not key.replace("_", "").isalnum():
            raise ValueError(f"{path}:{number}: invalid environment variable name")
        if len(value) >= 2 and value[0] == value[-1] and value[0] in ("'", '"'):
            value = value[1:-1]
        values[key] = value
    return values


def usable(value: str | None) -> bool:
    return value is not None and value.strip().lower() not in PLACEHOLDERS


def https_url(value: str | None) -> bool:
    if not usable(value):
        return False
    try:
        parsed = urlsplit(value.strip())
        return parsed.scheme == "https" and bool(parsed.hostname) and parsed.username is None and parsed.password is None
    except ValueError:
        return False


def normalized_url(value: str) -> str:
    return value.strip().rstrip("/").lower()


def validate(root_env: dict[str, str], api_env: dict[str, str], *, strict_production: bool = False) -> tuple[list[str], list[str]]:
    errors: list[str] = []
    warnings: list[str] = []

    for key in ROOT_REQUIRED:
        if not usable(root_env.get(key)):
            errors.append(f"root .env is missing a usable {key}")
    for key in API_REQUIRED:
        if not usable(api_env.get(key)):
            errors.append(f"api/.env is missing a usable {key}")

    domain = root_env.get("APP_DOMAIN", "").strip()
    if usable(domain):
        try:
            parsed_domain = urlsplit("https://" + domain)
            valid_domain = (bool(parsed_domain.hostname) and parsed_domain.netloc == domain
                            and parsed_domain.path == "" and not parsed_domain.query
                            and not parsed_domain.fragment and parsed_domain.username is None
                            and parsed_domain.port is None)
        except ValueError:
            valid_domain = False
        if not valid_domain:
            errors.append("APP_DOMAIN must be a hostname only, without scheme, path, credentials or port")
        else:
            expected_url = f"https://{domain}"
            if usable(root_env.get("NEXT_PUBLIC_API_BASE_URL")) and normalized_url(root_env["NEXT_PUBLIC_API_BASE_URL"]) != normalized_url(expected_url):
                errors.append("NEXT_PUBLIC_API_BASE_URL must match https://APP_DOMAIN for the production reverse proxy")
            origins = [item.strip() for item in root_env.get("CORS_ORIGINS", "").split(",") if item.strip()]
            if usable(root_env.get("CORS_ORIGINS")) and expected_url not in [normalized_url(item) for item in origins]:
                errors.append("CORS_ORIGINS must include the HTTPS APP_DOMAIN origin")

    password = root_env.get("POSTGRES_PASSWORD", "")
    if usable(password) and len(password) < 24:
        errors.append("POSTGRES_PASSWORD must contain at least 24 characters")

    for key in ("NEXT_PUBLIC_API_BASE_URL", "NEXT_PUBLIC_SUPABASE_URL"):
        value = root_env.get(key)
        if usable(value) and not https_url(value):
            errors.append(f"{key} must be an HTTPS URL with a hostname (no credentials)")

    api_supabase = api_env.get("SUPABASE_URL")
    if usable(api_supabase) and not https_url(api_supabase):
        errors.append("api/.env SUPABASE_URL must be an HTTPS URL with a hostname")
    public_supabase = root_env.get("NEXT_PUBLIC_SUPABASE_URL")
    if usable(api_supabase) and usable(public_supabase) and normalized_url(api_supabase) != normalized_url(public_supabase):
        errors.append("SUPABASE_URL and NEXT_PUBLIC_SUPABASE_URL must identify the same Supabase project")

    origins = [item.strip() for item in root_env.get("CORS_ORIGINS", "").split(",") if item.strip()]
    for origin in origins:
        try:
            parsed = urlsplit(origin)
            if (parsed.scheme != "https" or not parsed.hostname or parsed.username is not None
                    or parsed.password is not None or parsed.path not in ("", "/")
                    or parsed.query or parsed.fragment):
                errors.append("Every CORS_ORIGINS entry must be an HTTPS origin without a path, query or credentials")
                break
        except ValueError:
            errors.append("CORS_ORIGINS contains an invalid origin")
            break

    for key in ROOT_FORBIDDEN_SECRETS:
        if usable(root_env.get(key)):
            errors.append(f"{key} must be stored in api/.env, not the root .env")

    for key in root_env:
        if key.startswith("NEXT_PUBLIC_") and any(marker in key for marker in PUBLIC_SECRET_MARKERS):
            errors.append(f"{key} must not expose a secret through the browser-visible NEXT_PUBLIC_ prefix")

    storage_keys = ("S3_BUCKET", "S3_ACCESS_KEY_ID", "S3_SECRET_ACCESS_KEY")
    storage_present = [usable(api_env.get(key)) for key in storage_keys]
    if any(storage_present) and not all(storage_present):
        errors.append("S3 storage configuration is partial; set S3_BUCKET, S3_ACCESS_KEY_ID and S3_SECRET_ACCESS_KEY together")
    elif not any(storage_present):
        warnings.append("Private media storage is not configured; generated media will not have durable private archival.")

    if strict_production and not all(storage_present):
        errors.append("Strict production preflight requires complete private S3 storage configuration")

    storage_endpoint = api_env.get("S3_ENDPOINT_URL")
    if usable(storage_endpoint) and not https_url(storage_endpoint):
        errors.append("S3_ENDPOINT_URL must be an HTTPS URL with a hostname (no credentials)")


    google_keys = ("GOOGLE_CLIENT_ID", "GOOGLE_CLIENT_SECRET", "GOOGLE_REDIRECT_URI",
                   "YOUTUBE_TOKEN_ENCRYPTION_KEY", "YOUTUBE_OAUTH_STATE_SECRET")
    google_present = [usable(api_env.get(key)) for key in google_keys]
    if any(google_present) and not all(google_present):
        errors.append("Google/YouTube OAuth configuration is partial; configure all five required values together")
    elif not any(google_present):
        warnings.append("YouTube channel OAuth is not configured; channel intelligence cannot connect to a real channel.")
    elif not https_url(api_env.get("GOOGLE_REDIRECT_URI")):
        errors.append("GOOGLE_REDIRECT_URI must use HTTPS in production")
    else:
        redirect = urlsplit(api_env["GOOGLE_REDIRECT_URI"].strip())
        if redirect.path != "/api/youtube/oauth/callback" or redirect.query or redirect.fragment:
            errors.append("GOOGLE_REDIRECT_URI must use the exact /api/youtube/oauth/callback path without query or fragment")
        if usable(domain) and redirect.hostname and redirect.hostname.lower() != domain.lower():
            errors.append("GOOGLE_REDIRECT_URI hostname must match APP_DOMAIN")

    payment_flag = api_env.get("STUDIO_PAYMENTS_ENABLED", "false").strip().lower()
    if payment_flag not in {"true", "false"}:
        errors.append("STUDIO_PAYMENTS_ENABLED must be either true or false")
    elif payment_flag == "true":
        errors.append("STUDIO_PAYMENTS_ENABLED must remain false; no verified merchant checkout/webhook integration is configured")

    admin_secret = api_env.get("STUDIO_ADMIN_SECRET", "")
    if usable(admin_secret) and len(admin_secret) < 32:
        errors.append("STUDIO_ADMIN_SECRET must contain at least 32 characters")
    elif not usable(admin_secret):
        if strict_production:
            errors.append("Strict production preflight requires a unique STUDIO_ADMIN_SECRET of at least 32 characters")
        else:
            warnings.append("STUDIO_ADMIN_SECRET is not configured; protected operator endpoints will remain unavailable.")

    if api_env.get("AUTO_STUDIO_GENERATION_ENABLED", "false").strip().lower() == "true":
        warnings.append("Auto Studio provider generation is enabled; confirm the account owner's billing approval before deployment.")
    else:
        warnings.append("Auto Studio provider generation remains disabled until explicitly approved and configured.")

    return errors, warnings


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--root-env", type=Path, default=Path(".env"))
    parser.add_argument("--api-env", type=Path, default=Path("api/.env"))
    parser.add_argument("--strict-production", action="store_true", help="require private storage and an admin secret for a production deployment")
    args = parser.parse_args()

    for path in (args.root_env, args.api_env):
        if not path.is_file():
            print(f"ERROR: required environment file is missing: {path}")
            return 1
    try:
        root_env, api_env = read_env(args.root_env), read_env(args.api_env)
    except (OSError, UnicodeError, ValueError) as exc:
        print(f"ERROR: could not safely read environment configuration ({type(exc).__name__}).")
        return 1

    errors, warnings = validate(root_env, api_env, strict_production=args.strict_production)
    for warning in warnings:
        print(f"WARNING: {warning}")
    for error in errors:
        print(f"ERROR: {error}")
    if errors:
        print(f"Production configuration check failed: {len(errors)} issue(s). Secret values were not displayed.")
        return 1
    print("Production configuration structure passed. Secret values were not displayed.")
    print("This is a configuration preflight, not a connectivity, security or deployment test.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
