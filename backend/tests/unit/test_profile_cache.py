"""The auth profile cache (SB-2286): one Supabase round trip fewer per request."""

import ast
import json
import pathlib
from unittest.mock import Mock, patch

import pytest

from dao import profile_cache


class FakeRedis:
    def __init__(self):
        self.data, self.ttl = {}, {}

    def get(self, key):
        return self.data.get(key)

    def setex(self, key, ttl, value):
        self.data[key], self.ttl[key] = value, ttl

    def delete(self, *keys):
        return sum(1 for k in keys if self.data.pop(k, None) is not None)


@pytest.fixture
def redis():
    fake = FakeRedis()
    with patch.object(profile_cache, "get_redis_client", return_value=fake):
        yield fake


@pytest.mark.unit
class TestProfileCache:
    def test_a_found_profile_is_kept_for_a_minute(self, redis):
        profile_cache.remember_profile_rows("u1", [{"id": "u1", "role": "admin"}])
        assert profile_cache.cached_profile_rows("u1") == [{"id": "u1", "role": "admin"}]
        assert redis.ttl["mt:dao:players:auth:u1"] == 60

    def test_a_missing_profile_is_never_cached(self, redis):
        profile_cache.remember_profile_rows("u1", [])
        assert redis.data == {}
        assert profile_cache.cached_profile_rows("u1") is None

    def test_forget_drops_both_cached_copies(self, redis):
        redis.data["mt:dao:players:auth:u1"] = json.dumps([{"id": "u1"}])
        redis.data["mt:dao:players:profile:u1"] = json.dumps({"id": "u1"})
        redis.data["mt:dao:players:auth:u2"] = json.dumps([{"id": "u2"}])
        profile_cache.forget_user_profile("u1")
        assert list(redis.data) == ["mt:dao:players:auth:u2"]

    def test_no_redis_means_no_cache(self):
        with patch.object(profile_cache, "get_redis_client", return_value=None):
            profile_cache.remember_profile_rows("u1", [{"id": "u1"}])
            assert profile_cache.cached_profile_rows("u1") is None
            profile_cache.forget_user_profile("u1")

    def test_a_redis_error_falls_back_to_the_database(self):
        broken = Mock()
        broken.get.side_effect = ConnectionError("redis down")
        with patch.object(profile_cache, "get_redis_client", return_value=broken):
            assert profile_cache.cached_profile_rows("u1") is None


@pytest.mark.unit
class TestVerifyTokenUsesTheCache:
    def _manager(self):
        from auth import AuthManager

        supabase = Mock()
        supabase.table.return_value.select.return_value.eq.return_value.execute.return_value.data = [
            {"id": "u1", "username": "tom", "role": "admin"}
        ]
        return AuthManager(supabase_client=supabase), supabase

    @patch("auth.jwt.get_unverified_header", return_value={"alg": "HS256"})
    @patch("auth.jwt.decode", return_value={"sub": "u1", "email": "tom@missingtable.local"})
    def test_the_second_request_does_not_read_the_database(self, _decode, _header, redis):
        manager, supabase = self._manager()
        first = manager.verify_token("t")
        second = manager.verify_token("t")
        assert first["role"] == second["role"] == "admin"
        assert supabase.table.call_count == 1

    @patch("auth.jwt.get_unverified_header", return_value={"alg": "HS256"})
    @patch("auth.jwt.decode", return_value={"sub": "u1", "email": "tom@missingtable.local"})
    def test_a_forgotten_profile_is_read_again(self, _decode, _header, redis):
        manager, supabase = self._manager()
        manager.verify_token("t")
        profile_cache.forget_user_profile("u1")
        manager.verify_token("t")
        assert supabase.table.call_count == 2


# --- Every writer of user_profiles forgets the cached copy ---------------

BACKEND = pathlib.Path(__file__).resolve().parents[2]
# CLI scripts run on a laptop and cannot reach the API's Redis: the
# 60 s TTL bounds them, as agreed in SB-2286.
NOT_THE_API = ("scripts", "archive", "tests", ".venv")
WRITES = (".update(", ".insert(", ".upsert(", ".delete(")


def _unforgetful_writers() -> list[str]:
    found = []
    for path in sorted(BACKEND.rglob("*.py")):
        rel = path.relative_to(BACKEND)
        if rel.parts[0] in NOT_THE_API or any(p == ".venv" for p in rel.parts):
            continue
        src = path.read_text()
        if 'table("user_profiles")' not in src:
            continue
        for node in ast.walk(ast.parse(src)):
            if not isinstance(node, ast.FunctionDef | ast.AsyncFunctionDef):
                continue
            if any(isinstance(n, ast.FunctionDef | ast.AsyncFunctionDef) and n is not node for n in ast.walk(node)):
                continue  # judge the innermost function
            body = ast.get_source_segment(src, node) or ""
            writes = any(
                'table("user_profiles")' in body[i : i + 300] and any(w in body[i : i + 300] for w in WRITES)
                for i in [j for j in range(len(body)) if body.startswith('table("user_profiles")', j)]
            )
            if not writes:
                continue
            decorators = " ".join(ast.unparse(d) for d in node.decorator_list)
            if "forget_user_profile(" in body or "PLAYERS_CACHE_PATTERN" in decorators:
                continue
            found.append(f"{rel}:{node.lineno} {node.name}")
    return found


@pytest.mark.unit
def test_every_api_writer_of_user_profiles_forgets_the_cached_copy():
    offenders = _unforgetful_writers()
    assert offenders == [], (
        "These write user_profiles without clearing the auth profile cache, so the change "
        "would take up to 60 s to reach requests. Call dao.profile_cache.forget_user_profile"
        "(user_id) after the write (SB-2286):\n" + "\n".join(offenders)
    )
