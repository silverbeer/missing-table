"""The backend's Supabase client runs PostgREST over HTTP/1.1 (SB-1999).

One HTTP/2 connection shared by request threads failed in prod under
concurrent load. These pin the choice, and that storage keeps its own client.
"""

import pytest

from dao.supabase_client import LIMITS, TIMEOUT, Http1PostgrestClient, create_supabase_client

pytestmark = [pytest.mark.unit, pytest.mark.backend]

URL = "http://127.0.0.1:55321"
KEY = "k" * 40


def _pool(client):
    return client.postgrest.session._transport._pool


def test_postgrest_is_http1_with_the_intended_pool_and_timeout():
    client = create_supabase_client(URL, KEY)
    assert isinstance(client, Http1PostgrestClient)
    pool = _pool(client)
    assert pool._http2 is False and pool._http1 is True
    assert pool._max_connections == LIMITS.max_connections
    assert client.postgrest.session.timeout == TIMEOUT


def test_postgrest_points_at_the_rest_url_with_the_key():
    client = create_supabase_client(URL, KEY)
    session = client.postgrest.session
    assert str(session.base_url).rstrip("/").endswith("/rest/v1")
    assert session.headers["apikey"] == KEY


def test_storage_does_not_share_the_postgrest_client():
    client = create_supabase_client(URL, KEY)
    assert client.storage._client is not client.postgrest.session


def test_an_auth_reset_rebuilds_postgrest_still_on_http1():
    client = create_supabase_client(URL, KEY)
    first = client.postgrest
    client._postgrest = None  # what supabase-py does on SIGNED_IN / TOKEN_REFRESHED
    second = client.postgrest
    assert second is not first
    assert _pool(client)._http2 is False
