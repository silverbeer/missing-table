"""
TSC Journey Tests - Phase 99: Cleanup.

This phase cleans up all test entities by querying for entities with the
tsc_a_ prefix. This approach is safer than ID-based cleanup because:
- Works across environments (local, prod)
- Doesn't depend on a registry file
- Idempotent - safe to run multiple times

Cleanup order (FK-safe):
1. Matches (depends on teams, seasons, age_groups)
2. Teams (depends on clubs, divisions, age_groups)
3. Club (no dependencies after teams gone)
4. Division (no dependencies after teams gone)
5. League (no dependencies after division gone)
6. Age Group (no dependencies after teams gone)
7. Season (no dependencies after matches gone)

Invitations are cancelled before the users who created them are deleted: a fan
or player invite belongs to the club or team manager, and once that account is
gone nothing can list it again. They used to be left behind entirely — 16 had
accumulated in production by 2026-09-16 (SB-1092). Only the run's own invites
and plain fixtures are touched: the admin is the real admin (SB-1962).

Authentication borrows the journey run's token (tests/fixtures/tsc/session.py).
Logging in again is what broke this: login is 5 per minute per IP and the run
had already spent it, so every phase here failed with 429 and deleted nothing.

Run: pytest tests/tsc/test_99_cleanup.py -v
"""

import os

import pytest

from api_client.exceptions import APIError, NotFoundError
from tests.fixtures.tsc import EntityRegistry, TSCClient, TSCConfig, is_journey_invite


