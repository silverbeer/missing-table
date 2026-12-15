"""
Match Event Data Access Object.

Handles all database operations related to live match events including:
- Goals
- Chat messages
- Status changes
- Cleanup of expired messages
"""

from datetime import UTC, datetime

import structlog

from dao.base_dao import BaseDAO

logger = structlog.get_logger()


class MatchEventDAO(BaseDAO):
    """Data access object for match event operations (live match activity stream)."""

    def create_event(
        self,
        match_id: int,
        event_type: str,
        message: str,
        created_by: str | None = None,
        created_by_username: str | None = None,
        team_id: int | None = None,
        player_name: str | None = None,
        player_id: int | None = None,
        match_minute: int | None = None,
        extra_time: int | None = None,
        player_out_id: int | None = None,
        assist_player_id: int | None = None,
        assist_player_name: str | None = None,
        client_event_id: str | None = None,
        position: str | None = None,
        penalty_scored: bool | None = None,
        saved_by_player_id: int | None = None,
        saved_by_player_name: str | None = None,
    ) -> dict | None:
        """Create a new match event.

        Args:
            match_id: The match this event belongs to
            event_type: Type of event ('goal', 'message', 'status_change', 'substitution',
                'red_card', 'yellow_card', 'position_change', 'penalty_kick')
            message: Event message/description
            created_by: UUID of user who created the event
            created_by_username: Username of creator (denormalized for display)
            team_id: Team ID (for goal/substitution events)
            player_name: Player name (for goal events)
            player_id: Player ID from roster (for goal events, player coming on for subs)
            match_minute: Minute when event occurred (e.g., 22 for 22nd minute)
            extra_time: Stoppage/injury time minutes (e.g., 5 for 90+5)
            player_out_id: Player ID being substituted off (for substitution events)
            assist_player_id: Roster player credited with the assist (goal events)
            assist_player_name: Denormalized assister display name
            client_event_id: Client-generated UUID; the unique index on this column
                makes replayed inserts fail so offline sync is exactly-once
            position: Formation position code the player moved to
                (position_change events)
            penalty_scored: Whether a shootout kick went in (penalty_kick
                events only, SB-2127)
            saved_by_player_id: Keeper who saved a missed kick (SB-2134)
            saved_by_player_name: Denormalized keeper name

        Returns:
            Created event record or None on error
        """
        try:
            data = {
                "match_id": match_id,
                "event_type": event_type,
                "message": message,
                "created_by": created_by,
                "created_by_username": created_by_username,
            }

            # Add optional fields for goal/substitution events
            if team_id is not None:
                data["team_id"] = team_id
            if player_name is not None:
                data["player_name"] = player_name
            if player_id is not None:
                data["player_id"] = player_id
            if match_minute is not None:
                data["match_minute"] = match_minute
            if extra_time is not None:
                data["extra_time"] = extra_time
            if player_out_id is not None:
                data["player_out_id"] = player_out_id
            if assist_player_id is not None:
                data["assist_player_id"] = assist_player_id
            if assist_player_name is not None:
                data["assist_player_name"] = assist_player_name
            if client_event_id is not None:
                data["client_event_id"] = client_event_id
            if position is not None:
                data["position"] = position
            if penalty_scored is not None:
                data["penalty_scored"] = penalty_scored
            if saved_by_player_id is not None:
                data["saved_by_player_id"] = saved_by_player_id
            if saved_by_player_name is not None:
                data["saved_by_player_name"] = saved_by_player_name

            response = self.client.table("match_events").insert(data).execute()

            if response.data:
                logger.info(
                    "match_event_created",
                    match_id=match_id,
                    event_type=event_type,
                    event_id=response.data[0].get("id"),
                )
                if event_type == "message":
                    self.ring_chat(match_id)
                return response.data[0]
            return None

        except Exception:
            logger.exception(
                "Error creating match event",
                match_id=match_id,
                event_type=event_type,
            )
            return None

    def get_events(
        self,
        match_id: int,
        limit: int = 50,
        before_id: int | None = None,
        exclude_messages_by: list[str] | None = None,
    ) -> list[dict]:
        """Get paginated events for a match.

        Args:
            match_id: Match to get events for
            limit: Maximum number of events to return
            before_id: Return events with ID less than this (for pagination)
            exclude_messages_by: Drop chat messages by these users — the
                viewer's blocked users (SB-1309). Only event_type 'message':
                blocking a manager must not hide the goals they record.

        Returns:
            List of event records, newest first
        """
        try:
            query = (
                self.client.table("match_events")
                .select("*")
                .eq("match_id", match_id)
                .eq("is_deleted", False)
                .order("created_at", desc=True)
                .limit(limit)
            )

            if before_id is not None:
                query = query.lt("id", before_id)

            if exclude_messages_by:
                # Keep anything that is not a chat message, and anything with
                # no author: NOT (NULL IN (...)) is NULL, so a bare not.in
                # would also drop every event nobody authored.
                ids = ",".join(exclude_messages_by)
                query = query.or_(f"event_type.neq.message,created_by.is.null,created_by.not.in.({ids})")

            response = query.execute()
            return response.data or []

        except Exception:
            logger.exception("Error getting match events", match_id=match_id)
            return []

    # Events that move players on or around the pitch. Clients replay these
    # over the starting XI to derive who is on the field right now.
    # Cards too (SB-2120): a red or a second yellow takes a player off for good,
    # so an early one must not fall out of the window with the chat.
    PITCH_EVENT_TYPES = ("substitution", "position_change", "yellow_card", "red_card")

    def get_pitch_events(self, match_id: int) -> list[dict] | None:
        """Get every substitution, position change and card for a match (SB-1369, SB-2120).

        Unlike get_events this is unpaginated and excludes chat, so a chatty
        match cannot push early substitutions out of the window clients use
        to rebuild the current XI.

        Args:
            match_id: Match to get events for

        Returns:
            Non-deleted substitution/position_change/card events, oldest first
            (created_at, then id as tie-breaker). None if the read failed —
            unlike get_events, an empty list here is authoritative ("no
            changes since kickoff"), so a failure must not masquerade as one.
        """
        try:
            response = (
                self.client.table("match_events")
                .select("*")
                .eq("match_id", match_id)
                .eq("is_deleted", False)
                .in_("event_type", list(self.PITCH_EVENT_TYPES))
                .order("created_at")
                .order("id")
                .execute()
            )
            return response.data or []

        except Exception:
            logger.exception("Error getting match pitch events", match_id=match_id)
            return None

    def get_shootout_kicks(self, match_id: int) -> list[dict] | None:
        """Every penalty shootout kick for a match, oldest first (SB-2127).

        Returns:
            Non-deleted penalty_kick events (created_at, then id). None if the
            read failed: an empty list means no kick has been taken.
        """
        try:
            response = (
                self.client.table("match_events")
                .select("*")
                .eq("match_id", match_id)
                .eq("is_deleted", False)
                .eq("event_type", "penalty_kick")
                .order("created_at")
                .order("id")
                .execute()
            )
            return response.data or []

        except Exception:
            logger.exception("Error getting shootout kicks", match_id=match_id)
            return None

    # Events that change the scoreline or the discipline record: what "what's the
    # score?" and "who scored?" are answered from (SB-1584).
    KEY_EVENT_TYPES = ("goal", "yellow_card", "red_card")

    def get_key_events(self, match_id: int) -> list[dict] | None:
        """Get every goal and card for a match, oldest first (SB-1584).

        Unpaginated and chat-free, like get_pitch_events, so a chatty match
        cannot push early goals out of a window.

        Returns:
            Non-deleted goal/card events (created_at, then id). None if the read
            failed: an empty list means none were recorded.
        """
        try:
            response = (
                self.client.table("match_events")
                .select("*")
                .eq("match_id", match_id)
                .eq("is_deleted", False)
                .in_("event_type", list(self.KEY_EVENT_TYPES))
                .order("created_at")
                .order("id")
                .execute()
            )
            return response.data or []

        except Exception:
            logger.exception("Error getting match key events", match_id=match_id)
            return None

    def get_event_by_id(self, event_id: int) -> dict | None:
        """Get a single event by ID.

        Args:
            event_id: The event ID

        Returns:
            Event record or None if not found
        """
        try:
            response = self.client.table("match_events").select("*").eq("id", event_id).limit(1).execute()
            if response.data:
                return response.data[0]
            return None
        except Exception:
            logger.exception("Error getting match event", event_id=event_id)
            return None

    def get_event_by_client_id(self, client_event_id: str) -> dict | None:
        """Get an event by its client-generated UUID (idempotency replay lookup).

        Args:
            client_event_id: Client-generated UUID sent with the original request

        Returns:
            Event record or None if not found
        """
        try:
            response = (
                self.client.table("match_events").select("*").eq("client_event_id", client_event_id).limit(1).execute()
            )
            if response.data:
                return response.data[0]
            return None
        except Exception:
            logger.exception("Error getting match event by client id", client_event_id=client_event_id)
            return None

    def soft_delete_event(self, event_id: int, deleted_by: str) -> bool:
        """Soft delete an event (for moderation).

        Args:
            event_id: Event to delete
            deleted_by: UUID of user performing deletion

        Returns:
            True if successful, False otherwise
        """
        try:
            response = (
                self.client.table("match_events")
                .update(
                    {
                        "is_deleted": True,
                        "deleted_by": deleted_by,
                        "deleted_at": datetime.now(UTC).isoformat(),
                    }
                )
                .eq("id", event_id)
                .execute()
            )

            if response.data:
                logger.info(
                    "match_event_deleted",
                    event_id=event_id,
                    deleted_by=deleted_by,
                )
                row = response.data[0]
                if row.get("event_type") == "message" and row.get("match_id") is not None:
                    self.ring_chat(row["match_id"])
                return True
            return False

        except Exception:
            logger.exception("Error deleting match event", event_id=event_id)
            return False

    def ring_chat(self, match_id: int) -> None:
        """Tell clients this match's chat changed (SB-1329).

        Clients cannot read chat rows, so Realtime no longer carries them. Instead
        it carries this content-free row, and clients re-read chat through the
        API. Best-effort: a missed ring delays chat until the next one or the
        client's fallback refresh, which is no reason to fail the post.
        """
        try:
            self.client.table("live_chat_signals").upsert(
                {"match_id": match_id, "changed_at": datetime.now(UTC).isoformat()},
                on_conflict="match_id",
            ).execute()
        except Exception:
            logger.warning("live_chat_signal_failed", match_id=match_id, exc_info=True)

    def cleanup_expired_messages(self) -> int:
        """Delete message events that have expired (older than 10 days).

        This method is called by a Celery scheduled task.
        Only deletes events where:
        - event_type = 'message'
        - expires_at is in the past
        - is_deleted = false (don't process already deleted)

        Returns:
            Number of events deleted
        """
        try:
            now = datetime.now(UTC).isoformat()

            # First, get count of expired messages
            count_response = (
                self.client.table("match_events")
                .select("id", count="exact")
                .eq("event_type", "message")
                .eq("is_deleted", False)
                .lt("expires_at", now)
                .execute()
            )

            count = count_response.count or 0
            if count == 0:
                logger.info("match_events_cleanup_none_expired")
                return 0

            # Delete expired messages
            response = (
                self.client.table("match_events")
                .delete()
                .eq("event_type", "message")
                .eq("is_deleted", False)
                .lt("expires_at", now)
                .execute()
            )

            deleted = len(response.data) if response.data else 0
            logger.info(
                "match_events_cleanup_completed",
                deleted_count=deleted,
            )
            return deleted

        except Exception:
            logger.exception("Error cleaning up expired match events")
            return 0

    def update_event(
        self,
        event_id: int,
        match_minute: int | None = None,
        extra_time: int | None = None,
        player_name: str | None = None,
        player_id: int | None = None,
        assist_player_id: int | None = None,
        assist_player_name: str | None = None,
        clear_assist: bool = False,
    ) -> dict | None:
        """Update editable fields on a match event.

        Only updates fields that are provided (non-None), so `None` means
        "leave unchanged" — which is why removing an assist needs its own flag
        rather than a null id (SB-432).

        Args:
            event_id: Event to update
            match_minute: New match minute
            extra_time: New extra/stoppage time
            player_name: New player name
            player_id: New player ID
            assist_player_id: New assisting player ID
            assist_player_name: New assister display name
            clear_assist: Drop the assist entirely — both the id and the
                denormalized name. Takes precedence over the two assist args.

        Returns:
            Updated event record or None on error
        """
        try:
            data = {}
            if match_minute is not None:
                data["match_minute"] = match_minute
            if extra_time is not None:
                data["extra_time"] = extra_time
            if player_name is not None:
                data["player_name"] = player_name
            if player_id is not None:
                data["player_id"] = player_id
            if assist_player_id is not None:
                data["assist_player_id"] = assist_player_id
            if assist_player_name is not None:
                data["assist_player_name"] = assist_player_name
            if clear_assist:
                data["assist_player_id"] = None
                data["assist_player_name"] = None

            if not data:
                return self.get_event_by_id(event_id)

            response = self.client.table("match_events").update(data).eq("id", event_id).execute()

            if response.data:
                logger.info(
                    "match_event_updated",
                    event_id=event_id,
                    updated_fields=list(data.keys()),
                )
                return response.data[0]
            return None

        except Exception:
            logger.exception("Error updating match event", event_id=event_id)
            return None

    def get_goal_events(
        self,
        season_id: int | None = None,
        age_group_id: int | None = None,
        match_type_id: int | None = None,
        team_id: int | None = None,
        limit: int = 100,
        offset: int = 0,
    ) -> list[dict]:
        """Get goal events across matches with joined match context.

        Args:
            season_id: Optional filter by season
            age_group_id: Optional filter by age group
            match_type_id: Optional filter by match type
            team_id: Optional filter by team (scoring team)
            limit: Maximum results
            offset: Pagination offset

        Returns:
            List of goal events with match context
        """
        try:
            query = (
                self.client.table("match_events")
                .select(
                    "*, match:matches!inner("
                    "id, match_date, home_score, away_score, "
                    "season_id, age_group_id, match_type_id, "
                    "home_team:teams!matches_home_team_id_fkey(id, name), "
                    "away_team:teams!matches_away_team_id_fkey(id, name), "
                    "season:seasons(id, name), "
                    "age_group:age_groups(id, name), "
                    "match_type:match_types(id, name)"
                    ")"
                )
                .eq("event_type", "goal")
                .eq("is_deleted", False)
                .order("created_at", desc=True)
                .range(offset, offset + limit - 1)
            )

            if season_id is not None:
                query = query.eq("match.season_id", season_id)
            if age_group_id is not None:
                query = query.eq("match.age_group_id", age_group_id)
            if match_type_id is not None:
                query = query.eq("match.match_type_id", match_type_id)
            if team_id is not None:
                query = query.eq("team_id", team_id)

            response = query.execute()
            return response.data or []

        except Exception:
            logger.exception("Error getting goal events")
            return []

    def get_card_events_for_matches(self, match_ids: list[int]) -> dict[int, list[dict]]:
        """Get card events (red/yellow) for multiple matches in one query.

        Args:
            match_ids: List of match IDs

        Returns:
            Dict mapping match_id to list of card event dicts
        """
        if not match_ids:
            return {}

        try:
            response = (
                self.client.table("match_events")
                .select("match_id, event_type, team_id, player_name")
                .in_("match_id", match_ids)
                .in_("event_type", ["red_card", "yellow_card"])
                .eq("is_deleted", False)
                .execute()
            )

            result: dict[int, list[dict]] = {}
            for event in response.data or []:
                mid = event["match_id"]
                if mid not in result:
                    result[mid] = []
                result[mid].append(event)
            return result

        except Exception:
            logger.exception("Error fetching card events for matches")
            return {}

    def get_goal_events_for_matches(self, match_ids: list[int]) -> dict[int, list[dict]] | None:
        """Every live goal of these matches, oldest first per match (SB-2182).

        ``{match_id: [event]}``; a match with no goal recorded is absent. None
        when the read failed: "could not check" must not read as "no goals".
        Read in chunks, so a whole age group's results stay under the URL and
        row limits.
        """
        if not match_ids:
            return {}
        result: dict[int, list[dict]] = {}
        try:
            for start in range(0, len(match_ids), 200):
                rows = (
                    self.client.table("match_events")
                    .select(
                        "id, match_id, event_type, team_id, player_id, player_name, match_minute, extra_time,"
                        " assist_player_id, assist_player_name, created_at"
                    )
                    .in_("match_id", match_ids[start : start + 200])
                    .eq("event_type", "goal")
                    .eq("is_deleted", False)
                    .order("created_at", desc=False)
                    .execute()
                ).data or []
                for event in rows:
                    result.setdefault(event["match_id"], []).append(event)
        except Exception:
            logger.exception("Error fetching goal events for matches")
            return None
        return result

    def get_events_count(self, match_id: int) -> int:
        """Get total count of active events for a match.

        Args:
            match_id: Match to count events for

        Returns:
            Number of active events
        """
        try:
            response = (
                self.client.table("match_events")
                .select("id", count="exact")
                .eq("match_id", match_id)
                .eq("is_deleted", False)
                .execute()
            )
            return response.count or 0
        except Exception:
            logger.exception("Error counting match events", match_id=match_id)
            return 0
