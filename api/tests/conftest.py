import pytest

from app.auth import require_user
from app.main import app


@pytest.fixture(autouse=True)
def authenticated_test_user():
    """Keep API tests deterministic without weakening production auth."""
    previous = app.dependency_overrides.get(require_user)
    app.dependency_overrides[require_user] = lambda: {"sub": "test-user"}
    yield
    if previous is None:
        app.dependency_overrides.pop(require_user, None)
    else:
        app.dependency_overrides[require_user] = previous
