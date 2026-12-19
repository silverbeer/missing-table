"""
Type-safe API client for Missing Table backend.

Provides a comprehensive client with:
- Full type safety via Pydantic models
- Automatic authentication handling
- Retry logic with exponential backoff
- Request/response logging
- Error handling
"""

import logging
from pathlib import Path
from typing import TYPE_CHECKING, Any, TypeVar
from urllib.parse import urljoin

if TYPE_CHECKING:
    from collections.abc import Callable

import httpx
from pydantic import BaseModel

from .exceptions import (
    APIError,
    AuthenticationError,
    AuthorizationError,
    NotFoundError,
    RateLimitError,
    ServerError,
    ValidationError,
)
from .models import (
    AdminPlayerTeamAssignment,
    AdminPlayerUpdate,
    AdvanceWinnerRequest,
    AgeGroupCreate,
    AgeGroupUpdate,
    BulkRenumberRequest,
    BulkRosterCreate,
    ChannelAccessRequestCreate,
    ChannelAccessStatusUpdate,
    DivisionCreate,
    DivisionUpdate,
    EnhancedGame,
    GamePatch,
    GenerateBracketRequest,
    GoalEvent,
    InviteRequestCreate,
    InviteRequestStatusUpdate,
    JerseyNumberUpdate,
    LineupSave,
    LiveMatchClock,
    MatchSubmissionData,
    MessageEvent,
    PlayerCustomization,
    PlayerHistoryCreate,
    PlayerHistoryUpdate,
    RefreshTokenRequest,
    RoleUpdate,
    RosterPlayerCreate,
    RosterPlayerUpdate,
    SeasonCreate,
    SeasonUpdate,
    Team,
    TournamentCreate,
    TournamentMatchCreate,
    TournamentMatchUpdate,
    UserProfileUpdate,
)

T = TypeVar("T", bound=BaseModel)

logger = logging.getLogger(__name__)


