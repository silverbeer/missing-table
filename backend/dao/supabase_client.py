"""The backend's Supabase client: PostgREST over HTTP/1.1 (SB-1999).

supabase-py's default PostgREST client is one ``httpx.Client(http2=True)``:
every request multiplexes over a single HTTP/2 connection. Request handlers
run on worker threads (``asyncio.to_thread``), and httpx's sync HTTP/2 is not
safe to drive from several threads at once. Under concurrent load prod saw
``ConnectionTerminated`` (GOAWAY), ``deque mutated during iteration`` and
PostgREST "JSON could not be generated" (2026-12-04, motd-agent's 4-way
matchup burst).

``create_supabase_client`` gives PostgREST its own HTTP/1.1 httpx client: a
connection pool, safe to share across threads, with retries on connect and a
bounded timeout. Storage, functions and auth keep supabase-py's own clients:
sharing one httpx client between them would clobber its ``base_url``.
"""

from __future__ import annotations

import httpx
from postgrest import SyncPostgrestClient
from supabase import Client, ClientOptions

# Connect retries. Separately, postgrest repeats a read (GET or HEAD) after a dropped
# connection or a 503/520. It never repeats a write.
CONNECT_RETRIES = 3
TIMEOUT = httpx.Timeout(30.0, connect=10.0)
# The pool every DB call shares. Generous for one backend pod; a request
# waits for a free connection rather than failing.
LIMITS = httpx.Limits(max_connections=50, max_keepalive_connections=20)


def postgrest_http_client() -> httpx.Client:
    """A thread-safe HTTP/1.1 client for PostgREST."""
    return httpx.Client(
        http2=False,
        transport=httpx.HTTPTransport(retries=CONNECT_RETRIES, limits=LIMITS),
        timeout=TIMEOUT,
        follow_redirects=True,
    )


class Http1PostgrestClient(Client):
    """supabase-py's client with PostgREST on its own HTTP/1.1 connection pool.

    The ``postgrest`` property is rebuilt here rather than passed through
    ``ClientOptions.httpx_client``, because that option hands one httpx client
    to postgrest, storage and functions alike, and each sets its own
    ``base_url`` on it. supabase-py drops ``_postgrest`` on an auth event; the
    next access rebuilds it here, still on HTTP/1.1.
    """

    @property
    def postgrest(self) -> SyncPostgrestClient:
        if self._postgrest is None:
            self._postgrest = SyncPostgrestClient(
                self.rest_url,
                headers=self.options.headers,
                schema=self.options.schema,
                http_client=postgrest_http_client(),
            )
        return self._postgrest


def create_supabase_client(url: str, key: str, options: ClientOptions | None = None) -> Client:
    """``supabase.create_client``, with PostgREST over a thread-safe HTTP/1.1 pool."""
    # ``create`` (not the constructor) also sets the auth headers, as create_client does.
    return Http1PostgrestClient.create(url, key, options)
