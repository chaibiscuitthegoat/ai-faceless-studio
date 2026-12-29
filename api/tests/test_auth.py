from datetime import datetime, timedelta, timezone
from types import SimpleNamespace

import jwt
import pytest
from cryptography.hazmat.primitives.asymmetric import rsa
from fastapi import HTTPException

from app import auth


@pytest.fixture
def signing_setup(monkeypatch):
    private_key = rsa.generate_private_key(public_exponent=65537, key_size=2048)
    public_key = private_key.public_key()
    monkeypatch.setenv("SUPABASE_URL", "https://studio-auth.example.test")
    monkeypatch.setenv("SUPABASE_JWT_AUDIENCE", "authenticated")
    class FakeJwksClient:
        def get_signing_key_from_jwt(self, token):
            return SimpleNamespace(key=public_key)
    monkeypatch.setattr(auth, "_jwks_client", lambda url: FakeJwksClient())
    return private_key


def make_token(private_key, **overrides):
    now = datetime.now(timezone.utc)
    claims = {
        "sub": "user-123",
        "iss": "https://studio-auth.example.test/auth/v1",
        "aud": "authenticated",
        "iat": now,
        "exp": now + timedelta(minutes=10),
    }
    claims.update(overrides)
    return jwt.encode(claims, private_key, algorithm="RS256")


def test_supabase_access_token_verifies_identity(signing_setup):
    token = make_token(signing_setup)
    claims = auth.verify_access_token(token)
    assert claims["sub"] == "user-123"
    assert claims["aud"] == "authenticated"


def test_supabase_access_token_rejects_wrong_issuer(signing_setup):
    token = make_token(signing_setup, iss="https://attacker.example.test/auth/v1")
    with pytest.raises(HTTPException) as error:
        auth.verify_access_token(token)
    assert error.value.status_code == 401


def test_supabase_access_token_rejects_wrong_audience(signing_setup):
    token = make_token(signing_setup, aud="anon")
    with pytest.raises(HTTPException) as error:
        auth.verify_access_token(token)
    assert error.value.status_code == 401


def test_auth_verification_fails_closed_without_supabase_url(monkeypatch):
    monkeypatch.delenv("SUPABASE_URL", raising=False)
    with pytest.raises(HTTPException) as error:
        auth.verify_access_token("not-a-token")
    assert error.value.status_code == 503

def test_api_routes_require_authentication_unless_explicitly_public():
    from app.main import app, require_entitlement_admin

    public_api_routes = {
        ("/api", "GET"),
        ("/api/chat/status", "GET"),
        ("/api/animation/plan", "POST"),
        ("/api/audio/plan", "POST"),
        ("/api/character/profile", "POST"),
        ("/api/world/profile", "POST"),
        ("/api/youtube/oauth/callback", "GET"),
        ("/api/internal/youtube-monitor/run", "POST"),
    }

    admin_api_routes = {
        ("/api/admin/entitlements/plan-limits", "PUT"),
        ("/api/admin/entitlements/activate-paid", "POST"),\n        ("/api/admin/operations/health", "GET"),
    }

    unprotected = []
    for route in app.routes:
        methods = getattr(route, "methods", set()) or set()
        path = getattr(route, "path", "")
        if not path.startswith("/api"):
            continue
        for method in methods - {"HEAD", "OPTIONS"}:
            if (path, method) in public_api_routes:
                continue
            dependencies = getattr(getattr(route, "dependant", None), "dependencies", [])
            if (path, method) in admin_api_routes:
                if not any(dependency.call is require_entitlement_admin for dependency in dependencies):
                    unprotected.append(f"{method} {path} (missing administrator guard)")
                continue
            if not any(dependency.call is auth.require_user for dependency in dependencies):
                unprotected.append(f"{method} {path}")

    assert unprotected == [], "API routes missing require_user: " + ", ".join(sorted(unprotected))
