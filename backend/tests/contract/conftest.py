"""Pytest configuration for contract tests."""

import os
import uuid
from urllib.parse import urlsplit

import httpx
import pytest
from fastapi.testclient import TestClient
from rich.console import Console

from api_client import MissingTableClient

console = Console()


def check_server_running(base_url: str) -> bool:
    """Check if the backend server is running."""
    try:
        response = httpx.get(f"{base_url}/health", timeout=10.0)
        return response.status_code == 200
    except (httpx.ConnectError, httpx.TimeoutException):
        return False


@pytest.fixture(scope="session", autouse=True)
def verify_server_running(api_base_url: str = "http://localhost:8000"):
    """Verify server is running before contract tests start."""
    if not check_server_running(api_base_url):
        console.print("\n[bold red]❌ Backend server is not running![/bold red]\n")
        console.print(f"   Contract tests require a running server at: [cyan]{api_base_url}[/cyan]\n")
        console.print("   [bold]Please start the server first:[/bold]\n")
        console.print("   [yellow]Terminal 1:[/yellow]")
        console.print("   $ cd backend")
        console.print("   $ ./missing-table.sh dev\n")
        console.print("   [yellow]Terminal 2:[/yellow]")
        console.print("   $ cd backend")
        console.print("   $ uv run pytest tests/contract/ -m contract -v\n")
        console.print("   [dim]Or use FastAPI TestClient for tests that don't need a real server[/dim]\n")

        pytest.skip("Backend server not running. Start server and try again.")

    console.print(f"\n[green]✅ Server running at {api_base_url}[/green]\n")


@pytest.fixture(scope="session")
def api_base_url() -> str:
    """Get API base URL from environment or use default."""
    return os.getenv("API_BASE_URL", "http://localhost:8000")


@pytest.fixture(scope="session")
def contract_test_client(api_base_url: str) -> TestClient:
    """Create a test client for contract tests."""
    from app import app

    return TestClient(app)


@pytest.fixture
def api_client(api_base_url: str) -> MissingTableClient:
    """Create an API client instance."""
    with MissingTableClient(base_url=api_base_url) as client:
        yield client


# Signup enforces the password policy (>= 12 characters, not containing the
# username) and needs an email; a weak password is a 422 before signup runs.
# The constant is for a local stack only; set CONTRACT_TEST_PASSWORD elsewhere.
CONTRACT_PASSWORD = os.getenv("CONTRACT_TEST_PASSWORD") or "Kestrel-Harbor-Lantern-62"  # pragma: allowlist secret

SHARED_ENV_SKIP = "signup contract tests never run against a shared environment (SB-1864)"


def is_local_api(base_url: str) -> bool:
    """Is this API on the developer's own machine? Pure: parses the URL only.

    Signing up creates real accounts and mints real invites, so those tests
    run only against localhost, a loopback address or a `*.local` host.
    """
    host = (urlsplit(base_url).hostname or "").lower()
    return host in {"localhost", "127.0.0.1", "::1"} or host.endswith(".local")


def require_local_api(base_url: str) -> None:
    """Skip the calling test unless the API is local (SB-1864)."""
    if not is_local_api(base_url):
        pytest.skip(SHARED_ENV_SKIP)


def fresh_ip() -> str:
    """An address from the 198.18.0.0/15 test range for a rate-limit bucket of its own.

    Signup is limited per client IP and the server's counters outlive a run,
    so a test that signs up must not depend on how often the suite ran this
    hour (same idiom as test_invite_requests_contract.py).
    """
    n = uuid.uuid4().int
    return f"198.{18 + (n & 1)}.{(n >> 1) & 0xFF}.{(n >> 9) & 0xFF}"


@pytest.fixture(scope="session")
def mint_signup_invite(api_base_url: str):
    """Mint a club-fan invite code for one signup: signup is invite-only (SB-1864).

    Lazy: the admin logs in on the first mint of the session and never again,
    so tests that don't sign up cost no admin login and no invite.
    """
    require_local_api(api_base_url)
    admin = MissingTableClient(base_url=api_base_url)
    state: dict = {}

    def mint() -> str:
        if "club_id" not in state:
            try:
                admin.login(
                    username=os.getenv("ADMIN_TEST_USERNAME", "admin"),
                    password=os.getenv("ADMIN_TEST_PASSWORD", "admin123"),
                )
            except Exception as e:
                pytest.skip(f"Admin user not available to mint a signup invite: {e}")
            clubs = admin.get_clubs()
            if not clubs:
                pytest.skip("No club to mint a signup invite for")
            state["club_id"] = clubs[0]["id"]
        return admin.create_club_fan_invite_admin(state["club_id"])["invite_code"]

    yield mint
    admin.close()


@pytest.fixture
def signup_client(api_base_url: str) -> MissingTableClient:
    """An anonymous client with a rate-limit bucket of its own, for tests that sign up."""
    require_local_api(api_base_url)
    with MissingTableClient(base_url=api_base_url) as client:
        client._client.headers["X-Forwarded-For"] = fresh_ip()
        yield client


@pytest.fixture(scope="session")
def contract_user(api_base_url: str, mint_signup_invite) -> tuple[str, str]:
    """One signed-up account for the session: (username, password).

    Signs up once, on first use. A taken username (a re-run in the same
    process id) is fine - the account is already there.
    """
    require_local_api(api_base_url)
    username = f"contract_test_{os.getpid()}"
    with MissingTableClient(base_url=api_base_url) as client:
        client._client.headers["X-Forwarded-For"] = fresh_ip()
        try:
            client.signup(
                username=username,
                password=CONTRACT_PASSWORD,
                display_name="Contract Test User",
                email=f"{username}@example.com",
                invite_code=mint_signup_invite(),
            )
        except Exception:
            pass  # User probably exists
    return username, CONTRACT_PASSWORD


@pytest.fixture
def authenticated_api_client(api_base_url: str, contract_user: tuple[str, str]) -> MissingTableClient:
    """Create an authenticated API client."""
    client = MissingTableClient(base_url=api_base_url)
    username, password = contract_user

    # Always login to ensure we have tokens (signup doesn't auto-login)
    client.login(username=username, password=password)

    yield client
    client.close()


@pytest.fixture
def admin_client(api_base_url: str) -> MissingTableClient:
    """Create an admin API client."""
    admin_username = os.getenv("ADMIN_TEST_USERNAME", "admin")
    admin_password = os.getenv("ADMIN_TEST_PASSWORD", "admin123")

    client = MissingTableClient(base_url=api_base_url)

    try:
        client.login(username=admin_username, password=admin_password)
    except Exception as e:
        pytest.skip(f"Admin user not available: {e}")

    yield client
    client.close()
