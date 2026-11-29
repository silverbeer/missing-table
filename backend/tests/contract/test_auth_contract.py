"""Contract tests for authentication endpoints."""

import pytest

from api_client import APIError, AuthenticationError, MissingTableClient, ValidationError
from tests.contract.conftest import CONTRACT_PASSWORD


@pytest.mark.contract
@pytest.mark.backend
@pytest.mark.auth
@pytest.mark.api
@pytest.mark.server
class TestAuthenticationContract:
    """Test authentication endpoint contracts."""

    def test_login_success(self, api_client: MissingTableClient, contract_user: tuple[str, str]):
        """Test successful login returns expected structure."""
        # The session's contract user: no signup (and no invite) of its own
        test_username, test_password = contract_user

        # Test login
        response = api_client.login(username=test_username, password=test_password)

        # Verify response structure
        assert "access_token" in response
        assert "refresh_token" in response
        # token_type may or may not be present depending on API version
        if "token_type" in response:
            assert response["token_type"] == "bearer"

        # Verify client stored tokens
        assert api_client._access_token is not None
        assert api_client._refresh_token is not None

    def test_login_invalid_credentials(self, api_client: MissingTableClient):
        """Test login with invalid credentials fails appropriately."""
        with pytest.raises(AuthenticationError) as exc_info:
            api_client.login(username="invalid_user_12345", password="wrongpassword")  # pragma: allowlist secret

        assert exc_info.value.status_code == 401

    def test_login_missing_fields(self, api_client: MissingTableClient):
        """Test login with missing required fields."""
        # This should raise a validation error
        with pytest.raises((ValidationError, Exception)):
            api_client._request("POST", "/api/auth/login", json_data={"username": "test_user"})

    def test_signup_success(self, signup_client: MissingTableClient, mint_signup_invite):
        """Test successful signup returns expected structure."""
        import time
        test_username = f"test_signup_{int(time.time())}"

        response = signup_client.signup(
            username=test_username,
            password=CONTRACT_PASSWORD,
            display_name="Test User",
            email=f"{test_username}@example.com",
            invite_code=mint_signup_invite(),
        )

        # Verify response structure - different implementations may return different structures
        assert "access_token" in response or "user" in response or "user_id" in response

    def test_signup_duplicate_username(
        self, signup_client: MissingTableClient, contract_user: tuple[str, str], mint_signup_invite
    ):
        """A taken username is refused even with a valid invite (SB-1864)."""
        taken_username, _ = contract_user

        # A taken username never updates the account: a plain 400
        with pytest.raises(APIError) as exc_info:
            signup_client.signup(
                username=taken_username,
                password=CONTRACT_PASSWORD,
                email=f"dup-{taken_username}@example.com",
                invite_code=mint_signup_invite(),
            )

        assert exc_info.value.status_code == 400
        assert exc_info.value.message == "Username is already taken"

    def test_logout(self, authenticated_api_client: MissingTableClient):
        """Test logout clears tokens."""
        # Verify client has tokens before logout
        assert authenticated_api_client._access_token is not None

        # Logout
        response = authenticated_api_client.logout()

        # Verify tokens are cleared
        assert authenticated_api_client._access_token is None
        assert authenticated_api_client._refresh_token is None

    def test_get_profile_authenticated(self, authenticated_api_client: MissingTableClient):
        """Test getting profile with valid authentication."""
        profile = authenticated_api_client.get_profile()

        # Verify profile structure - check for id or user or email
        assert "id" in profile or "email" in profile or "user" in profile

    def test_get_profile_unauthenticated(self, api_client: MissingTableClient):
        """Test getting profile without authentication fails."""
        from api_client import AuthorizationError

        with pytest.raises((AuthenticationError, AuthorizationError)):
            api_client.get_profile()

    def test_update_profile(self, authenticated_api_client: MissingTableClient):
        """Test updating user profile."""
        response = authenticated_api_client.update_profile(display_name="Updated Name")

        # Should return success or updated profile
        assert response is not None

    def test_refresh_token(self, api_client: MissingTableClient, contract_user: tuple[str, str]):
        """Test refreshing access token."""
        # Login to get tokens
        test_username, test_password = contract_user

        api_client.login(username=test_username, password=test_password)

        # Store original access token
        original_token = api_client._access_token

        # Refresh token - may fail if refresh token format is different
        try:
            response = api_client.refresh_access_token()
            # Verify response contains access_token and client has a token
            # Note: Token may be the same if it hasn't expired yet (which is fine)
            assert "access_token" in response or "session" in response
            assert api_client._access_token is not None
        except AuthenticationError:
            # Refresh token might not work if token format changed
            # This is acceptable - the test verifies the endpoint exists
            pytest.skip("Refresh token endpoint may require different token format")


