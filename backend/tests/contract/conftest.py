"""Pytest configuration for contract tests."""

import os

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


def mint_fan_invite(api_base_url: str) -> str:
    """An admin-minted club-fan invite code: signup is invite-only (SB-1864)."""
    admin_username = os.getenv("ADMIN_TEST_USERNAME", "admin")
    admin_password = os.getenv("ADMIN_TEST_PASSWORD", "admin123")
    with MissingTableClient(base_url=api_base_url) as admin:
        try:
            admin.login(username=admin_username, password=admin_password)
        except Exception as e:
            pytest.skip(f"Admin user not available to mint a signup invite: {e}")
        clubs = admin.get_clubs()
        if not clubs:
            pytest.skip("No club to mint a signup invite for")
        return admin.create_club_fan_invite_admin(clubs[0]["id"])["invite_code"]


@pytest.fixture
def signup_invite_code(api_base_url: str) -> str:
    """A fresh invite code for one signup."""
    return mint_fan_invite(api_base_url)


@pytest.fixture
def mint_signup_invite(api_base_url: str):
    """Mint as many signup invite codes as a test needs."""
    return lambda: mint_fan_invite(api_base_url)


@pytest.fixture
def authenticated_api_client(api_base_url: str, signup_invite_code: str) -> MissingTableClient:
    """Create an authenticated API client."""
    client = MissingTableClient(base_url=api_base_url)

    # Create a test user and login
    test_username = f"contract_test_{os.getpid()}"
    test_password = "Test123!@#"  # pragma: allowlist secret

    try:
        # Try to signup (may fail if user exists)
        client.signup(
            username=test_username,
            password=test_password,
            display_name="Contract Test User",
            invite_code=signup_invite_code,
        )
    except Exception:
        pass  # User probably exists

    # Always login to ensure we have tokens (signup doesn't auto-login)
    client.login(username=test_username, password=test_password)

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
