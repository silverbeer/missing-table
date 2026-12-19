"""
Roster Data Access Object.

Handles all database operations related to team rosters (players table):
- Roster CRUD operations
- Jersey number management
- Account linking
- Display name computation
"""

import structlog

from dao.base_dao import BaseDAO, dao_cache, invalidates_cache

logger = structlog.get_logger()

# Cache patterns for invalidation
ROSTER_CACHE_PATTERN = "mt:dao:roster:*"


class RosterDAO(BaseDAO):
    """Data access object for roster (players table) operations."""

    # === Read Operations ===

    @dao_cache("roster:team:{team_id}:season:{season_id}:age:{age_group_id}")
    def get_team_roster(
        self,
        team_id: int,
        season_id: int,
        age_group_id: int | None = None,
    ) -> list[dict]:
        """
        Get all roster entries for a team in a specific season.

        Args:
            team_id: Team ID
            season_id: Season ID
            age_group_id: Optional age group filter (SB-68). When set, only
                players whose `players.age_group_id` matches are returned.
                When None, returns all active roster entries for the team
                regardless of age group (current behavior preserved for
                non-live-match consumers).

        Returns:
            List of player dicts with computed display_name
        """
        try:
            # Use explicit FK relationship to avoid ambiguity with created_by FK
            query = (
                self.client.table("players")
                .select("""
                *,
                user_profile:user_profiles!players_user_profile_id_fkey(
                    id, display_name, first_name, last_name,
                    photo_1_url, photo_2_url, photo_3_url, profile_photo_slot)
            """)
                .eq("team_id", team_id)
                .eq("season_id", season_id)
                .eq("is_active", True)
            )
            if age_group_id is not None:
                query = query.eq("age_group_id", age_group_id)
            response = query.order("jersey_number").execute()

            players = response.data or []
            # Add computed display_name to each player
            return [self._add_display_name(p) for p in players]

        except Exception as e:
            logger.error(
                "roster_get_team_error",
                team_id=team_id,
                season_id=season_id,
                age_group_id=age_group_id,
                error=str(e),
            )
            return []

    def get_squad_rows(self, team_id: int, season_id: int, age_group_id: int | None = None) -> list[dict]:
        """Active squad rows for My Club (SB-2222), without account details.

        Unlike ``get_team_roster`` a failed read raises: an empty list here
        tells the page that nobody has added a squad.
        """
        query = (
            self.client.table("players")
            .select("id, jersey_number, first_name, last_name, positions, user_profile_id")
            .eq("team_id", team_id)
            .eq("season_id", season_id)
            .eq("is_active", True)
        )
        if age_group_id is not None:
            query = query.eq("age_group_id", age_group_id)
        return query.execute().data or []

    def get_player_by_id(self, player_id: int) -> dict | None:
        """
        Get a single roster entry by ID.

        Args:
            player_id: Player ID

        Returns:
            Player dict with computed display_name, or None if not found
        """
        try:
            response = (
                self.client.table("players")
                .select("""
                *,
                user_profile:user_profiles!players_user_profile_id_fkey(
                    id, display_name, first_name, last_name,
                    photo_1_url, photo_2_url, photo_3_url, profile_photo_slot)
            """)
                .eq("id", player_id)
                .execute()
            )

            if response.data and len(response.data) > 0:
                return self._add_display_name(response.data[0])
            return None

        except Exception as e:
            logger.error("roster_get_player_error", player_id=player_id, error=str(e))
            return None

    def get_player_by_jersey(
        self,
        team_id: int,
        season_id: int,
        jersey_number: int,
        age_group_id: int | None = ...,  # sentinel: not passed = any age group
    ) -> dict | None:
        """
        Get the active roster entry by jersey number.

        Soft-deleted rows are ignored: their numbers are reissuable
        (SB-809), so a tombstone must not report the number as taken.

        Args:
            team_id: Team ID
            season_id: Season ID
            jersey_number: Jersey number to look up
            age_group_id: When provided (including None), scope the lookup to
                that age group to match the unique constraint
                (team, season, age_group, jersey). Omit to match any age group
                (legacy behavior).

        Returns:
            Player dict with computed display_name, or None if not found
        """
        try:
            query = (
                self.client.table("players")
                .select("""
                *,
                user_profile:user_profiles!players_user_profile_id_fkey(
                    id, display_name, first_name, last_name,
                    photo_1_url, photo_2_url, photo_3_url, profile_photo_slot)
            """)
                .eq("team_id", team_id)
                .eq("season_id", season_id)
                .eq("jersey_number", jersey_number)
                .eq("is_active", True)
            )
            if age_group_id is not ...:
                if age_group_id is None:
                    query = query.is_("age_group_id", "null")
                else:
                    query = query.eq("age_group_id", age_group_id)
            response = query.execute()

            if response.data and len(response.data) > 0:
                return self._add_display_name(response.data[0])
            return None

        except Exception as e:
            logger.error(
                "roster_get_by_jersey_error",
                team_id=team_id,
                season_id=season_id,
                jersey_number=jersey_number,
                error=str(e),
            )
            return None

    def get_player_by_user_profile_id(
        self,
        user_profile_id: str,
        team_id: int | None = None,
        season_id: int | None = None,
    ) -> dict | None:
        """
        Get roster entry linked to a user profile.

        When team_id and season_id are provided, returns the specific
        player entry for that team/season. Otherwise, returns the most
        recent active player entry.

        Args:
            user_profile_id: User profile ID (UUID)
            team_id: Optional team ID filter
            season_id: Optional season ID filter

        Returns:
            Player dict with computed display_name, or None if not found
        """
        try:
            query = (
                self.client.table("players")
                .select("""
                *,
                user_profile:user_profiles!players_user_profile_id_fkey(
                    id, display_name, first_name, last_name,
                    photo_1_url, photo_2_url, photo_3_url, profile_photo_slot)
            """)
                .eq("user_profile_id", user_profile_id)
                .eq("is_active", True)
            )

            if team_id is not None:
                query = query.eq("team_id", team_id)
            if season_id is not None:
                query = query.eq("season_id", season_id)

            # Order by created_at descending to get most recent
            response = query.order("created_at", desc=True).limit(1).execute()

            if response.data and len(response.data) > 0:
                return self._add_display_name(response.data[0])
            return None

        except Exception as e:
            logger.error(
                "roster_get_by_user_profile_error",
                user_profile_id=user_profile_id,
                team_id=team_id,
                season_id=season_id,
                error=str(e),
            )
            return None

    # === Create Operations ===

    @invalidates_cache(ROSTER_CACHE_PATTERN)
    def create_player(
        self,
        team_id: int,
        season_id: int,
        jersey_number: int,
        first_name: str | None = None,
        last_name: str | None = None,
        positions: list[str] | None = None,
        created_by: str | None = None,
        age_group_id: int | None = None,
    ) -> dict | None:
        """
        Create a new roster entry.

        Args:
            team_id: Team ID
            season_id: Season ID
            jersey_number: Jersey number (1-99, unique per team/season/age group)
            first_name: Optional first name
            last_name: Optional last name
            positions: Optional list of position codes
            created_by: Optional user ID of creator
            age_group_id: Age group for umbrella teams; jersey numbers are
                unique per (team, season, age_group)

        Returns:
            Created player dict, or None on error
        """
        try:
            data = {
                "team_id": team_id,
                "season_id": season_id,
                "jersey_number": jersey_number,
                "is_active": True,
            }
            if first_name:
                data["first_name"] = first_name
            if last_name:
                data["last_name"] = last_name
            if positions:
                data["positions"] = positions
            if created_by:
                data["created_by"] = created_by
            if age_group_id is not None:
                data["age_group_id"] = age_group_id

            response = self.client.table("players").insert(data).execute()

            if response.data and len(response.data) > 0:
                logger.info(
                    "roster_player_created",
                    player_id=response.data[0]["id"],
                    team_id=team_id,
                    jersey_number=jersey_number,
                )
                return self._add_display_name(response.data[0])
            return None

        except Exception as e:
            logger.error("roster_create_error", team_id=team_id, jersey_number=jersey_number, error=str(e))
            return None

    @invalidates_cache(ROSTER_CACHE_PATTERN)
    def bulk_create_players(
        self,
        team_id: int,
        season_id: int,
        players: list[dict],
        created_by: str | None = None,
        age_group_id: int | None = None,
    ) -> list[dict]:
        """
        Create multiple roster entries at once.

        Args:
            team_id: Team ID
            season_id: Season ID
            players: List of dicts with jersey_number, optional first_name, last_name, positions
            created_by: Optional user ID of creator
            age_group_id: Age group applied to every created entry (umbrella
                teams; jersey numbers are unique per team/season/age group)

        Returns:
            List of created player dicts
        """
        try:
            data = []
            for p in players:
                entry = {
                    "team_id": team_id,
                    "season_id": season_id,
                    "jersey_number": p["jersey_number"],
                    "is_active": True,
                }
                if p.get("first_name"):
                    entry["first_name"] = p["first_name"]
                if p.get("last_name"):
                    entry["last_name"] = p["last_name"]
                if p.get("positions"):
                    entry["positions"] = p["positions"]
                if created_by:
                    entry["created_by"] = created_by
                if age_group_id is not None:
                    entry["age_group_id"] = age_group_id
                data.append(entry)

            response = self.client.table("players").insert(data).execute()

            created = response.data or []
            logger.info("roster_bulk_created", team_id=team_id, count=len(created))
            return [self._add_display_name(p) for p in created]

        except Exception as e:
            logger.error("roster_bulk_create_error", team_id=team_id, count=len(players), error=str(e))
            return []

    # === Update Operations ===

    @invalidates_cache(ROSTER_CACHE_PATTERN)
    def update_player(
        self,
        player_id: int,
        first_name: str | None = None,
        last_name: str | None = None,
        positions: list[str] | None = None,
    ) -> dict | None:
        """
        Update a roster entry's name or positions.

        Args:
            player_id: Player ID
            first_name: New first name (None to keep current)
            last_name: New last name (None to keep current)
            positions: New positions (None to keep current)

        Returns:
            Updated player dict, or None on error
        """
        try:
            data = {}
            if first_name is not None:
                data["first_name"] = first_name or None
            if last_name is not None:
                data["last_name"] = last_name or None
            if positions is not None:
                data["positions"] = positions or []

            if not data:
                # Nothing to update
                return self.get_player_by_id(player_id)

            response = self.client.table("players").update(data).eq("id", player_id).execute()

            if response.data and len(response.data) > 0:
                logger.info("roster_player_updated", player_id=player_id)
                return self._add_display_name(response.data[0])
            return None

        except Exception as e:
            logger.error("roster_update_error", player_id=player_id, error=str(e))
            return None

    @invalidates_cache(ROSTER_CACHE_PATTERN)
    def update_jersey_number(
        self,
        player_id: int,
        new_number: int,
    ) -> dict | None:
        """
        Change a player's jersey number.

        Args:
            player_id: Player ID
            new_number: New jersey number (1-99)

        Returns:
            Updated player dict, or None on error (e.g., number already taken)
        """
        try:
            response = self.client.table("players").update({"jersey_number": new_number}).eq("id", player_id).execute()

            if response.data and len(response.data) > 0:
                logger.info("roster_number_updated", player_id=player_id, new_number=new_number)
                return self._add_display_name(response.data[0])
            return None

        except Exception as e:
            logger.error(
                "roster_number_update_error",
                player_id=player_id,
                new_number=new_number,
                error=str(e),
            )
            return None

    @invalidates_cache(ROSTER_CACHE_PATTERN)
    def bulk_renumber(
        self,
        team_id: int,
        season_id: int,
        changes: list[dict],
    ) -> bool:
        """
        Reassign multiple jersey numbers at once.

        Uses negative numbers as temporary placeholders to avoid uniqueness
        constraint violations during swaps.

        Args:
            team_id: Team ID
            season_id: Season ID
            changes: List of dicts with player_id and new_number

        Returns:
            True if successful, False on error
        """
        try:
            # Step 1: Set all affected players to negative numbers (temporary)
            for i, change in enumerate(changes):
                self.client.table("players").update(
                    {
                        "jersey_number": -(i + 1000)  # Negative temp value
                    }
                ).eq("id", change["player_id"]).eq("team_id", team_id).eq("season_id", season_id).execute()

            # Step 2: Set final numbers
            for change in changes:
                self.client.table("players").update({"jersey_number": change["new_number"]}).eq(
                    "id", change["player_id"]
                ).eq("team_id", team_id).eq("season_id", season_id).execute()

            logger.info("roster_bulk_renumbered", team_id=team_id, count=len(changes))
            return True

        except Exception as e:
            logger.error("roster_bulk_renumber_error", team_id=team_id, error=str(e))
            return False

    @invalidates_cache(ROSTER_CACHE_PATTERN)
    def bulk_update_age_group(
        self,
        team_id: int,
        season_id: int,
        player_ids: list[int],
        age_group_id: int,
    ) -> list[dict]:
        """
        Bulk-assign age_group_id to existing roster entries (SB-69).

        The update is scoped to team_id + season_id + the given player_ids, so a
        caller cannot touch rows on another team even by passing foreign ids.

        Args:
            team_id: Team ID (scope guard)
            season_id: Season ID (scope guard)
            player_ids: Player IDs to update (must belong to team/season)
            age_group_id: Age group to assign

        Returns:
            List of updated player dicts with computed display_name
        """
        try:
            response = (
                self.client.table("players")
                .update({"age_group_id": age_group_id})
                .eq("team_id", team_id)
                .eq("season_id", season_id)
                .in_("id", player_ids)
                .execute()
            )

            updated = response.data or []
            logger.info(
                "roster_bulk_age_group_updated",
                team_id=team_id,
                season_id=season_id,
                age_group_id=age_group_id,
                count=len(updated),
            )
            return [self._add_display_name(p) for p in updated]

        except Exception as e:
            logger.error(
                "roster_bulk_age_group_error",
                team_id=team_id,
                season_id=season_id,
                age_group_id=age_group_id,
                error=str(e),
            )
            return []

    @invalidates_cache(ROSTER_CACHE_PATTERN)
    def link_user_to_player(
        self,
        player_id: int,
        user_profile_id: str,
    ) -> dict | None:
        """
        Link an MT account to a roster entry.

        Called when a player accepts an invitation tied to a roster entry.

        Args:
            player_id: Player ID (roster entry)
            user_profile_id: User profile ID to link

        Returns:
            Updated player dict, or None on error
        """
        try:
            response = (
                self.client.table("players").update({"user_profile_id": user_profile_id}).eq("id", player_id).execute()
            )

            if response.data and len(response.data) > 0:
                logger.info("roster_user_linked", player_id=player_id, user_profile_id=user_profile_id)
                # Fetch full player with user_profile data
                return self.get_player_by_id(player_id)
            return None

        except Exception as e:
            logger.error(
                "roster_link_user_error",
                player_id=player_id,
                user_profile_id=user_profile_id,
                error=str(e),
            )
            return None

    def player_has_history(self, player_id: int) -> bool:
        """
        Whether anything in the database depends on this player.

        History is match events (scored, assisted, substituted off), computed
        match stats, a linked user account, or an invitation. A player with any
        of these must be soft-deleted: `player_match_stats` cascades on delete,
        and the two `match_events` assist/sub FKs are ON DELETE NO ACTION, so a
        hard delete would either destroy stats or fail outright.

        Errs on the side of True: if the check itself fails we keep the row.
        """
        try:
            row = self.client.table("players").select("user_profile_id").eq("id", player_id).execute()
            if row.data and row.data[0].get("user_profile_id"):
                return True

            events = (
                self.client.table("match_events")
                .select("id")
                .or_(f"player_id.eq.{player_id},assist_player_id.eq.{player_id},player_out_id.eq.{player_id}")
                .limit(1)
                .execute()
            )
            if events.data:
                return True

            stats = self.client.table("player_match_stats").select("id").eq("player_id", player_id).limit(1).execute()
            if stats.data:
                return True

            invites = self.client.table("invitations").select("id").eq("player_id", player_id).limit(1).execute()
            return bool(invites.data)

        except Exception as e:
            logger.error("roster_history_check_error", player_id=player_id, error=str(e))
            return True

    # === Delete Operations ===

    @invalidates_cache(ROSTER_CACHE_PATTERN)
    def delete_player(self, player_id: int) -> bool:
        """
        Remove a roster entry.

        Soft delete (is_active=false) when the player has history, so goals,
        assists and stats keep pointing at a real row. Hard delete when nothing
        references them - a placeholder that never played leaves no tombstone
        (SB-809).

        Either way the jersey number becomes reissuable: the unique index is
        scoped to active rows.

        Args:
            player_id: Player ID to remove

        Returns:
            True if successful, False on error
        """
        try:
            if not self.player_has_history(player_id):
                return self._hard_delete(player_id)

            response = self.client.table("players").update({"is_active": False}).eq("id", player_id).execute()

            if response.data and len(response.data) > 0:
                logger.info("roster_player_deleted", player_id=player_id, mode="soft")
                return True
            return False

        except Exception as e:
            logger.error("roster_delete_error", player_id=player_id, error=str(e))
            return False

    def _hard_delete(self, player_id: int) -> bool:
        """Permanently remove a roster entry. Caller must invalidate the cache."""
        try:
            self.client.table("players").delete().eq("id", player_id).execute()

            logger.info("roster_player_deleted", player_id=player_id, mode="hard")
            return True

        except Exception as e:
            logger.error("roster_hard_delete_error", player_id=player_id, error=str(e))
            return False

    @invalidates_cache(ROSTER_CACHE_PATTERN)
    def hard_delete_player(self, player_id: int) -> bool:
        """
        Permanently remove a roster entry.

        Use sparingly - delete_player already hard-deletes players with no
        history and soft-deletes the rest.

        Args:
            player_id: Player ID to remove

        Returns:
            True if successful, False on error
        """
        try:
            return self._hard_delete(player_id)

        except Exception as e:
            logger.error("roster_hard_delete_error", player_id=player_id, error=str(e))
            return False

    # === Helper Methods ===

    def _add_display_name(self, player: dict) -> dict:
        """
        Add computed display_name to a player dict.

        Priority:
        1. Linked user's display_name or full name
        2. Roster entry's first_name + last_name
        3. Jersey number only: "#23"

        Args:
            player: Player dict from database

        Returns:
            Player dict with display_name and has_account added
        """
        user_profile = player.get("user_profile")
        has_account = user_profile is not None and user_profile.get("id") is not None

        display_name = None

        # Try linked user's name first
        if has_account:
            if user_profile.get("display_name"):
                display_name = user_profile["display_name"]
            elif user_profile.get("first_name") or user_profile.get("last_name"):
                first = user_profile.get("first_name", "")
                last = user_profile.get("last_name", "")
                display_name = f"{first} {last}".strip()

        # Fall back to roster entry's name
        if not display_name and (player.get("first_name") or player.get("last_name")):
            first = player.get("first_name", "")
            last = player.get("last_name", "")
            display_name = f"{first} {last}".strip()

        # Final fallback: jersey number only
        if not display_name:
            display_name = f"#{player['jersey_number']}"

        player["display_name"] = display_name
        player["has_account"] = has_account

        return player

    @staticmethod
    def get_display_name(player: dict) -> str:
        """
        Static helper to get display name from a player dict.

        Useful when you have a player dict and just need the name.

        Args:
            player: Player dict (may or may not have display_name computed)

        Returns:
            Display name string
        """
        if player.get("display_name"):
            return player["display_name"]

        # Try roster entry name
        if player.get("first_name") or player.get("last_name"):
            return f"{player.get('first_name', '')} {player.get('last_name', '')}".strip()

        # Jersey number only
        return f"#{player.get('jersey_number', '?')}"
