"""Signup contract tests run only against a local API (SB-1864).

They create real accounts and mint real invites, and the contract workflow
points the suite at production. is_local_api is the gate.
"""

import pytest

from tests.contract.conftest import is_local_api

pytestmark = [pytest.mark.unit, pytest.mark.backend]


@pytest.mark.parametrize(
    "url",
    [
        "http://localhost:8000",
        "http://LOCALHOST:8000/api",
        "http://127.0.0.1:8000",
        "http://[::1]:8000",
        "https://mt.local",
        "http://backend.dev.local:8000",
    ],
)
def test_local_hosts_are_allowed(url):
    assert is_local_api(url)


@pytest.mark.parametrize(
    "url",
    [
        "https://api.missingtable.com",
        "https://dev.missingtable.com",
        "http://localhost.missingtable.com",
        "http://127.0.0.2:8000",
        "http://evil.local.example.com",
        "http://local",
        "localhost:8000",
        "",
    ],
)
def test_shared_or_unparseable_hosts_are_refused(url):
    assert not is_local_api(url)