class TestCleanup:
    """Phase 99: Clean up all test entities by name prefix."""

    # Class-level auth state
    _admin_credentials: tuple[str, str] | None = None
    _is_authenticated: bool = False

    def _ensure_authenticated(
        self,
        tsc_client: TSCClient,
        existing_admin_credentials: tuple[str, str] | None = None,
    ) -> None:
        """
        Ensure the client is authenticated.

        Re-authenticates if needed. This handles cases where auth state
        is lost between tests due to fixture lifecycle issues.
        """
        # Store credentials on first call
        if existing_admin_credentials:
            TestCleanup._admin_credentials = existing_admin_credentials

        # Check if we have a valid token
        if tsc_client.client._access_token:
            return

        # Borrow the journey run's token before spending the login budget.
        borrowed = tsc_client.adopt_saved_session()
        if borrowed:
            print(f"\n🎫 Using the session saved by the journey run ({borrowed})")
            return

        # Need to re-authenticate
        if TestCleanup._admin_credentials:
            username, password = TestCleanup._admin_credentials
            print(f"\n🔐 Re-authenticating as {username}...")
            tsc_client.login(username, password)
        else:
            # Try environment variables as fallback
            username = os.getenv("TSC_EXISTING_ADMIN_USERNAME", "tom")
            password = os.getenv("TSC_EXISTING_ADMIN_PASSWORD", "tom123!")
            print(f"\n🔐 Authenticating as {username} (from env)...")
            tsc_client.login(username, password)

    def test_01_login_admin(
        self,
        tsc_client: TSCClient,
        existing_admin_credentials: tuple[str, str],
    ):
        """Login as admin for cleanup operations."""
        username, password = existing_admin_credentials
        result = tsc_client.login(username, password)

        # Store credentials for re-auth if needed
        TestCleanup._admin_credentials = existing_admin_credentials
        TestCleanup._is_authenticated = True

        assert "access_token" in result or "session" in result
        print(f"Logged in as admin: {username}")

    def test_01b_cancel_invitations(
        self,
        tsc_client: TSCClient,
        entity_registry: EntityRegistry,
        tsc_config: TSCConfig,
        existing_admin_credentials: tuple[str, str],
    ):
        """Cancel every invitation this run created, plus earlier runs' leftovers.

        First, because an invitation belongs to whoever created it: fan and
        player invites are the club and team manager's, and those accounts are
        deleted in phase 08b. Cancel them after that and they are unreachable —
        which is how 16 of them accumulated in production (SB-1092).

        Leftovers are only the admin's pending invites that are plainly journey
        fixtures (`is_journey_invite`). The admin is the real admin, so the rest
        are invitations to real people: cancelling "everything pending" killed
        three of them in production on 2026-11-28 (SB-1962).
        """
        self._ensure_authenticated(tsc_client, existing_admin_credentials)

        invite_ids = list(entity_registry.get_pending_invite_ids())
        try:
            for invite in tsc_client.client.get_my_invites(status="pending"):
                if invite.get("id") and invite["id"] not in invite_ids and is_journey_invite(invite, tsc_config.prefix):
                    invite_ids.append(invite["id"])
        except APIError as e:
            print(f"  Could not list the admin's invites: {e}")

        print(f"\nCancelling {len(invite_ids)} invitation(s)...")
        cancelled = 0
        failed = 0
        for invite_id in invite_ids:
            try:
                tsc_client.cancel_invite(invite_id)
                cancelled += 1
            except NotFoundError:
                cancelled += 1  # already gone
            except Exception as e:
                print(f"  Failed to cancel invite {invite_id}: {e}")
                failed += 1

        for invite in entity_registry.invites:
            invite["status"] = "cancelled"

        print(f"Cancelled {cancelled} invitations, {failed} failed")

    def test_02_find_and_delete_matches(
        self,
        tsc_client: TSCClient,
        tsc_config: TSCConfig,
        existing_admin_credentials: tuple[str, str],
    ):
        """Find and delete all matches involving tsc_a_ teams."""
        self._ensure_authenticated(tsc_client, existing_admin_credentials)
        prefix = tsc_config.prefix

        # First find teams with our prefix
        print(f"\nFinding teams with prefix '{prefix}'...")
        all_teams = tsc_client.get_teams()
        tsc_teams = [t for t in all_teams if (t.get("name") or "").startswith(prefix)]
        team_ids = [t["id"] for t in tsc_teams]

        if not team_ids:
            print("No teams found with prefix - skipping match cleanup")
            return

        print(f"Found {len(tsc_teams)} teams: {[t['name'] for t in tsc_teams]}")

        # Find matches involving these teams
        print("\nFinding matches involving these teams...")
        all_matches = tsc_client.get_matches()
        tsc_matches = [m for m in all_matches if m.get("home_team_id") in team_ids or m.get("away_team_id") in team_ids]

        print(f"Found {len(tsc_matches)} matches to delete")

        # Delete matches
        deleted = 0
        failed = 0
        for match in tsc_matches:
            try:
                tsc_client.delete_match(match["id"])
                deleted += 1
                print(f"  Deleted match: {match['id']}")
            except NotFoundError:
                print(f"  Match {match['id']} not found (already deleted?)")
                deleted += 1
            except Exception as e:
                print(f"  Failed to delete match {match['id']}: {e}")
                failed += 1

        print(f"\nDeleted {deleted} matches, {failed} failed")

    def test_03_find_and_delete_teams(
        self,
        tsc_client: TSCClient,
        tsc_config: TSCConfig,
        existing_admin_credentials: tuple[str, str],
    ):
        """Find and delete all teams with tsc_a_ prefix."""
        self._ensure_authenticated(tsc_client, existing_admin_credentials)
        prefix = tsc_config.prefix

        print(f"\nFinding teams with prefix '{prefix}'...")
        all_teams = tsc_client.get_teams()
        tsc_teams = [t for t in all_teams if (t.get("name") or "").startswith(prefix)]

        print(f"Found {len(tsc_teams)} teams to delete")

        deleted = 0
        failed = 0
        for team in tsc_teams:
            try:
                tsc_client.delete_team(team["id"])
                deleted += 1
                print(f"  Deleted team: {team['name']} (ID: {team['id']})")
            except NotFoundError:
                print(f"  Team {team['name']} not found (already deleted?)")
                deleted += 1
            except Exception as e:
                print(f"  Failed to delete team {team['name']}: {e}")
                failed += 1

        print(f"\nDeleted {deleted} teams, {failed} failed")

    def test_04_find_and_delete_clubs(
        self,
        tsc_client: TSCClient,
        tsc_config: TSCConfig,
        existing_admin_credentials: tuple[str, str],
    ):
        """Find and delete all clubs with tsc_a_ prefix."""
        self._ensure_authenticated(tsc_client, existing_admin_credentials)
        prefix = tsc_config.prefix

        print(f"\nFinding clubs with prefix '{prefix}'...")
        all_clubs = tsc_client.get_clubs()
        tsc_clubs = [c for c in all_clubs if (c.get("name") or "").startswith(prefix)]

        print(f"Found {len(tsc_clubs)} clubs to delete")

        deleted = 0
        failed = 0
        for club in tsc_clubs:
            try:
                tsc_client.delete_club(club["id"])
                deleted += 1
                print(f"  Deleted club: {club['name']} (ID: {club['id']})")
            except NotFoundError:
                print(f"  Club {club['name']} not found (already deleted?)")
                deleted += 1
            except Exception as e:
                print(f"  Failed to delete club {club['name']}: {e}")
                failed += 1

        print(f"\nDeleted {deleted} clubs, {failed} failed")

    def test_05_find_and_delete_divisions(
        self,
        tsc_client: TSCClient,
        tsc_config: TSCConfig,
        existing_admin_credentials: tuple[str, str],
    ):
        """Find and delete all divisions with tsc_a_ prefix."""
        self._ensure_authenticated(tsc_client, existing_admin_credentials)
        prefix = tsc_config.prefix

        print(f"\nFinding divisions with prefix '{prefix}'...")
        all_divisions = tsc_client.get_divisions()
        tsc_divisions = [d for d in all_divisions if (d.get("name") or "").startswith(prefix)]

        print(f"Found {len(tsc_divisions)} divisions to delete")

        deleted = 0
        failed = 0
        for division in tsc_divisions:
            try:
                tsc_client.delete_division(division["id"])
                deleted += 1
                print(f"  Deleted division: {division['name']} (ID: {division['id']})")
            except NotFoundError:
                print(f"  Division {division['name']} not found (already deleted?)")
                deleted += 1
            except Exception as e:
                print(f"  Failed to delete division {division['name']}: {e}")
                failed += 1

        print(f"\nDeleted {deleted} divisions, {failed} failed")

    def test_06_find_and_delete_leagues(
        self,
        tsc_client: TSCClient,
        tsc_config: TSCConfig,
        existing_admin_credentials: tuple[str, str],
    ):
        """Find and delete all leagues with tsc_a_ prefix."""
        self._ensure_authenticated(tsc_client, existing_admin_credentials)
        prefix = tsc_config.prefix

        print(f"\nFinding leagues with prefix '{prefix}'...")
        all_leagues = tsc_client.get_leagues()
        tsc_leagues = [lg for lg in all_leagues if (lg.get("name") or "").startswith(prefix)]

        print(f"Found {len(tsc_leagues)} leagues to delete")

        deleted = 0
        failed = 0
        for league in tsc_leagues:
            try:
                tsc_client.delete_league(league["id"])
                deleted += 1
                print(f"  Deleted league: {league['name']} (ID: {league['id']})")
            except NotFoundError:
                print(f"  League {league['name']} not found (already deleted?)")
                deleted += 1
            except Exception as e:
                print(f"  Failed to delete league {league['name']}: {e}")
                failed += 1

        print(f"\nDeleted {deleted} leagues, {failed} failed")

    def test_07_find_and_delete_age_groups(
        self,
        tsc_client: TSCClient,
        tsc_config: TSCConfig,
        existing_admin_credentials: tuple[str, str],
    ):
        """Find and delete all age groups with tsc_a_ prefix."""
        self._ensure_authenticated(tsc_client, existing_admin_credentials)
        prefix = tsc_config.prefix

        print(f"\nFinding age groups with prefix '{prefix}'...")
        all_age_groups = tsc_client.get_age_groups()
        tsc_age_groups = [ag for ag in all_age_groups if (ag.get("name") or "").startswith(prefix)]

        print(f"Found {len(tsc_age_groups)} age groups to delete")

        deleted = 0
        failed = 0
        for age_group in tsc_age_groups:
            try:
                tsc_client.delete_age_group(age_group["id"])
                deleted += 1
                print(f"  Deleted age group: {age_group['name']} (ID: {age_group['id']})")
            except NotFoundError:
                print(f"  Age group {age_group['name']} not found (already deleted?)")
                deleted += 1
            except Exception as e:
                print(f"  Failed to delete age group {age_group['name']}: {e}")
                failed += 1

        print(f"\nDeleted {deleted} age groups, {failed} failed")

    def test_08_find_and_delete_seasons(
        self,
        tsc_client: TSCClient,
        tsc_config: TSCConfig,
        existing_admin_credentials: tuple[str, str],
    ):
        """Find and delete all seasons with tsc_a_ prefix."""
        self._ensure_authenticated(tsc_client, existing_admin_credentials)
        prefix = tsc_config.prefix

        print(f"\nFinding seasons with prefix '{prefix}'...")
        all_seasons = tsc_client.get_seasons()
        tsc_seasons = [s for s in all_seasons if (s.get("name") or "").startswith(prefix)]

        print(f"Found {len(tsc_seasons)} seasons to delete")

        deleted = 0
        failed = 0
        for season in tsc_seasons:
            try:
                tsc_client.delete_season(season["id"])
                deleted += 1
                print(f"  Deleted season: {season['name']} (ID: {season['id']})")
            except NotFoundError:
                print(f"  Season {season['name']} not found (already deleted?)")
                deleted += 1
            except Exception as e:
                print(f"  Failed to delete season {season['name']}: {e}")
                failed += 1

        print(f"\nDeleted {deleted} seasons, {failed} failed")

    def test_08b_find_and_delete_users(
        self,
        tsc_client: TSCClient,
        tsc_config: TSCConfig,
        existing_admin_credentials: tuple[str, str],
    ):
        """Find and delete all users with tsc_ prefix in username."""
        self._ensure_authenticated(tsc_client, existing_admin_credentials)
        prefix = tsc_config.prefix

        print(f"\nFinding users with prefix '{prefix}' in username...")
        all_users = tsc_client.get_users()
        tsc_users = [u for u in all_users if (u.get("username") or "").startswith(prefix)]

        print(f"Found {len(tsc_users)} users to delete")

        deleted = 0
        failed = 0
        for user in tsc_users:
            username = user.get("username") or "unknown"
            try:
                tsc_client.delete_user(user["id"])
                deleted += 1
                print(f"  Deleted user: {username} (ID: {user['id']})")
            except NotFoundError:
                print(f"  User {username} not found (already deleted?)")
                deleted += 1
            except Exception as e:
                print(f"  Failed to delete user {username}: {e}")
                failed += 1

        print(f"\nDeleted {deleted} users, {failed} failed")

    def test_09_verify_cleanup(
        self,
        tsc_client: TSCClient,
        tsc_config: TSCConfig,
        entity_registry: EntityRegistry,
        existing_admin_credentials: tuple[str, str],
    ):
        """Verify all entities with prefix were cleaned up."""
        self._ensure_authenticated(tsc_client, existing_admin_credentials)
        prefix = tsc_config.prefix

        print(f"\n{'=' * 50}")
        print("CLEANUP VERIFICATION")
        print(f"{'=' * 50}")
        print(f"Prefix: {prefix}")

        # Check each entity type
        issues = []

        teams = [t for t in tsc_client.get_teams() if (t.get("name") or "").startswith(prefix)]
        if teams:
            issues.append(f"Teams remaining: {[t.get('name') for t in teams]}")
        print(f"Teams with prefix: {len(teams)}")

        clubs = [c for c in tsc_client.get_clubs() if (c.get("name") or "").startswith(prefix)]
        if clubs:
            issues.append(f"Clubs remaining: {[c.get('name') for c in clubs]}")
        print(f"Clubs with prefix: {len(clubs)}")

        divisions = [d for d in tsc_client.get_divisions() if (d.get("name") or "").startswith(prefix)]
        if divisions:
            issues.append(f"Divisions remaining: {[d.get('name') for d in divisions]}")
        print(f"Divisions with prefix: {len(divisions)}")

        leagues = [lg for lg in tsc_client.get_leagues() if (lg.get("name") or "").startswith(prefix)]
        if leagues:
            issues.append(f"Leagues remaining: {[lg.get('name') for lg in leagues]}")
        print(f"Leagues with prefix: {len(leagues)}")

        age_groups = [ag for ag in tsc_client.get_age_groups() if (ag.get("name") or "").startswith(prefix)]
        if age_groups:
            issues.append(f"Age groups remaining: {[ag.get('name') for ag in age_groups]}")
        print(f"Age groups with prefix: {len(age_groups)}")

        seasons = [s for s in tsc_client.get_seasons() if (s.get("name") or "").startswith(prefix)]
        if seasons:
            issues.append(f"Seasons remaining: {[s.get('name') for s in seasons]}")
        print(f"Seasons with prefix: {len(seasons)}")

        users = [u for u in tsc_client.get_users() if (u.get("username") or "").startswith(prefix)]
        if users:
            issues.append(f"Users remaining: {[u.get('username') for u in users]}")
        print(f"Users with prefix: {len(users)}")

        # Invitations and matches were never checked here, so verification
        # passed while both piled up in production (SB-1092).
        try:
            pending = [inv for inv in tsc_client.client.get_my_invites(status="pending") if inv.get("id")]
        except APIError as e:
            pending = []
            print(f"Could not list invitations: {e}")
        if pending:
            issues.append(f"Invitations still pending: {len(pending)}")
        print(f"Pending invitations for this admin: {len(pending)}")

        # By id, not by team name: matches carry team ids only, and the teams
        # themselves are gone by now, so a name filter would match nothing and
        # report success no matter what was left behind.
        tracked_match_ids = set(entity_registry.match_ids)
        if entity_registry.playoff_match_id:
            tracked_match_ids.add(entity_registry.playoff_match_id)
        try:
            live_ids = {m.get("id") for m in tsc_client.get_matches()}
            leftover_matches = sorted(tracked_match_ids & live_ids)
        except APIError as e:
            leftover_matches = []
            print(f"Could not list matches: {e}")
        if leftover_matches:
            issues.append(f"Matches remaining: {leftover_matches}")
        print(f"Matches from this run still present: {len(leftover_matches)}")

        if issues:
            print("\n⚠️  Some entities were not cleaned up:")
            for issue in issues:
                print(f"  - {issue}")
            pytest.fail(f"Cleanup incomplete: {len(issues)} entity types still have data")

        print(f"\n✅ All {prefix}* entities cleaned up successfully!")

    def test_10_clear_registry_file(self, entity_registry):
        """Clear the persisted registry file for current environment."""
        from tests.tsc.conftest import clear_entity_registry, get_registry_file

        registry_file = get_registry_file()
        print(f"Registry file: {registry_file.name}")
        clear_entity_registry()
        entity_registry.reset_for_new_run()
        print("Cleared entity registry file for current environment")