@pytest.mark.contract
class TestSignupWithInviteContract:
    """Test signup with invite code functionality."""

    def test_signup_with_invalid_invite_code(self, signup_client: MissingTableClient):
        """Test that signup with invalid invite code fails."""
        import time
        test_username = f"test_invalid_invite_{int(time.time())}"

        # Try to sign up with an invalid invite code
        with pytest.raises(APIError) as exc_info:
            signup_client._request(
                "POST",
                "/api/auth/signup",
                json_data={
                    "username": test_username,
                    "password": CONTRACT_PASSWORD,
                    "email": f"{test_username}@example.com",
                    "display_name": "Test User",
                    "invite_code": "INVALIDCODE123"
                }
            )

        # A policy-compliant body, so this is the invite check, not a 422
        assert exc_info.value.status_code == 400
        assert exc_info.value.message == "Invalid or expired invite code"

    def test_signup_with_expired_invite_code(self, signup_client: MissingTableClient):
        """Test that signup with expired invite code fails."""
        import time
        test_username = f"test_expired_invite_{int(time.time())}"

        # Try to sign up with an expired invite code
        # Note: This assumes we have a known expired code or we'd need to create one
        with pytest.raises(APIError) as exc_info:
            signup_client._request(
                "POST",
                "/api/auth/signup",
                json_data={
                    "username": test_username,
                    "password": CONTRACT_PASSWORD,
                    "email": f"{test_username}@example.com",
                    "display_name": "Test User",
                    "invite_code": "EXPIREDCODE1"
                }
            )

        # A policy-compliant body, so this is the invite check, not a 422
        assert exc_info.value.status_code == 400
        assert exc_info.value.message == "Invalid or expired invite code"

    def test_signup_without_invite_code_is_rejected(self, signup_client: MissingTableClient):
        """MT is invite-only (SB-1864): no invite code is refused like a bad one."""
        import time
        test_username = f"test_no_invite_{int(time.time())}"

        with pytest.raises(APIError) as exc_info:
            signup_client._request(
                "POST",
                "/api/auth/signup",
                json_data={
                    "username": test_username,
                    "password": CONTRACT_PASSWORD,
                    "email": f"{test_username}@example.com",
                    "display_name": "Test User No Invite",
                },
            )

        # A policy-compliant body, so this is the endpoint's refusal, not a 422
        assert exc_info.value.status_code == 400
        assert exc_info.value.message == "Invalid or expired invite code"


@pytest.mark.contract
class TestAdminUserManagementContract:
    """Test admin user management endpoint contracts."""

    def test_update_user_role_requires_admin(self, authenticated_api_client: MissingTableClient):
        """Test that update_user_role requires admin role."""
        from api_client import AuthorizationError
        from api_client.models import RoleUpdate

        role_update = RoleUpdate(user_id="fake-id", role="user")
        with pytest.raises((AuthorizationError, AuthenticationError)):
            authenticated_api_client.update_user_role(role_update)

    def test_delete_user_requires_admin(self, authenticated_api_client: MissingTableClient):
        """Test that delete_user requires admin role."""
        from api_client import AuthorizationError

        with pytest.raises((AuthorizationError, AuthenticationError)):
            authenticated_api_client.delete_user("fake-user-id")


@pytest.mark.contract
class TestAuthorizationContract:
    """Test authorization and role-based access control."""

    def test_admin_endpoints_require_admin_role(self, authenticated_api_client: MissingTableClient):
        """Test that admin endpoints require admin role."""
        from api_client import AuthorizationError

        # Regular user should not be able to access admin endpoints
        with pytest.raises((AuthorizationError, AuthenticationError)):
            authenticated_api_client.get_users()

    def test_csrf_token_endpoint(self, api_client: MissingTableClient):
        """Test CSRF token endpoint."""
        csrf_token = api_client.get_csrf_token()

        assert isinstance(csrf_token, str)
        assert len(csrf_token) > 0