class MissingTableClient:
    """Type-safe API client for Missing Table backend."""

    def __init__(
        self,
        base_url: str = "http://localhost:8000",
        access_token: str | None = None,
        timeout: float = 30.0,
        max_retries: int = 3,
    ):
        """
        Initialize the API client.

        Args:
            base_url: Base URL of the API
            access_token: JWT access token for authentication
            timeout: Request timeout in seconds
            max_retries: Maximum number of retry attempts
        """
        self.base_url = base_url.rstrip("/")
        self._access_token = access_token
        self._refresh_token: str | None = None
        # Set to opt in to refresh-and-retry on a 401 (SB-1410): called with
        # the new tokens so the caller can persist them.
        self.on_token_refresh: Callable[[dict[str, Any]], None] | None = None
        self.timeout = timeout
        self.max_retries = max_retries

        self._client = httpx.Client(
            timeout=timeout,
            follow_redirects=True,
        )

    def __enter__(self) -> "MissingTableClient":
        """Context manager entry."""
        return self

    def __exit__(self, *args: Any) -> None:
        """Context manager exit."""
        self.close()

    def close(self) -> None:
        """Close the HTTP client."""
        self._client.close()

    def _get_headers(self) -> dict[str, str]:
        """Get request headers with authentication."""
        headers = {"Content-Type": "application/json"}
        if self._access_token:
            headers["Authorization"] = f"Bearer {self._access_token}"
        return headers

    def _handle_response_error(self, response: httpx.Response) -> None:
        """Handle HTTP error responses."""
        try:
            error_data = response.json()
        except Exception:
            error_data = {"detail": response.text}

        error_message = error_data.get("detail", f"HTTP {response.status_code}")

        if response.status_code == 401:
            raise AuthenticationError(error_message, response.status_code, error_data)
        elif response.status_code == 403:
            raise AuthorizationError(error_message, response.status_code, error_data)
        elif response.status_code == 404:
            raise NotFoundError(error_message, response.status_code, error_data)
        elif response.status_code == 422:
            raise ValidationError(error_message, response.status_code, error_data)
        elif response.status_code == 429:
            raise RateLimitError(error_message, response.status_code, error_data)
        elif response.status_code >= 500:
            raise ServerError(error_message, response.status_code, error_data)
        else:
            raise APIError(error_message, response.status_code, error_data)

    def _request(
        self,
        method: str,
        path: str,
        json_data: dict[str, Any] | None = None,
        params: dict[str, Any] | None = None,
        timeout: float | None = None,
    ) -> httpx.Response:
        """Make an HTTP request with error handling.

        `timeout` overrides the client's for this one request; left out, the
        client's own applies, as it always has.
        """
        url = urljoin(self.base_url, path)
        headers = self._get_headers()

        logger.debug(f"{method} {url}")
        if json_data:
            logger.debug(f"Request body: {json_data}")

        extra: dict[str, Any] = {} if timeout is None else {"timeout": timeout}
        response = self._client.request(
            method=method,
            url=url,
            headers=headers,
            json=json_data,
            params=params,
            **extra,
        )

        if response.status_code == 401 and self._can_refresh(path):
            tokens = self.refresh_access_token()
            self.on_token_refresh(tokens)
            response = self._client.request(
                method=method,
                url=url,
                headers=self._get_headers(),
                json=json_data,
                params=params,
                **extra,
            )

        if not response.is_success:
            self._handle_response_error(response)

        return response

    def _can_refresh(self, path: str) -> bool:
        """A 401 is retried once after a refresh, only when the caller opted in
        and never for the auth endpoints themselves (no refresh loop)."""
        return bool(self.on_token_refresh and self._refresh_token and not path.startswith("/api/auth/"))

    def _request_multipart(
        self,
        method: str,
        path: str,
        files: dict[str, Any] | None = None,
        data: dict[str, Any] | None = None,
        params: dict[str, Any] | None = None,
        timeout: float | None = None,
    ) -> httpx.Response:
        """Make a multipart/form-data request (for file uploads).

        `timeout` overrides the client's for this one request, as in `_request`.
        """
        url = urljoin(self.base_url, path)
        # Omit Content-Type header; httpx sets multipart boundary automatically
        headers = {}
        if self._access_token:
            headers["Authorization"] = f"Bearer {self._access_token}"

        logger.debug(f"{method} {url} (multipart)")

        response = self._client.request(
            method=method,
            url=url,
            headers=headers,
            files=files,
            data=data,
            params=params,
            **({} if timeout is None else {"timeout": timeout}),
        )

        if not response.is_success:
            self._handle_response_error(response)

        return response

    # Authentication endpoints

    def login(self, username: str, password: str) -> dict[str, Any]:
        """
        Login with username and password.

        Args:
            username: Username (primary identifier)
            password: User password

        Returns:
            Dict with access_token, refresh_token, and user info
        """
        response = self._request(
            "POST",
            "/api/auth/login",
            json_data={"username": username, "password": password},
        )
        data = response.json()

        # Handle nested session structure from API
        if "session" in data:
            session = data["session"]
            self._access_token = session.get("access_token")
            self._refresh_token = session.get("refresh_token")
            # Return flattened structure for backward compatibility
            return {
                "access_token": self._access_token,
                "refresh_token": self._refresh_token,
                "token_type": session.get("token_type", "bearer"),
                "user": data.get("user"),
                "message": data.get("message"),
            }
        else:
            # Fallback for flat structure
            self._access_token = data.get("access_token")
            self._refresh_token = data.get("refresh_token")
            return data

    def signup(
        self,
        username: str,
        password: str,
        display_name: str | None = None,
        email: str | None = None,
        invite_code: str | None = None,
    ) -> dict[str, Any]:
        """
        Sign up a new user with username authentication.

        Args:
            username: Username (required, primary identifier)
            password: User password
            display_name: Optional display name
            email: Optional email for notifications
            invite_code: Optional invite code

        Returns:
            Dict with user info (may include access_token depending on API configuration)
        """
        payload = {"username": username, "password": password}
        if display_name:
            payload["display_name"] = display_name
        if email:
            payload["email"] = email
        if invite_code:
            payload["invite_code"] = invite_code

        response = self._request("POST", "/api/auth/signup", json_data=payload)
        data = response.json()

        # Handle nested session structure if tokens are returned
        if "session" in data:
            session = data["session"]
            self._access_token = session.get("access_token")
            self._refresh_token = session.get("refresh_token")

        return data

    def logout(self) -> dict[str, Any]:
        """Logout the current user."""
        response = self._request("POST", "/api/auth/logout")
        self._access_token = None
        self._refresh_token = None
        return response.json()

    def refresh_access_token(self) -> dict[str, Any]:
        """Refresh the access token using refresh token."""
        if not self._refresh_token:
            raise AuthenticationError("No refresh token available")

        model = RefreshTokenRequest(refresh_token=self._refresh_token)
        response = self._request("POST", "/api/auth/refresh", json_data=model.model_dump())
        data = response.json()

        # Handle nested session structure
        if "session" in data:
            session = data["session"]
            self._access_token = session.get("access_token")
            self._refresh_token = session.get("refresh_token")
            # Return flattened structure for backward compatibility
            return {
                "access_token": self._access_token,
                "refresh_token": self._refresh_token,
                "token_type": session.get("token_type", "bearer"),
            }
        else:
            # Fallback for flat structure
            self._access_token = data.get("access_token")
            return data

    def get_profile(self) -> dict[str, Any]:
        """Get current user's profile."""
        response = self._request("GET", "/api/auth/profile")
        return response.json()

    def update_profile(self, display_name: str | None = None, team_id: int | None = None) -> dict[str, Any]:
        """Update current user's profile."""
        payload = {}
        if display_name is not None:
            payload["display_name"] = display_name
        if team_id is not None:
            payload["team_id"] = team_id

        response = self._request("PUT", "/api/auth/profile", json_data=payload)
        return response.json()

    # Teams endpoints

    def get_teams(
        self,
        game_type_id: int | None = None,
        age_group_id: int | None = None,
    ) -> list[dict[str, Any]]:
        """Get all teams with optional filters."""
        params = {}
        if game_type_id is not None:
            params["game_type_id"] = game_type_id
        if age_group_id is not None:
            params["age_group_id"] = age_group_id

        response = self._request("GET", "/api/teams", params=params)
        return response.json()

    def get_team(self, team_id: int) -> dict[str, Any]:
        """Get a specific team by ID."""
        response = self._request("GET", f"/api/teams/{team_id}")
        return response.json()

    def create_team(self, team: Team) -> dict[str, Any]:
        """Create a new team."""
        response = self._request("POST", "/api/teams", json_data=team.model_dump(exclude_none=True))
        return response.json()

    def update_team(self, team_id: int, team: Team) -> dict[str, Any]:
        """Update a team."""
        response = self._request("PUT", f"/api/teams/{team_id}", json_data=team.model_dump(exclude_none=True))
        return response.json()

    def update_team_profile(
        self,
        team_id: int,
        name: str,
        city: str,
        academy_team: bool = False,
        club_id: int | None = None,
    ) -> dict[str, Any]:
        """Update a team, mirroring the backend's TeamUpdate exactly.

        update_team() takes the full Team model, which requires age_group_ids
        and division_id that PUT /api/teams/{id} ignores — and drops club_id
        when it is None because of exclude_none, which the backend then reads
        as "set club to null". Renaming a team through that path silently
        detaches it from its club, taking the crest and colours with it.

        This sends exactly the four fields the endpoint accepts, every time, so
        club_id is only null when the caller means it (SB-824).
        """
        payload = {
            "name": name,
            "city": city,
            "academy_team": academy_team,
            "club_id": club_id,
        }
        response = self._request("PUT", f"/api/teams/{team_id}", json_data=payload)
        return response.json()

    def get_team_aliases(self, team_id: int) -> dict[str, Any]:
        """Alternate strings that resolve to this team."""
        response = self._request("GET", f"/api/admin/teams/{team_id}/aliases")
        return response.json()

    def add_team_alias(
        self,
        team_id: int,
        external_name: str,
        source: str = "mlssoccer.com",
        kind: str = "feed_variant",
        league_id: int | None = None,
    ) -> dict[str, Any]:
        """Record a string that should resolve to this team."""
        payload: dict[str, Any] = {
            "external_name": external_name,
            "source": source,
            "kind": kind,
        }
        if league_id is not None:
            payload["league_id"] = league_id
        response = self._request("POST", f"/api/admin/teams/{team_id}/aliases", json_data=payload)
        return response.json()

    def delete_team(self, team_id: int) -> dict[str, Any]:
        """Delete a team."""
        response = self._request("DELETE", f"/api/teams/{team_id}")
        return response.json()

    def merge_team(self, from_id: int, into_id: int, dry_run: bool = True) -> dict[str, Any]:
        """Fold a duplicate team into another (admin only). Dry run by default."""
        response = self._request(
            "POST",
            f"/api/admin/teams/{from_id}/merge-into/{into_id}",
            params={"dry_run": str(dry_run).lower()},
        )
        return response.json()

    # Games endpoints

    def get_games(
        self,
        season_id: int | None = None,
        age_group_id: int | None = None,
        game_type_id: int | None = None,
        match_type_id: int | None = None,
        team_id: int | None = None,
        limit: int | None = None,
        upcoming: bool | None = None,
        start_date: str | None = None,
        end_date: str | None = None,
    ) -> list[dict[str, Any]]:
        """Get matches (games) with optional filters."""
        params = {}
        if season_id is not None:
            params["season_id"] = season_id
        if age_group_id is not None:
            params["age_group_id"] = age_group_id
        # Support both game_type_id (legacy) and match_type_id (current)
        match_type = match_type_id if match_type_id is not None else game_type_id
        if match_type is not None:
            params["match_type_id"] = match_type
        if team_id is not None:
            params["team_id"] = team_id
        if limit is not None:
            params["limit"] = limit
        if upcoming is not None:
            params["upcoming"] = upcoming
        if start_date is not None:
            params["start_date"] = start_date
        if end_date is not None:
            params["end_date"] = end_date

        response = self._request("GET", "/api/matches", params=params)
        return response.json()

    def get_game(self, game_id: int) -> dict[str, Any]:
        """Get a specific match (game) by ID."""
        response = self._request("GET", f"/api/matches/{game_id}")
        return response.json()

    def get_games_by_team(
        self, team_id: int, season_id: int | None = None, age_group_id: int | None = None
    ) -> list[dict[str, Any]]:
        """Get all matches (games) for a specific team."""
        params = {}
        if season_id:
            params["season_id"] = season_id
        if age_group_id:
            params["age_group_id"] = age_group_id
        response = self._request("GET", f"/api/matches/team/{team_id}", params=params)
        return response.json()

    def create_game(self, game: EnhancedGame) -> dict[str, Any]:
        """Create a new match (game)."""
        # Convert game_type_id to match_type_id for API compatibility
        game_data = game.model_dump(exclude_none=True)
        if "game_type_id" in game_data:
            game_data["match_type_id"] = game_data.pop("game_type_id")
        response = self._request("POST", "/api/matches", json_data=game_data)
        return response.json()

    def update_game(self, game_id: int, game: EnhancedGame) -> dict[str, Any]:
        """Update a match (game) - full update."""
        # Convert game_type_id to match_type_id for API compatibility
        game_data = game.model_dump(exclude_none=True)
        if "game_type_id" in game_data:
            game_data["match_type_id"] = game_data.pop("game_type_id")
        response = self._request("PUT", f"/api/matches/{game_id}", json_data=game_data)
        return response.json()

    def patch_game(self, game_id: int, game_patch: GamePatch) -> dict[str, Any]:
        """Partially update a match (game)."""
        # Convert game_type_id to match_type_id for API compatibility
        patch_data = game_patch.model_dump(exclude_none=True)
        if "game_type_id" in patch_data:
            patch_data["match_type_id"] = patch_data.pop("game_type_id")
        response = self._request("PATCH", f"/api/matches/{game_id}", json_data=patch_data)
        return response.json()

    def delete_game(self, game_id: int) -> dict[str, Any]:
        """Delete a match (game)."""
        response = self._request("DELETE", f"/api/matches/{game_id}")
        return response.json()

    # Reference data endpoints

    def get_age_groups(self) -> list[dict[str, Any]]:
        """Get all age groups."""
        response = self._request("GET", "/api/age-groups")
        return response.json()

    def create_age_group(self, age_group: AgeGroupCreate) -> dict[str, Any]:
        """Create a new age group (admin only)."""
        response = self._request("POST", "/api/age-groups", json_data=age_group.model_dump())
        return response.json()

    def update_age_group(self, age_group_id: int, age_group: AgeGroupUpdate) -> dict[str, Any]:
        """Update an age group (admin only)."""
        response = self._request("PUT", f"/api/age-groups/{age_group_id}", json_data=age_group.model_dump())
        return response.json()

    def delete_age_group(self, age_group_id: int) -> dict[str, Any]:
        """Delete an age group (admin only)."""
        response = self._request("DELETE", f"/api/age-groups/{age_group_id}")
        return response.json()

    def get_seasons(self) -> list[dict[str, Any]]:
        """Get all seasons."""
        response = self._request("GET", "/api/seasons")
        return response.json()

    def get_current_season(self) -> dict[str, Any]:
        """Get the current season."""
        response = self._request("GET", "/api/current-season")
        return response.json()

    def get_active_seasons(self) -> list[dict[str, Any]]:
        """Get all active seasons."""
        response = self._request("GET", "/api/active-seasons")
        return response.json()

    def create_season(self, season: SeasonCreate) -> dict[str, Any]:
        """Create a new season (admin only)."""
        response = self._request("POST", "/api/seasons", json_data=season.model_dump())
        return response.json()

    def update_season(self, season_id: int, season: SeasonUpdate) -> dict[str, Any]:
        """Update a season (admin only)."""
        response = self._request("PUT", f"/api/seasons/{season_id}", json_data=season.model_dump())
        return response.json()

    def delete_season(self, season_id: int) -> dict[str, Any]:
        """Delete a season (admin only)."""
        response = self._request("DELETE", f"/api/seasons/{season_id}")
        return response.json()

    def get_divisions(self) -> list[dict[str, Any]]:
        """Get all divisions."""
        response = self._request("GET", "/api/divisions")
        return response.json()

    def create_division(self, division: DivisionCreate) -> dict[str, Any]:
        """Create a new division (admin only)."""
        response = self._request("POST", "/api/divisions", json_data=division.model_dump(exclude_none=True))
        return response.json()

    def update_division(self, division_id: int, division: DivisionUpdate) -> dict[str, Any]:
        """Update a division (admin only)."""
        response = self._request(
            "PUT", f"/api/divisions/{division_id}", json_data=division.model_dump(exclude_none=True)
        )
        return response.json()

    def delete_division(self, division_id: int) -> dict[str, Any]:
        """Delete a division (admin only)."""
        response = self._request("DELETE", f"/api/divisions/{division_id}")
        return response.json()

    def get_game_types(self) -> list[dict[str, Any]]:
        """Get all match types (game types)."""
        response = self._request("GET", "/api/match-types")
        return response.json()

    def get_positions(self) -> list[dict[str, Any]]:
        """Get all player positions."""
        response = self._request("GET", "/api/positions")
        return response.json()

    # League table endpoints

    def get_table(
        self,
        season_id: int | None = None,
        age_group_id: int | None = None,
        game_type_id: int | None = None,
        division_id: int | None = None,
    ) -> list[dict[str, Any]]:
        """Get league standings table."""
        params = {}
        if season_id is not None:
            params["season_id"] = season_id
        if age_group_id is not None:
            params["age_group_id"] = age_group_id
        if game_type_id is not None:
            params["game_type_id"] = game_type_id
        if division_id is not None:
            params["division_id"] = division_id

        response = self._request("GET", "/api/table", params=params)
        return response.json()

    # Admin endpoints

    def get_users(self) -> list[dict[str, Any]]:
        """Get all users (admin only)."""
        response = self._request("GET", "/api/auth/users")
        return response.json()

    def update_user_role(self, role_update: RoleUpdate) -> dict[str, Any]:
        """Update a user's role (admin only)."""
        response = self._request("PUT", "/api/auth/users/role", json_data=role_update.model_dump(exclude_none=True))
        return response.json()

    def delete_user(self, user_id: str) -> dict[str, Any]:
        """Delete a user by ID (admin only)."""
        response = self._request("DELETE", f"/api/auth/users/{user_id}")
        return response.json()

    # Utility endpoints

    def health_check(self) -> dict[str, Any]:
        """Check API health."""
        response = self._request("GET", "/health")
        return response.json()

    def full_health_check(self) -> dict[str, Any]:
        """Comprehensive health check."""
        response = self._request("GET", "/health/full")
        return response.json()

    def get_csrf_token(self) -> str:
        """Get CSRF token."""
        response = self._request("GET", "/api/csrf-token")
        return response.json()["csrf_token"]

    # Club endpoints

    def get_clubs(self, include_teams: bool = False) -> list[dict[str, Any]]:
        """Get all clubs."""
        params = {"include_teams": include_teams}
        response = self._request("GET", "/api/clubs", params=params)
        return response.json()

    def get_club(self, club_id: int) -> dict[str, Any]:
        """Get a specific club by ID."""
        response = self._request("GET", f"/api/clubs/{club_id}")
        return response.json()

    def get_club_teams(self, club_id: int) -> list[dict[str, Any]]:
        """Get all teams for a club."""
        response = self._request("GET", f"/api/clubs/{club_id}/teams")
        return response.json()

    def create_club(
        self,
        name: str,
        city: str | None = None,
        description: str | None = None,
        pro_academy: bool = False,
    ) -> dict[str, Any]:
        """Create a new club (admin only)."""
        payload: dict[str, Any] = {"name": name}
        if city:
            payload["city"] = city
        if description:
            payload["description"] = description
        # Sent unconditionally: False is a real answer, not an absent one.
        payload["pro_academy"] = pro_academy
        response = self._request("POST", "/api/clubs", json_data=payload)
        return response.json()

    def update_club(
        self,
        club_id: int,
        name: str | None = None,
        city: str | None = None,
        description: str | None = None,
    ) -> dict[str, Any]:
        """Update a club (admin only)."""
        payload = {}
        if name:
            payload["name"] = name
        if city:
            payload["city"] = city
        if description:
            payload["description"] = description
        response = self._request("PUT", f"/api/clubs/{club_id}", json_data=payload)
        return response.json()

    def update_club_profile(
        self,
        club_id: int,
        name: str,
        city: str,
        website: str | None = None,
        description: str | None = None,
        logo_url: str | None = None,
        primary_color: str | None = None,
        secondary_color: str | None = None,
        pro_academy: bool = False,
    ) -> dict[str, Any]:
        """Update a club, mirroring the backend's Club model exactly.

        PUT /api/clubs/{id} takes the full Club model — it is a replace, not a
        patch. update_club() sends only the fields it was given, which fails
        validation when city is omitted and, worse, would blank logo_url and
        the brand colours if it did not: the crest and colours every IG card
        and team header reads (SB-824).

        Callers must read the club first and resend everything they are not
        deliberately changing. pro_academy is part of that: it defaults to
        False on the backend model, so omitting it un-flags the club (SB-842).
        """
        payload = {
            "name": name,
            "city": city,
            "website": website,
            "description": description,
            "logo_url": logo_url,
            "primary_color": primary_color,
            "secondary_color": secondary_color,
            "pro_academy": pro_academy,
        }
        response = self._request("PUT", f"/api/clubs/{club_id}", json_data=payload)
        return response.json()

    def delete_club(self, club_id: int) -> dict[str, Any]:
        """Delete a club (admin only)."""
        response = self._request("DELETE", f"/api/clubs/{club_id}")
        return response.json()

    def merge_club(self, from_id: int, into_id: int, dry_run: bool = True) -> dict[str, Any]:
        """Fold a duplicate club into another (admin only). Dry run by default."""
        response = self._request(
            "POST",
            f"/api/admin/clubs/{from_id}/merge-into/{into_id}",
            params={"dry_run": str(dry_run).lower()},
        )
        return response.json()

    def get_club_logo_gaps(self, season_id: int | None = None, include_all: bool = False) -> dict[str, Any]:
        """Teams with no club, clubs with no crest, hot-linked crests (admin only)."""
        params: dict[str, Any] = {}
        if season_id:
            params["season_id"] = season_id
        if include_all:
            params["all"] = "true"
        response = self._request("GET", "/api/admin/clubs/logo-gaps", params=params)
        return response.json()

    # Invite endpoints

    def validate_invite(self, invite_code: str) -> dict[str, Any]:
        """Validate an invite code (public endpoint)."""
        response = self._request("GET", f"/api/invites/validate/{invite_code}")
        return response.json()

    def get_my_invites(self, status: str | None = None) -> list[dict[str, Any]]:
        """Get invites created by current user."""
        params = {}
        if status:
            params["status"] = status
        response = self._request("GET", "/api/invites/my-invites", params=params)
        return response.json()

    def cancel_invite(self, invite_id: str) -> dict[str, Any]:
        """Cancel a pending invite."""
        response = self._request("DELETE", f"/api/invites/{invite_id}")
        return response.json()

    # Admin invite creation endpoints

    def create_club_manager_invite(self, club_id: int, email: str | None = None) -> dict[str, Any]:
        """Create a club manager invite (admin only)."""
        payload = {"club_id": club_id}
        if email:
            payload["email"] = email
        response = self._request("POST", "/api/invites/admin/club-manager", json_data=payload)
        return response.json()

    def create_team_manager_invite(self, team_id: int, age_group_id: int, email: str | None = None) -> dict[str, Any]:
        """Create a team manager invite (admin only)."""
        payload = {
            "invite_type": "team_manager",
            "team_id": team_id,
            "age_group_id": age_group_id,
        }
        if email:
            payload["email"] = email
        response = self._request("POST", "/api/invites/admin/team-manager", json_data=payload)
        return response.json()

    def create_team_player_invite_admin(
        self, team_id: int, age_group_id: int, email: str | None = None
    ) -> dict[str, Any]:
        """Create a team player invite (admin only)."""
        payload = {
            "invite_type": "team_player",
            "team_id": team_id,
            "age_group_id": age_group_id,
        }
        if email:
            payload["email"] = email
        response = self._request("POST", "/api/invites/admin/team-player", json_data=payload)
        return response.json()

    def create_team_fan_invite_admin(self, team_id: int, age_group_id: int, email: str | None = None) -> dict[str, Any]:
        """Create a team fan invite (admin only)."""
        payload = {
            "invite_type": "team_fan",
            "team_id": team_id,
            "age_group_id": age_group_id,
        }
        if email:
            payload["email"] = email
        response = self._request("POST", "/api/invites/admin/team-fan", json_data=payload)
        return response.json()

    def create_club_fan_invite_admin(
        self, club_id: int, email: str | None = None, invite_request_id: str | None = None
    ) -> dict[str, Any]:
        """Create a club fan invite (admin only), optionally answering an invite request."""
        payload = {"club_id": club_id}
        if email:
            payload["email"] = email
        if invite_request_id:
            payload["invite_request_id"] = invite_request_id
        response = self._request("POST", "/api/invites/admin/club-fan", json_data=payload)
        return response.json()

    def retry_invite_testflight(self, invite_id: str) -> dict[str, Any]:
        """Retry adding an iPhone beta invite's tester to TestFlight (admin only)."""
        response = self._request("POST", f"/api/invites/admin/{invite_id}/testflight/retry")
        return response.json()

    # Club manager invite creation endpoints

    def create_club_fan_invite(self, club_id: int, email: str | None = None) -> dict[str, Any]:
        """Create a club fan invite (club manager or admin)."""
        payload = {"club_id": club_id}
        if email:
            payload["email"] = email
        response = self._request("POST", "/api/invites/club-manager/club-fan", json_data=payload)
        return response.json()

    # Team manager invite creation endpoints

    def create_team_player_invite(
        self, team_id: int, age_group_id: int, email: str | None = None, player_id: int | None = None
    ) -> dict[str, Any]:
        """Create a team player invite (team manager or admin)."""
        payload: dict[str, Any] = {
            "invite_type": "team_player",
            "team_id": team_id,
            "age_group_id": age_group_id,
        }
        if email:
            payload["email"] = email
        if player_id is not None:
            payload["player_id"] = player_id
        response = self._request("POST", "/api/invites/team-manager/team-player", json_data=payload)
        return response.json()

    def create_team_fan_invite(self, team_id: int, age_group_id: int, email: str | None = None) -> dict[str, Any]:
        """Create a team fan invite (team manager or admin)."""
        payload = {
            "invite_type": "team_fan",
            "team_id": team_id,
            "age_group_id": age_group_id,
        }
        if email:
            payload["email"] = email
        response = self._request("POST", "/api/invites/team-manager/team-fan", json_data=payload)
        return response.json()

    def get_team_manager_assignments(self) -> list[dict[str, Any]]:
        """Get team assignments for current team manager."""
        response = self._request("GET", "/api/invites/team-manager/assignments")
        return response.json()

    # League endpoints

    def get_leagues(self) -> list[dict[str, Any]]:
        """Get all leagues."""
        response = self._request("GET", "/api/leagues")
        return response.json()

    def get_league(self, league_id: int) -> dict[str, Any]:
        """Get a specific league by ID."""
        response = self._request("GET", f"/api/leagues/{league_id}")
        return response.json()

    def create_league(self, name: str, description: str | None = None, is_active: bool = True) -> dict[str, Any]:
        """Create a new league (admin only)."""
        payload = {"name": name, "is_active": is_active}
        if description:
            payload["description"] = description
        response = self._request("POST", "/api/leagues", json_data=payload)
        return response.json()

    def update_league(
        self,
        league_id: int,
        name: str | None = None,
        description: str | None = None,
        is_active: bool | None = None,
    ) -> dict[str, Any]:
        """Update a league (admin only)."""
        payload = {}
        if name is not None:
            payload["name"] = name
        if description is not None:
            payload["description"] = description
        if is_active is not None:
            payload["is_active"] = is_active
        response = self._request("PUT", f"/api/leagues/{league_id}", json_data=payload)
        return response.json()

    def delete_league(self, league_id: int) -> dict[str, Any]:
        """Delete a league (admin only)."""
        response = self._request("DELETE", f"/api/leagues/{league_id}")
        return response.json()

    # Auth extras

    def get_me(self) -> dict[str, Any]:
        """Get current authenticated user info."""
        response = self._request("GET", "/api/auth/me")
        return response.json()

    def check_username_available(self, username: str) -> dict[str, Any]:
        """Check if a username is available."""
        response = self._request("GET", f"/api/auth/username-available/{username}")
        return response.json()

    # Profile photos

    def upload_profile_photo(self, slot: str, file_path: str) -> dict[str, Any]:
        """Upload a profile photo to a slot (multipart)."""
        with open(file_path, "rb") as f:
            response = self._request_multipart(
                "POST",
                f"/api/auth/profile/photo/{slot}",
                files={"file": (file_path.split("/")[-1], f)},
            )
        return response.json()

    def delete_profile_photo(self, slot: str) -> dict[str, Any]:
        """Delete a profile photo from a slot."""
        response = self._request("DELETE", f"/api/auth/profile/photo/{slot}")
        return response.json()

    def set_profile_photo_slot(self, slot: str) -> dict[str, Any]:
        """Set the active profile photo slot."""
        response = self._request("PUT", "/api/auth/profile/photo/profile-slot", json_data={"slot": slot})
        return response.json()

    # Profile customization

    def update_player_customization(self, customization: PlayerCustomization) -> dict[str, Any]:
        """Update player customization settings."""
        response = self._request(
            "PUT", "/api/auth/profile/customization", json_data=customization.model_dump(exclude_none=True)
        )
        return response.json()

    # Player history

    def get_player_history(self) -> list[dict[str, Any]]:
        """Get current user's player history."""
        response = self._request("GET", "/api/auth/profile/history")
        return response.json()

    def get_current_team_assignment(self) -> dict[str, Any]:
        """Get current team assignment for the authenticated player."""
        response = self._request("GET", "/api/auth/profile/history/current")
        return response.json()

    def get_all_current_teams(self) -> list[dict[str, Any]]:
        """Get all current team assignments for the authenticated player."""
        response = self._request("GET", "/api/auth/profile/teams/current")
        return response.json()

    def create_player_history(self, history: PlayerHistoryCreate) -> dict[str, Any]:
        """Create a player history entry."""
        response = self._request("POST", "/api/auth/profile/history", json_data=history.model_dump(exclude_none=True))
        return response.json()

    def update_player_history(self, history_id: int, history: PlayerHistoryUpdate) -> dict[str, Any]:
        """Update a player history entry."""
        response = self._request(
            "PUT", f"/api/auth/profile/history/{history_id}", json_data=history.model_dump(exclude_none=True)
        )
        return response.json()

    def delete_player_history(self, history_id: int) -> dict[str, Any]:
        """Delete a player history entry."""
        response = self._request("DELETE", f"/api/auth/profile/history/{history_id}")
        return response.json()

    # Admin user profile

    def admin_update_user_profile(self, profile: UserProfileUpdate) -> dict[str, Any]:
        """Update a user profile (admin only)."""
        response = self._request("PUT", "/api/auth/users/profile", json_data=profile.model_dump(exclude_none=True))
        return response.json()

    # Admin player management

    def get_admin_players(self, **params: Any) -> list[dict[str, Any]]:
        """Get players list (admin only)."""
        response = self._request("GET", "/api/admin/players", params=params or None)
        return response.json()

    def update_admin_player(self, player_id: int, update: AdminPlayerUpdate) -> dict[str, Any]:
        """Update a player (admin only)."""
        response = self._request(
            "PUT", f"/api/admin/players/{player_id}", json_data=update.model_dump(exclude_none=True)
        )
        return response.json()

    def add_admin_player_team(self, player_id: int, assignment: AdminPlayerTeamAssignment) -> dict[str, Any]:
        """Assign a player to a team (admin only)."""
        response = self._request(
            "POST", f"/api/admin/players/{player_id}/teams", json_data=assignment.model_dump(exclude_none=True)
        )
        return response.json()

    def end_admin_player_team(self, history_id: int) -> dict[str, Any]:
        """End a player's team assignment (admin only)."""
        response = self._request("PUT", f"/api/admin/players/teams/{history_id}/end")
        return response.json()

    # Team roster

    def get_team_roster(self, team_id: int, season_id: int | None = None) -> dict[str, Any]:
        """Get team roster for a season."""
        params = {}
        if season_id is not None:
            params["season_id"] = season_id
        response = self._request("GET", f"/api/teams/{team_id}/roster", params=params or None)
        return response.json()

    def create_roster_entry(self, team_id: int, entry: RosterPlayerCreate) -> dict[str, Any]:
        """Create a roster entry for a team."""
        response = self._request("POST", f"/api/teams/{team_id}/roster", json_data=entry.model_dump(exclude_none=True))
        return response.json()

    def bulk_create_roster(self, team_id: int, bulk: BulkRosterCreate) -> dict[str, Any]:
        """Bulk create roster entries for a team."""
        response = self._request(
            "POST", f"/api/teams/{team_id}/roster/bulk", json_data=bulk.model_dump(exclude_none=True)
        )
        return response.json()

    def update_roster_entry(self, team_id: int, player_id: int, update: RosterPlayerUpdate) -> dict[str, Any]:
        """Update a roster entry."""
        response = self._request(
            "PUT", f"/api/teams/{team_id}/roster/{player_id}", json_data=update.model_dump(exclude_none=True)
        )
        return response.json()

    def update_jersey_number(self, team_id: int, player_id: int, update: JerseyNumberUpdate) -> dict[str, Any]:
        """Update a player's jersey number."""
        response = self._request(
            "PUT", f"/api/teams/{team_id}/roster/{player_id}/number", json_data=update.model_dump(exclude_none=True)
        )
        return response.json()

    def bulk_renumber_roster(self, team_id: int, renumber: BulkRenumberRequest) -> dict[str, Any]:
        """Bulk renumber roster entries."""
        response = self._request(
            "POST", f"/api/teams/{team_id}/roster/renumber", json_data=renumber.model_dump(exclude_none=True)
        )
        return response.json()

    def delete_roster_entry(self, team_id: int, player_id: int) -> dict[str, Any]:
        """Delete a roster entry."""
        response = self._request("DELETE", f"/api/teams/{team_id}/roster/{player_id}")
        return response.json()

    # Team players & stats

    def get_team_players(self, team_id: int) -> list[dict[str, Any]]:
        """Get all players for a team."""
        response = self._request("GET", f"/api/teams/{team_id}/players")
        return response.json()

    def get_team_stats(
        self,
        team_id: int,
        season_id: int | None = None,
        match_type_id: int | list[int] | None = None,
        age_group_id: int | None = None,
        rated_tournaments: bool = False,
    ) -> dict[str, Any]:
        """Get team stats.

        match_type_id narrows to a competition, or a list to total several
        (SB-433, SB-1599); age_group_id to one
        age group's players (SB-1258). Omit either for all.
        rated_tournaments adds the MLS NEXT events to match_type_id, or
        returns only those when match_type_id is omitted (SB-2200).
        """
        params = {}
        if season_id is not None:
            params["season_id"] = season_id
        if match_type_id is not None:
            params["match_type_id"] = match_type_id
        if age_group_id is not None:
            params["age_group_id"] = age_group_id
        if rated_tournaments:
            params["rated_tournaments"] = True
        response = self._request("GET", f"/api/teams/{team_id}/stats", params=params or None)
        return response.json()

    def get_match_types(self) -> list[dict[str, Any]]:
        """Get the competition vocabulary (League, Friendly, Tournament, ...)."""
        response = self._request("GET", "/api/match-types")
        return response.json()

    # Team match types

    def add_team_match_type(self, team_id: int, match_type_id: int, age_group_id: int) -> dict[str, Any]:
        """Add a match type to a team."""
        response = self._request(
            "POST",
            f"/api/teams/{team_id}/match-types",
            json_data={"match_type_id": match_type_id, "age_group_id": age_group_id},
        )
        return response.json()

    def delete_team_match_type(self, team_id: int, match_type_id: int, age_group_id: int) -> dict[str, Any]:
        """Remove a match type from a team."""
        response = self._request("DELETE", f"/api/teams/{team_id}/match-types/{match_type_id}/{age_group_id}")
        return response.json()

    # Match live

    def get_live_matches(self) -> list[dict[str, Any]]:
        """Get all currently live matches."""
        response = self._request("GET", "/api/matches/live")
        return response.json()

    def get_live_match_state(self, match_id: int) -> dict[str, Any]:
        """Get live state for a match."""
        response = self._request("GET", f"/api/matches/{match_id}/live")
        return response.json()

    def update_match_clock(self, match_id: int, clock: LiveMatchClock) -> dict[str, Any]:
        """Update the match clock."""
        response = self._request(
            "POST", f"/api/matches/{match_id}/live/clock", json_data=clock.model_dump(exclude_none=True)
        )
        return response.json()

    def reopen_match(self, match_id: int) -> dict[str, Any]:
        """Reopen a match that was ended by mistake."""
        response = self._request("POST", f"/api/matches/{match_id}/live/reopen")
        return response.json()

    def post_goal(self, match_id: int, goal: GoalEvent) -> dict[str, Any]:
        """Record a goal event."""
        response = self._request(
            "POST", f"/api/matches/{match_id}/live/goal", json_data=goal.model_dump(exclude_none=True)
        )
        return response.json()

    def post_message(self, match_id: int, message: MessageEvent) -> dict[str, Any]:
        """Post a match message event."""
        response = self._request(
            "POST", f"/api/matches/{match_id}/live/message", json_data=message.model_dump(exclude_none=True)
        )
        return response.json()

    def delete_match_event(self, match_id: int, event_id: int) -> dict[str, Any]:
        """Delete a match event."""
        response = self._request("DELETE", f"/api/matches/{match_id}/live/events/{event_id}")
        return response.json()

    def record_shootout(self, match_id: int, shootout: dict[str, Any], dry_run: bool = True) -> dict[str, Any]:
        """Record a whole penalty shootout on a finished match (SB-2129)."""
        response = self._request(
            "PUT",
            f"/api/matches/{match_id}/shootout",
            json_data=shootout,
            params={"dry_run": str(dry_run).lower()},
        )
        return response.json()

    def get_match_events(self, match_id: int) -> list[dict[str, Any]]:
        """Get all events for a match."""
        response = self._request("GET", f"/api/matches/{match_id}/live/events")
        return response.json()

    # Match lineup

    def get_lineup(self, match_id: int, team_id: int) -> dict[str, Any]:
        """Get lineup for a team in a match."""
        response = self._request("GET", f"/api/matches/{match_id}/lineup/{team_id}")
        return response.json()

    def save_lineup(self, match_id: int, team_id: int, lineup: LineupSave) -> dict[str, Any]:
        """Save lineup for a team in a match."""
        response = self._request(
            "PUT", f"/api/matches/{match_id}/lineup/{team_id}", json_data=lineup.model_dump(exclude_none=True)
        )
        return response.json()

    # Match operations

    def submit_match_async(self, submission: MatchSubmissionData) -> dict[str, Any]:
        """Submit a match asynchronously via message queue."""
        response = self._request("POST", "/api/matches/submit", json_data=submission.model_dump(exclude_none=True))
        return response.json()

    def get_task_status(self, task_id: str) -> dict[str, Any]:
        """Get the status of an async task."""
        response = self._request("GET", f"/api/matches/task/{task_id}")
        return response.json()

    # Team mappings

    def create_team_mapping(self, team_id: int, age_group_id: int, division_id: int) -> dict[str, Any]:
        """Create a team mapping."""
        response = self._request(
            "POST",
            "/api/team-mappings",
            json_data={"team_id": team_id, "age_group_id": age_group_id, "division_id": division_id},
        )
        return response.json()

    def delete_team_mapping(self, team_id: int, age_group_id: int, division_id: int) -> dict[str, Any]:
        """Delete a team mapping."""
        response = self._request("DELETE", f"/api/team-mappings/{team_id}/{age_group_id}/{division_id}")
        return response.json()

    # Division guests (SB-1598)

    def list_division_guests(self, season_id: int, age_group_id: int | None = None) -> list[dict[str, Any]]:
        """Teams hidden from a table this season."""
        params: dict[str, Any] = {"season_id": season_id}
        if age_group_id:
            params["age_group_id"] = age_group_id
        response = self._request("GET", "/api/admin/division-guests", params=params)
        return response.json()

    def add_division_guest(
        self, team_id: int, division_id: int, age_group_id: int, season_id: int, reason: str
    ) -> dict[str, Any]:
        """Hide a team from one table; its matches still count for opponents."""
        response = self._request(
            "POST",
            "/api/admin/division-guests",
            json_data={
                "team_id": team_id,
                "division_id": division_id,
                "age_group_id": age_group_id,
                "season_id": season_id,
                "reason": reason,
            },
        )
        return response.json()

    def remove_division_guest(self, guest_id: int) -> dict[str, Any]:
        """Give a team its table row back."""
        response = self._request("DELETE", f"/api/admin/division-guests/{guest_id}")
        return response.json()

    # Instagram handles and hashtags (SB-2037). kind: clubs, teams, tournaments, leagues.

    def get_instagram_tags(self, kind: str, entity_id: int) -> dict[str, Any]:
        """An entity's Instagram handle and hashtags. Admin only."""
        response = self._request("GET", f"/api/admin/{kind}/{entity_id}/instagram")
        return response.json()

    def set_instagram_tags(self, kind: str, entity_id: int, **fields: Any) -> dict[str, Any]:
        """Set instagram_handle and/or instagram_hashtags; omitted = unchanged. Admin only."""
        response = self._request("PATCH", f"/api/admin/{kind}/{entity_id}/instagram", json_data=fields)
        return response.json()

    def post_instagram_carousel(
        self, paths: list[str], caption: str, *, dry_run: bool = True, fingerprint: str | None = None
    ) -> dict[str, Any]:
        """Check (dry run) or publish a carousel from local images (SB-2035). Admin only."""
        files = [("files", (Path(p).name, Path(p).read_bytes())) for p in paths]
        data: dict[str, Any] = {"caption": caption, "dry_run": "true" if dry_run else "false"}
        if fingerprint:
            data["fingerprint"] = fingerprint
        response = self._request_multipart("POST", "/api/admin/instagram/carousel", files=files, data=data)
        return response.json()

    def post_instagram_reel(
        self, path: str, caption: str, *, dry_run: bool = True, fingerprint: str | None = None
    ) -> dict[str, Any]:
        """Check (dry run) or publish a Reel from a local MP4 (SB-2179). Admin only.

        A real post waits while Meta processes the video (up to five minutes),
        so it gets a longer timeout than the client's default.
        """
        files = [("file", (Path(path).name, Path(path).read_bytes(), "video/mp4"))]
        data: dict[str, Any] = {"caption": caption, "dry_run": "true" if dry_run else "false"}
        if fingerprint:
            data["fingerprint"] = fingerprint
        response = self._request_multipart(
            "POST", "/api/admin/instagram/reel", files=files, data=data, timeout=None if dry_run else 360.0
        )
        return response.json()

    # Club logo

    def upload_club_logo(self, club_id: int, file_path: str) -> dict[str, Any]:
        """Upload a club logo (multipart)."""
        with open(file_path, "rb") as f:
            response = self._request_multipart(
                "POST",
                f"/api/clubs/{club_id}/logo",
                files={"file": (file_path.split("/")[-1], f)},
            )
        return response.json()

    def upload_tournament_logo(self, tournament_id: int, file_path: str) -> dict[str, Any]:
        """Upload a tournament logo (multipart). Admin only."""
        with open(file_path, "rb") as f:
            response = self._request_multipart(
                "POST",
                f"/api/admin/tournaments/{tournament_id}/logo",
                files={"file": (file_path.split("/")[-1], f)},
            )
        return response.json()

    # Player stats

    def get_my_player_stats(self, season_id: int | None = None) -> dict[str, Any]:
        """Get current user's player stats."""
        params = {}
        if season_id is not None:
            params["season_id"] = season_id
        response = self._request("GET", "/api/me/player-stats", params=params or None)
        return response.json()

    def get_player_profile(self, user_id: str) -> dict[str, Any]:
        """Get a player's public profile."""
        response = self._request("GET", f"/api/players/{user_id}/profile")
        return response.json()

    def get_roster_player_stats(self, player_id: int, season_id: int | None = None) -> dict[str, Any]:
        """Get stats for a roster player."""
        params = {}
        if season_id is not None:
            params["season_id"] = season_id
        response = self._request("GET", f"/api/roster/{player_id}/stats", params=params or None)
        return response.json()

    # Leaderboards

    def get_goals_leaderboard(self, **params: Any) -> list[dict[str, Any]]:
        """Get the goals leaderboard."""
        response = self._request("GET", "/api/leaderboards/goals", params=params or None)
        return response.json()

    # Invite requests

    def create_invite_request(self, request: InviteRequestCreate) -> dict[str, Any]:
        """Submit a public invite request."""
        response = self._request("POST", "/api/invite-requests", json_data=request.model_dump(exclude_none=True))
        return response.json()

    def list_invite_requests(
        self,
        status: str | None = None,
        limit: int | None = None,
        offset: int | None = None,
        ios_beta: bool | None = None,
    ) -> list[dict[str, Any]]:
        """List invite requests (admin only)."""
        params: dict[str, Any] = {}
        if status is not None:
            params["status"] = status
        if ios_beta is not None:
            params["ios_beta"] = str(ios_beta).lower()
        if limit is not None:
            params["limit"] = limit
        if offset is not None:
            params["offset"] = offset
        response = self._request("GET", "/api/invite-requests", params=params or None)
        return response.json()

    def get_invite_request_stats(self) -> dict[str, Any]:
        """Get invite request statistics (admin only)."""
        response = self._request("GET", "/api/invite-requests/stats")
        return response.json()

    def get_invite_request(self, request_id: str) -> dict[str, Any]:
        """Get a specific invite request (admin only)."""
        response = self._request("GET", f"/api/invite-requests/{request_id}")
        return response.json()

    def update_invite_request_status(self, request_id: str, update: InviteRequestStatusUpdate) -> dict[str, Any]:
        """Update invite request status (admin only)."""
        response = self._request(
            "PUT", f"/api/invite-requests/{request_id}/status", json_data=update.model_dump(exclude_none=True)
        )
        return response.json()

    def delete_invite_request(self, request_id: str) -> dict[str, Any]:
        """Delete an invite request (admin only)."""
        response = self._request("DELETE", f"/api/invite-requests/{request_id}")
        return response.json()

    # Channel access requests

    def get_my_channel_request(self) -> dict[str, Any]:
        """Get the current user's channel access request."""
        response = self._request("GET", "/api/channel-requests/me")
        return response.json()

    def create_channel_request(self, request: ChannelAccessRequestCreate) -> dict[str, Any]:
        """Submit or update a channel access request (logged-in users)."""
        response = self._request("POST", "/api/channel-requests", json_data=request.model_dump(exclude_none=True))
        return response.json()

    def list_channel_requests(
        self,
        status: str | None = None,
        platform: str | None = None,
        team_id: int | None = None,
        limit: int | None = None,
        offset: int | None = None,
    ) -> list[dict[str, Any]]:
        """List channel access requests (admin/club_manager only)."""
        params: dict[str, Any] = {}
        if status:
            params["status"] = status
        if platform:
            params["platform"] = platform
        if team_id:
            params["team_id"] = team_id
        if limit is not None:
            params["limit"] = limit
        if offset is not None:
            params["offset"] = offset
        response = self._request("GET", "/api/channel-requests", params=params)
        return response.json()

    def get_channel_request_stats(self) -> dict[str, Any]:
        """Get channel access request statistics (admin/club_manager only)."""
        response = self._request("GET", "/api/channel-requests/stats")
        return response.json()

    def get_channel_request(self, request_id: str) -> dict[str, Any]:
        """Get a specific channel access request (admin/club_manager only)."""
        response = self._request("GET", f"/api/channel-requests/{request_id}")
        return response.json()

    def update_channel_request_status(self, request_id: str, update: ChannelAccessStatusUpdate) -> dict[str, Any]:
        """Update per-platform status on a channel access request (admin/club_manager only)."""
        response = self._request(
            "PUT",
            f"/api/channel-requests/{request_id}/status",
            json_data=update.model_dump(exclude_none=True),
        )
        return response.json()

    def delete_channel_request(self, request_id: str) -> dict[str, Any]:
        """Delete a channel access request (admin only)."""
        response = self._request("DELETE", f"/api/channel-requests/{request_id}")
        return response.json()

    # Playoffs

    def get_playoff_bracket(self, league_id: int, season_id: int, age_group_id: int) -> dict[str, Any]:
        """Get playoff bracket for a league/season/age group."""
        params = {"league_id": league_id, "season_id": season_id, "age_group_id": age_group_id}
        response = self._request("GET", "/api/playoffs/bracket", params=params)
        return response.json()

    def advance_playoff_winner(self, request: AdvanceWinnerRequest) -> dict[str, Any]:
        """Advance the winner of a completed bracket slot (team manager or admin)."""
        response = self._request("POST", "/api/playoffs/advance", json_data=request.model_dump())
        return response.json()

    def generate_playoff_bracket(self, request: GenerateBracketRequest) -> dict[str, Any]:
        """Generate playoff brackets from current standings (admin only)."""
        response = self._request("POST", "/api/admin/playoffs/generate", json_data=request.model_dump())
        return response.json()

    def advance_playoff_winner_admin(self, request: AdvanceWinnerRequest) -> dict[str, Any]:
        """Advance the winner of a completed bracket slot (admin only)."""
        response = self._request("POST", "/api/admin/playoffs/advance", json_data=request.model_dump())
        return response.json()

    def delete_playoff_bracket(self, league_id: int, season_id: int, age_group_id: int) -> dict[str, Any]:
        """Delete an entire playoff bracket and its matches (admin only)."""
        params = {"league_id": league_id, "season_id": season_id, "age_group_id": age_group_id}
        response = self._request("DELETE", "/api/admin/playoffs/bracket", params=params)
        return response.json()

    # Tournaments

    def get_active_tournaments(self) -> list[dict[str, Any]]:
        """Get all active tournaments (requires login)."""
        response = self._request("GET", "/api/tournaments")
        return response.json()

    def lookup_team(self, name: str) -> dict[str, Any]:
        """Look up a team by name and return exact + similar matches without creating (admin only).

        Returns:
            {"exact": team | None, "similar": [team, ...]}
        """
        response = self._request("GET", "/api/admin/teams/lookup", params={"name": name})
        return response.json()

    def create_tournament(self, tournament: TournamentCreate) -> dict[str, Any]:
        """Create a new tournament (admin only)."""
        response = self._request("POST", "/api/admin/tournaments", json_data=tournament.model_dump())
        return response.json()

    def get_tournament(self, tournament_id: int) -> dict[str, Any]:
        """Get tournament detail including its matches (requires login).

        The returned dict has a ``matches`` list; each match carries ``id``,
        ``home_team``/``away_team`` (with ``name``), scores, penalty scores,
        ``match_status`` and ``tournament_round`` — enough to map a screenshot
        row to an existing match for updates.
        """
        response = self._request("GET", f"/api/tournaments/{tournament_id}")
        return response.json()

    def get_tournament_matches(
        self,
        tournament_id: int,
        *,
        age_group_id: int | None = None,
        group: str | None = None,
        round: str | None = None,
        on_date: str | None = None,
        stage: str | None = None,
        league: str | None = None,
        limit: int | None = None,
        offset: int | None = None,
    ) -> dict[str, Any]:
        """One page of a tournament's matches, filtered server-side (requires login, SB-1749).

        Returns ``{"matches", "total", "limit", "offset"}``. ``total`` is the
        exact number of matches the filters select, not the page length.
        """
        params = {
            "age_group_id": age_group_id,
            "group": group,
            "round": round,
            "on_date": on_date,
            "stage": stage,
            "league": league,
            "limit": limit,
            "offset": offset,
        }
        response = self._request(
            "GET",
            f"/api/tournaments/{tournament_id}/matches",
            params={k: v for k, v in params.items() if v is not None},
        )
        return response.json()

    def get_tournament_filters(
        self, tournament_id: int, *, age_group_id: int | None = None, on_date: str | None = None
    ) -> dict[str, Any]:
        """The age groups and groups a tournament can be filtered by (requires login, SB-1749).

        ``groups`` is ``[]`` when the age group has none and ``None`` when the
        counts could not be computed; a ``None`` ``matches`` is likewise
        unknown, not zero.
        """
        params = {"age_group_id": age_group_id, "on_date": on_date}
        response = self._request(
            "GET",
            f"/api/tournaments/{tournament_id}/filters",
            params={k: v for k, v in params.items() if v is not None},
        )
        return response.json()

    def search_tournament_teams(self, tournament_id: int, q: str, *, limit: int | None = None) -> list[dict[str, Any]]:
        """Teams in a tournament whose team or club name contains ``q`` (requires login, SB-1870).

        Each is ``{team_id, name, club_id, club_name, logo_url, age_groups,
        league}``; ``league`` is None when the team is in no conference, or in
        both leagues'. A ``q`` under two characters returns ``[]``.
        """
        params = {"q": q, "limit": limit}
        response = self._request(
            "GET",
            f"/api/tournaments/{tournament_id}/teams",
            params={k: v for k, v in params.items() if v is not None},
        )
        return response.json()

    def create_tournament_match(self, tournament_id: int, match: TournamentMatchCreate) -> dict[str, Any]:
        """Add a match to a tournament (admin only)."""
        response = self._request(
            "POST",
            f"/api/admin/tournaments/{tournament_id}/matches",
            json_data=match.model_dump(),
        )
        return response.json()

    def update_tournament_match(
        self, tournament_id: int, match_id: int, match: TournamentMatchUpdate
    ) -> dict[str, Any]:
        """Partially update an existing tournament match (admin only).

        Only the fields set on ``match`` are sent (``exclude_none``), so scores
        and status can be filled in as results come in without disturbing the
        rest of the match. Returns the updated match row.
        """
        response = self._request(
            "PUT",
            f"/api/admin/tournaments/{tournament_id}/matches/{match_id}",
            json_data=match.model_dump(exclude_none=True),
        )
        return response.json()

    def delete_tournament_match(self, tournament_id: int, match_id: int) -> dict[str, Any]:
        """Delete a match from a tournament (admin only).

        The endpoint returns 204 No Content, so there's no JSON body to parse.
        """
        response = self._request(
            "DELETE",
            f"/api/admin/tournaments/{tournament_id}/matches/{match_id}",
        )
        if response.status_code == 204 or not response.content:
            return {"deleted": True, "match_id": match_id}
        return response.json()

    # Tournament Match of the Day (SB-1559)

    def get_motw(self, week_start: str | None = None) -> dict[str, Any]:
        """The Match of the Week for the week containing ``week_start`` (default this week)."""
        params = {"week_start": week_start} if week_start else None
        return self._request("GET", "/api/motw", params=params).json()

    def get_motw_candidates(self, week: str | None = None, limit: int = 5) -> dict[str, Any]:
        """Ranked Match of the Week candidates for a week (admin, SB-1551)."""
        params: dict[str, Any] = {"limit": limit}
        if week:
            params["week"] = week
        return self._request("GET", "/api/admin/motw/candidates", params=params).json()

    def get_leaderboards(
        self, age_group: str, league: str = "Homegrown", season: str | None = None, limit: int = 20
    ) -> dict[str, Any]:
        """Cross-conference stat boards for a league and age group (SB-1781)."""
        params: dict[str, Any] = {"age_group": age_group, "league": league, "limit": limit}
        if season:
            params["season"] = season
        return self._request("GET", "/api/leaderboards", params=params).json()

    def get_power_rating(
        self,
        age_group: str,
        league: str = "Homegrown",
        season: str | None = None,
        view: str | None = None,
        conference: str | None = None,
        listing: str | None = None,
    ) -> dict[str, Any]:
        """The MT Power Rating for a league and age group, from its latest run (SB-1808).

        `listing` "pro_academy": the pro academies' own list (SB-2139)."""
        params: dict[str, Any] = {"age_group": age_group, "league": league}
        for key, value in (("season", season), ("view", view), ("conference", conference), ("listing", listing)):
            if value:
                params[key] = value
        return self._request("GET", "/api/rankings", params=params).json()

    def get_power_rating_team(
        self, team_id: int, age_group: str, league: str = "Homegrown", season: str | None = None
    ) -> dict[str, Any]:
        """One team in the latest Power Rating run: why it moved (SB-1808)."""
        params: dict[str, Any] = {"age_group": age_group, "league": league}
        if season:
            params["season"] = season
        return self._request("GET", f"/api/rankings/teams/{team_id}", params=params).json()

    def get_team_dossier(
        self, team_id: int, age_group_id: int | None = None, for_match_id: int | None = None
    ) -> dict[str, Any]:
        """One team at one age group, inside its own conference tables (SB-1780)."""
        params: dict[str, Any] = {}
        if age_group_id is not None:
            params["age_group_id"] = age_group_id
        if for_match_id is not None:
            params["for_match_id"] = for_match_id
        return self._request("GET", f"/api/teams/{team_id}/dossier", params=params or None).json()

    def get_matchup(self, match_id: int) -> dict[str, Any]:
        """Both teams of one match, each inside its own conference tables (SB-1782)."""
        return self._request("GET", f"/api/matches/{match_id}/matchup").json()

    def get_tournament_motd(
        self,
        tournament_id: int,
        date: str | None = None,
        age_group_id: int | None = None,
        stage: str | None = None,
    ) -> dict[str, Any]:
        """One day's pick (``motd``, null when unpicked) or, without ``date``, every pick (``picks``).

        ``age_group_id`` and ``stage`` name the slot: that age group's (and
        stage's) pick for the day, or only its picks in the list.
        """
        params: dict[str, Any] = {}
        if date:
            params["date"] = date
        if age_group_id is not None:
            params["age_group_id"] = age_group_id
        if stage is not None:
            params["stage"] = stage
        return self._request("GET", f"/api/tournaments/{tournament_id}/motd", params=params or None).json()

    def set_tournament_motd(
        self,
        tournament_id: int,
        match_id: int,
        *,
        match_date: str | None = None,
        age_group_id: int | None = None,
        stage: str | None = None,
        blurb: str | None = None,
        reasons: list[dict[str, Any]] | None = None,
    ) -> dict[str, Any]:
        """Feature a match for its tournament day, age group and stage (admin). ``reasons`` None = not provided."""
        body: dict[str, Any] = {"match_id": match_id}
        if match_date:
            body["match_date"] = match_date
        if age_group_id is not None:
            body["age_group_id"] = age_group_id
        if stage is not None:
            body["stage"] = stage
        if blurb is not None:
            body["blurb"] = blurb
        if reasons is not None:
            body["reasons"] = reasons
        return self._request("POST", f"/api/admin/tournaments/{tournament_id}/motd", json_data=body).json()

    def clear_tournament_motd(
        self, tournament_id: int, match_date: str, age_group_id: int | None = None, stage: str | None = None
    ) -> dict[str, Any]:
        """Unpick a tournament day, or the slots the age group and stage name (admin). Idempotent."""
        params: dict[str, Any] = {}
        if age_group_id is not None:
            params["age_group_id"] = age_group_id
        if stage is not None:
            params["stage"] = stage
        return self._request(
            "DELETE", f"/api/admin/tournaments/{tournament_id}/motd/{match_date}", params=params or None
        ).json()

    # Ingest failures

    def get_ingest_failures(
        self, since: str | None = None, limit: int = 200, kind: str | None = None
    ) -> dict[str, Any]:
        """Names the match ingest could not resolve (admin or service account).

        `kind` (comma-separated) returns only those kinds — the conflict kinds
        (SB-1787) are left out unless named.
        """
        params: dict[str, Any] = {"limit": limit}
        if since:
            params["since"] = since
        if kind:
            params["kind"] = kind
        response = self._request("GET", "/api/admin/ingest-failures", params=params)
        return response.json()

    def resolve_ingest_failure(self, failure_id: int, note: str | None = None) -> dict[str, Any]:
        """Close one ingest failure by hand, recording why (admin only)."""
        response = self._request(
            "PATCH",
            f"/api/admin/ingest-failures/{failure_id}",
            json_data={"note": note},
        )
        return response.json()

    def get_agent_season_matches(
        self,
        season_id: int,
        start_date: str | None = None,
        end_date: str | None = None,
        league_ids: list[int] | None = None,
        page: int = 0,
        page_size: int | None = None,
    ) -> dict[str, Any]:
        """One page of a season's matches for the reconcile (service account). Stop at an empty page."""
        params: dict[str, Any] = {"season_id": season_id, "page": page}
        if start_date:
            params["start_date"] = start_date
        if end_date:
            params["end_date"] = end_date
        if league_ids:
            params["league_ids"] = ",".join(str(i) for i in league_ids)
        if page_size:
            params["page_size"] = page_size
        response = self._request("GET", "/api/agent/season-matches", params=params)
        return response.json()

    # A plan reads every team once and an apply re-checks and writes each
    # action; both outlast the default timeout on a large event.
    INGEST_PLAN_TIMEOUT = 180.0

    def plan_ingest(self, teams: list[dict[str, Any]], brackets: list[dict[str, Any]] | None = None) -> dict[str, Any]:
        """What a tournament's team names resolve to, and proposed fixes. Read-only (admin only)."""
        response = self._request(
            "POST",
            "/api/admin/ingest-plan",
            json_data={"teams": teams, "brackets": brackets},
            timeout=self.INGEST_PLAN_TIMEOUT,
        )
        return response.json()

    def apply_ingest_plan(
        self,
        plan_id: str,
        actions: list[dict[str, Any]],
        database: str | None,
        dry_run: bool = False,
    ) -> dict[str, Any]:
        """Ensure the approved actions of a reviewed ingest plan (admin only).

        `database` is the fingerprint from the plan; the server refuses a plan
        made against another database, or one that does not say.
        """
        response = self._request(
            "POST",
            "/api/admin/ingest-plan/apply",
            json_data={"plan_id": plan_id, "database": database, "actions": actions, "dry_run": dry_run},
            timeout=self.INGEST_PLAN_TIMEOUT,
        )
        return response.json()

    # MT AI gaps

    def get_ai_gaps(self, days: int = 30, tool: str | None = None) -> dict[str, Any]:
        """What MT AI could not answer: not_found and ambiguous tool calls, grouped (admin only)."""
        params: dict[str, Any] = {"days": days}
        if tool:
            params["tool"] = tool
        response = self._request("GET", "/api/admin/ai/gaps", params=params)
        return response.json()

    # Competition coverage

    def get_competition_coverage(self, season_id: int | None = None) -> dict[str, Any]:
        """Which conferences MT is actually receiving fixtures for (admin only)."""
        params: dict[str, Any] = {}
        if season_id:
            params["season_id"] = season_id
        response = self._request("GET", "/api/admin/coverage", params=params)
        return response.json()

    # Cache management

    def get_cache_stats(self) -> dict[str, Any]:
        """Get cache statistics and keys grouped by type (admin only)."""
        response = self._request("GET", "/api/admin/cache")
        return response.json()

    def clear_all_cache(self) -> dict[str, Any]:
        """Clear all DAO cache entries (admin only)."""
        response = self._request("DELETE", "/api/admin/cache")
        return response.json()

    def clear_cache_by_type(self, cache_type: str) -> dict[str, Any]:
        """Clear cache entries for a specific type (admin only)."""
        response = self._request("DELETE", f"/api/admin/cache/{cache_type}")
        return response.json()

    # Version

    def get_version(self) -> dict[str, Any]:
        """Get API version information."""
        response = self._request("GET", "/api/version")
        return response.json()
