"""OAuth client tokens outside mt-mcp (SB-1970).

Supabase's OAuth 2.1 server issues a connector a normal session token plus a
`client_id` claim. Unless the caller opts in (only mt-mcp does), verify_token
refuses it, so a connector token is never a full browser session on /api.
"""

from unittest.mock import Mock

import jwt
import pytest
from backend.auth import AuthManager

pytestmark = [pytest.mark.unit]

SECRET = "test-jwt-secret-that-is-long-enough-for-hs256"  # pragma: allowlist secret


@pytest.fixture
def auth_manager(monkeypatch) -> AuthManager:
    monkeypatch.setenv("SUPABASE_JWT_SECRET", SECRET)
    supabase = Mock()
    supabase.table.return_value.select.return_value.eq.return_value.execute.return_value = Mock(
        data=[{"id": "u-1", "username": "tom", "role": "admin"}]
    )
    return AuthManager(supabase_client=supabase)


def token(**claims) -> str:
    return jwt.encode({"sub": "u-1", "aud": "authenticated", "role": "authenticated", **claims}, SECRET, "HS256")


def test_a_session_token_is_accepted(auth_manager):
    user = auth_manager.verify_token(token())

    assert user["role"] == "admin"
    assert "oauth_client_id" not in user


def test_an_oauth_client_token_is_refused_by_default(auth_manager):
    assert auth_manager.verify_token(token(client_id="claude-connector")) is None


def test_an_oauth_client_token_is_accepted_when_allowed(auth_manager):
    user = auth_manager.verify_token(token(client_id="claude-connector"), allow_oauth_client=True)

    assert user["oauth_client_id"] == "claude-connector"
    assert user["role"] == "admin"


def test_allowing_oauth_does_not_mark_a_session_token(auth_manager):
    user = auth_manager.verify_token(token(), allow_oauth_client=True)

    assert "oauth_client_id" not in user
