"""
Player Stats Data Access Object.

Handles all database operations for player statistics:
- Per-match stats (player_match_stats table)
- Season aggregations
- Goal increment/decrement for live game
"""

from concurrent.futures import ThreadPoolExecutor

import structlog

from dao.base_dao import MATCHES_READ_RELATION, BaseDAO, dao_cache, invalidates_cache

logger = structlog.get_logger()

# Cache patterns for invalidation
STATS_CACHE_PATTERN = "mt:dao:stats:*"


# Statuses that mean the match was actually contested. `scheduled`, `postponed`
# and `cancelled` never happened, so nothing recorded against them is an
# appearance (SB-671).
#
# `forfeit` is included for the same reason get_goals_leaderboard includes it —
# a forfeited match can still have been played, and can carry real goals.
#
# `live` is included here and deliberately *not* in get_goals_leaderboard. A
# squad's own board should move as its match is played, which is the whole point
# of recording starters at kickoff; a league-wide leaderboard should not reorder
# itself mid-match. Same column, different question.
PLAYED_STATUSES = ("live", "completed", "forfeit")


def match_in_competitions(match: dict, match_type_id: int | list[int] | None, rated_tournaments: bool) -> bool:
    """Does a match belong to the competitions a stats request asked for? (SB-2200)

    The two selectors are a union: match types (League, Flex, ...) plus, when
    `rated_tournaments` is set, matches of tournaments flagged
    `counts_for_power_rating` (MLS NEXT Fest, GA Cup, ...). Neither given means
    every competition.
    """
    if match_type_id is None and not rated_tournaments:
        return True
    if rated_tournaments and (match.get("tournament") or {}).get("counts_for_power_rating"):
        return True
    if match_type_id is None:
        return False
    wanted = {match_type_id} if isinstance(match_type_id, int) else set(match_type_id)
    return match.get("match_type_id") in wanted


# Concurrent season reads for one squad (SB-2286); bounded so a big squad
# does not open a connection per player.
TEAM_STATS_WORKERS = 8


class PlayerStatsDAO(BaseDAO):
    """Data access object for player statistics operations."""

    # === Read Operations ===

    def get_match_stats(self, player_id: int, match_id: int) -> dict | None:
        """
        Get stats for a player in a specific match.

        Args:
            player_id: Player ID
            match_id: Match ID

        Returns:
            Stats dict or None if not found
        """
        try:
            response = (
                self.client.table("player_match_stats")
                .select("*")
                .eq("player_id", player_id)
                .eq("match_id", match_id)
                .execute()
            )

            if response.data and len(response.data) > 0:
                return response.data[0]
            return None

        except Exception as e:
            logger.error("stats_get_match_error", player_id=player_id, match_id=match_id, error=str(e))
            return None

    @invalidates_cache(STATS_CACHE_PATTERN)
    def get_or_create_match_stats(self, player_id: int, match_id: int) -> dict | None:
        """
        Get or create stats record for a player in a match.

        Used when recording stats - ensures a record exists.

        Args:
            player_id: Player ID
            match_id: Match ID

        Returns:
            Stats dict (existing or newly created)
        """
        try:
            # Try to get existing
            existing = self.get_match_stats(player_id, match_id)
            if existing:
                return existing

            # Create new record with defaults
            response = (
                self.client.table("player_match_stats")
                .insert(
                    {
                        "player_id": player_id,
                        "match_id": match_id,
                        "started": False,
                        "played": False,
                        "minutes_played": 0,
                        "goals": 0,
                    }
                )
                .execute()
            )

            if response.data and len(response.data) > 0:
                logger.info("stats_record_created", player_id=player_id, match_id=match_id)
                return response.data[0]
            return None

        except Exception as e:
            logger.error("stats_get_or_create_error", player_id=player_id, match_id=match_id, error=str(e))
            return None

    @dao_cache("stats:player:{player_id}:season:{season_id}:test{include_test}:mt{match_type_id}:rt{rated_tournaments}")
    def get_player_season_stats(
        self,
        player_id: int,
        season_id: int,
        include_test: bool = False,
        match_type_id: int | list[int] | None = None,
        rated_tournaments: bool = False,
    ) -> dict | None:
        """
        Get aggregated stats for a player across a season.

        Args:
            player_id: Player ID
            season_id: Season ID
            include_test: SB-591 test partition. Minutes and goals from a test
                match must not inflate a real player's season totals, so this is
                part of the cache key.
            match_type_id: Restrict to one competition — league, friendly,
                tournament. None means all of them. It is part of the cache key
                for the same reason include_test is: without it a league-only
                request would be served an all-competitions total (SB-433). A
                list totals several competitions, e.g. League + Flex (SB-1599).
            rated_tournaments: Also include tournaments flagged
                counts_for_power_rating, added to match_type_id; on its own,
                only those tournaments (SB-2200). Part of the cache key too.

        Returns:
            Aggregated stats dict with games_played, games_started,
            total_minutes, total_goals
        """
        try:
            # Get all match stats for this player where match is in the season
            # Need to join with matches to filter by season
            response = (
                self.client.table("player_match_stats")
                .select(f"""
                *,
                match:{MATCHES_READ_RELATION}!inner(
                    id, season_id, is_test, match_type_id, match_status,
                    tournament:tournaments(id, counts_for_power_rating)
                )
            """)
                .eq("player_id", player_id)
                .eq("match.season_id", season_id)
                .execute()
            )

            stats = response.data or []
            if not include_test:
                stats = [s for s in stats if not (s.get("match") or {}).get("is_test")]
            stats = [s for s in stats if match_in_competitions(s.get("match") or {}, match_type_id, rated_tournaments)]

            # Only matches that actually happened. A lineup saved for a
            # scheduled match, or a match started and then reverted to
            # scheduled, leaves appearance rows behind that nothing cleans up —
            # so the aggregation asks whether the match was played rather than
            # trusting the rows to be tidy (SB-671). This also repairs existing
            # data, which a cleanup hook could not.
            stats = [s for s in stats if (s.get("match") or {}).get("match_status") in PLAYED_STATUSES]

            # Aggregate - only count games where player actually participated
            games_played = sum(1 for s in stats if s.get("played") or s.get("started"))
            games_started = sum(1 for s in stats if s.get("started"))
            total_minutes = sum(s.get("minutes_played", 0) for s in stats)
            total_goals = sum(s.get("goals", 0) for s in stats)
            # assists and cards have been columns on player_match_stats all along;
            # they simply weren't summed here, so nothing downstream could show
            # them (SB-433).
            total_assists = sum(s.get("assists", 0) for s in stats)
            total_yellow_cards = sum(s.get("yellow_cards", 0) for s in stats)
            total_red_cards = sum(s.get("red_cards", 0) for s in stats)

            return {
                "player_id": player_id,
                "season_id": season_id,
                "games_played": games_played,
                "games_started": games_started,
                "total_minutes": total_minutes,
                "total_goals": total_goals,
                "total_assists": total_assists,
                "total_yellow_cards": total_yellow_cards,
                "total_red_cards": total_red_cards,
            }

        except Exception as e:
            logger.error("stats_season_error", player_id=player_id, season_id=season_id, error=str(e))
            return None

    @dao_cache(
        "stats:team:{team_id}:season:{season_id}:test{include_test}:mt{match_type_id}:rt{rated_tournaments}:age{age_group_id}"
    )
    def get_team_stats(
        self,
        team_id: int,
        season_id: int,
        include_test: bool = False,
        match_type_id: int | list[int] | None = None,
        age_group_id: int | None = None,
        rated_tournaments: bool = False,
    ) -> list[dict]:
        """
        Get aggregated stats for all players on a team for a season.

        Args:
            team_id: Team ID
            season_id: Season ID
            include_test: SB-591 test partition gate, threaded through to each
                player's season aggregation.
            match_type_id: Restrict to one competition, or a list of them to
                total several (SB-1599); None means all. Part of the cache key,
                or a league-only request gets served an all-competitions total
                (SB-433).
            age_group_id: Restrict the squad to players whose
                `players.age_group_id` matches — the same rule as the roster
                (SB-68), so a multi-age team's board lists the same players as
                its Roster tab. None means every age group (SB-1258).
            rated_tournaments: See get_player_season_stats (SB-2200).

        Returns:
            List of player stats dicts sorted by goals (descending)
        """
        try:
            # First get all players on this team/season
            query = (
                self.client.table("players")
                .select("id, jersey_number, first_name, last_name")
                .eq("team_id", team_id)
                .eq("season_id", season_id)
                .eq("is_active", True)
            )
            if age_group_id is not None:
                query = query.eq("age_group_id", age_group_id)

            players = query.execute().data or []

            # One season aggregation per player, read at once rather than one
            # after another: a 20-player squad took about a second (SB-2286).
            def season_stats(player: dict) -> dict | None:
                return self.get_player_season_stats(
                    player["id"],
                    season_id,
                    include_test=include_test,
                    match_type_id=match_type_id,
                    rated_tournaments=rated_tournaments,
                )

            with ThreadPoolExecutor(max_workers=TEAM_STATS_WORKERS, thread_name_prefix="team-stats") as pool:
                all_stats = list(pool.map(season_stats, players))

            result = []
            for player, stats in zip(players, all_stats, strict=True):
                if stats:
                    result.append(
                        {
                            "player_id": player["id"],
                            "jersey_number": player["jersey_number"],
                            "first_name": player.get("first_name"),
                            "last_name": player.get("last_name"),
                            "games_played": stats["games_played"],
                            "games_started": stats["games_started"],
                            "total_minutes": stats["total_minutes"],
                            "total_goals": stats["total_goals"],
                            "total_assists": stats["total_assists"],
                            "total_yellow_cards": stats["total_yellow_cards"],
                            "total_red_cards": stats["total_red_cards"],
                        }
                    )

            # Sort by goals descending
            result.sort(key=lambda x: x["total_goals"], reverse=True)
            return result

        except Exception as e:
            logger.error("stats_team_error", team_id=team_id, season_id=season_id, error=str(e))
            return []

    @dao_cache(
        "stats:leaderboard:goals:s{season_id}:l{league_id}:d{division_id}:a{age_group_id}:mt{match_type_id}:t{tournament_id}:lim{limit}:test{include_test}"
    )
    def get_goals_leaderboard(
        self,
        season_id: int,
        league_id: int | None = None,
        division_id: int | None = None,
        age_group_id: int | None = None,
        match_type_id: int | list[int] | None = None,
        tournament_id: int | None = None,
        limit: int = 50,
        include_test: bool = False,
    ) -> list[dict]:
        """
        Get top goal scorers filtered by league/division/age group/match type/tournament.

        Args:
            season_id: Season ID (required)
            league_id: Optional league filter
            division_id: Optional division filter
            age_group_id: Optional age group filter
            match_type_id: Optional match type filter (e.g. 4 for Playoff). A list
                totals several types, e.g. League + Flex (SB-1594).
            tournament_id: Optional specific tournament filter (matches.tournament_id)
            limit: Maximum results (default 50)

        Returns:
            List of player dicts with goals stats, ranked by goals descending
        """
        try:
            # Build the query using Supabase RPC or raw SQL
            # Since Supabase Python SDK doesn't support complex aggregations well,
            # we'll fetch the data and aggregate in Python

            # Get all player match stats for matches in this season
            query = (
                self.client.table("player_match_stats")
                .select("""
                    player_id,
                    goals,
                    started,
                    played,
                    match:matches_with_test!inner(
                        id,
                        season_id,
                        match_status,
                        match_type_id,
                        tournament_id,
                        division_id,
                        age_group_id,
                        is_test,
                        division:divisions(
                            id,
                            league_id
                        )
                    ),
                    player:players!inner(
                        id,
                        jersey_number,
                        first_name,
                        last_name,
                        team_id,
                        team:teams(
                            id,
                            name
                        )
                    )
                """)
                .eq("match.season_id", season_id)
            )

            # Apply optional filters
            if division_id is not None:
                query = query.eq("match.division_id", division_id)
            if age_group_id is not None:
                query = query.eq("match.age_group_id", age_group_id)

            response = query.execute()
            stats = response.data or []

            # Filter in Python since PostgREST nested filters on !inner joins are unreliable
            # Include completed and forfeit matches (forfeit matches can have real goals)
            stats = [s for s in stats if s.get("match", {}).get("match_status") in ("completed", "forfeit")]
            # SB-591 test partition: a goal scored in a test match must never
            # reach a real viewer's leaderboard. Filtered here rather than in the
            # query for the same reason as the status filter above.
            if not include_test:
                stats = [s for s in stats if not s.get("match", {}).get("is_test")]
            if match_type_id is not None:
                wanted = {match_type_id} if isinstance(match_type_id, int) else set(match_type_id)
                if wanted:
                    stats = [s for s in stats if s.get("match", {}).get("match_type_id") in wanted]
            if tournament_id is not None:
                stats = [s for s in stats if s.get("match", {}).get("tournament_id") == tournament_id]
            if league_id is not None:
                # For matches with a division, check division.league_id directly.
                # For playoff matches (division_id is null), check if the player's
                # team plays in this league by looking at their divisional matches.
                league_team_ids = self._get_league_team_ids(league_id, season_id, include_test=include_test)
                stats = [
                    s
                    for s in stats
                    if (s.get("match", {}).get("division") or {}).get("league_id") == league_id
                    or (
                        s.get("match", {}).get("division") is None
                        and s.get("player", {}).get("team_id") in league_team_ids
                    )
                ]

            # Aggregate by player
            player_goals: dict[int, dict] = {}
            for stat in stats:
                player = stat.get("player")
                if not player:
                    continue

                player_id = player["id"]
                goals = stat.get("goals", 0)

                if player_id not in player_goals:
                    team = player.get("team", {}) or {}
                    player_goals[player_id] = {
                        "player_id": player_id,
                        "jersey_number": player.get("jersey_number"),
                        "first_name": player.get("first_name"),
                        "last_name": player.get("last_name"),
                        "team_id": player.get("team_id"),
                        "team_name": team.get("name"),
                        "goals": 0,
                        "games_played": 0,
                    }

                player_goals[player_id]["goals"] += goals
                if stat.get("played") or stat.get("started"):
                    player_goals[player_id]["games_played"] += 1

            # Filter out players with 0 goals and sort
            result = [p for p in player_goals.values() if p["goals"] > 0]
            result.sort(key=lambda x: (-x["goals"], x["games_played"]))

            # Calculate goals per game and add rank
            for i, player in enumerate(result[:limit], start=1):
                player["rank"] = i
                games = player["games_played"]
                player["goals_per_game"] = round(player["goals"] / games, 2) if games > 0 else 0.0

            return result[:limit]

        except Exception:
            logger.exception(
                "stats_goals_leaderboard_error",
                season_id=season_id,
                league_id=league_id,
                division_id=division_id,
                age_group_id=age_group_id,
                match_type_id=match_type_id,
                tournament_id=tournament_id,
            )
            raise

    def _get_league_team_ids(self, league_id: int, season_id: int, include_test: bool = False) -> set[int]:
        """Get team IDs that participate in a league via their divisional matches.

        Used to attribute playoff goals (which have no division) to the correct league.

        include_test gates the SB-591 test partition. A test club entered into a
        real division would otherwise pull its team into the real leaderboard's
        universe via this lookup.
        """
        try:
            # Get divisions belonging to this league
            div_response = self.client.table("divisions").select("id").eq("league_id", league_id).execute()
            division_ids = [d["id"] for d in (div_response.data or [])]
            if not division_ids:
                return set()

            # Get teams that have matches in those divisions for this season
            matches_query = (
                self.client.table(MATCHES_READ_RELATION)
                .select("home_team_id, away_team_id")
                .eq("season_id", season_id)
                .in_("division_id", division_ids)
            )
            if not include_test:
                matches_query = matches_query.eq("is_test", False)
            matches_response = matches_query.execute()
            team_ids = set()
            for m in matches_response.data or []:
                team_ids.add(m["home_team_id"])
                team_ids.add(m["away_team_id"])
            return team_ids

        except Exception:
            logger.exception("stats_get_league_team_ids_error", league_id=league_id)
            return set()

    def get_team_match_stats(self, match_id: int, team_id: int) -> list[dict]:
        """
        Get player stats for a specific team in a match, joined with player info.

        Args:
            match_id: Match ID
            team_id: Team ID

        Returns:
            List of player stats dicts with player details
        """
        try:
            # Get all players on this team for the match's season
            # First get the match to find the season
            match_response = self.client.table("matches").select("season_id").eq("id", match_id).single().execute()
            if not match_response.data:
                return []

            season_id = match_response.data["season_id"]

            # Get all players on the team for this season
            players_response = (
                self.client.table("players")
                .select("id, jersey_number, first_name, last_name")
                .eq("team_id", team_id)
                .eq("season_id", season_id)
                .eq("is_active", True)
                .order("jersey_number")
                .execute()
            )

            players = players_response.data or []

            # Get existing stats for these players in this match
            player_ids = [p["id"] for p in players]
            if not player_ids:
                return []

            stats_response = (
                self.client.table("player_match_stats")
                .select("*")
                .eq("match_id", match_id)
                .in_("player_id", player_ids)
                .execute()
            )

            stats_by_player = {s["player_id"]: s for s in (stats_response.data or [])}

            # Merge player info with stats
            result = []
            for player in players:
                stats = stats_by_player.get(player["id"], {})
                result.append(
                    {
                        "player_id": player["id"],
                        "jersey_number": player["jersey_number"],
                        "first_name": player.get("first_name"),
                        "last_name": player.get("last_name"),
                        "started": stats.get("started", False),
                        "played": stats.get("played", False),
                        "minutes_played": stats.get("minutes_played", 0),
                        "goals": stats.get("goals", 0),
                        "yellow_cards": stats.get("yellow_cards", 0),
                        "red_cards": stats.get("red_cards", 0),
                    }
                )

            return result

        except Exception as e:
            logger.error(
                "stats_team_match_error",
                match_id=match_id,
                team_id=team_id,
                error=str(e),
            )
            return []

    @invalidates_cache(STATS_CACHE_PATTERN)
    def batch_update_stats(self, match_id: int, player_stats: list[dict]) -> bool:
        """
        Batch upsert started/minutes_played for multiple players in a match.

        Args:
            match_id: Match ID
            player_stats: List of dicts with player_id, started, minutes_played

        Returns:
            True if successful
        """
        try:
            for entry in player_stats:
                player_id = entry["player_id"]
                # Ensure record exists
                self.get_or_create_match_stats(player_id, match_id)

                # Update started, played, minutes, and cards
                played = entry.get("played", False) or entry["started"]
                self.client.table("player_match_stats").update(
                    {
                        "started": entry["started"],
                        "played": played,
                        "minutes_played": entry["minutes_played"],
                        "yellow_cards": entry.get("yellow_cards", 0),
                        "red_cards": entry.get("red_cards", 0),
                    }
                ).eq("player_id", player_id).eq("match_id", match_id).execute()

            logger.info(
                "stats_batch_updated",
                match_id=match_id,
                player_count=len(player_stats),
            )
            return True

        except Exception as e:
            logger.error(
                "stats_batch_update_error",
                match_id=match_id,
                error=str(e),
            )
            return False

    # === Update Operations ===

    @invalidates_cache(STATS_CACHE_PATTERN)
    def increment_goals(self, player_id: int, match_id: int) -> dict | None:
        """
        Increment goal count for a player in a match.

        Creates stats record if it doesn't exist.

        Args:
            player_id: Player ID
            match_id: Match ID

        Returns:
            Updated stats dict
        """
        try:
            # Ensure record exists
            stats = self.get_or_create_match_stats(player_id, match_id)
            if not stats:
                return None

            current_goals = stats.get("goals", 0)

            response = (
                self.client.table("player_match_stats")
                .update({"goals": current_goals + 1, "played": True})
                .eq("player_id", player_id)
                .eq("match_id", match_id)
                .execute()
            )

            if response.data and len(response.data) > 0:
                logger.info(
                    "stats_goal_incremented",
                    player_id=player_id,
                    match_id=match_id,
                    new_total=current_goals + 1,
                )
                return response.data[0]
            return None

        except Exception as e:
            logger.error("stats_increment_goals_error", player_id=player_id, match_id=match_id, error=str(e))
            return None

    @invalidates_cache(STATS_CACHE_PATTERN)
    def decrement_goals(self, player_id: int, match_id: int) -> dict | None:
        """
        Decrement goal count for a player in a match.

        Won't go below 0.

        Args:
            player_id: Player ID
            match_id: Match ID

        Returns:
            Updated stats dict
        """
        try:
            stats = self.get_match_stats(player_id, match_id)
            if not stats:
                return None

            current_goals = stats.get("goals", 0)
            new_goals = max(0, current_goals - 1)

            response = (
                self.client.table("player_match_stats")
                .update({"goals": new_goals})
                .eq("player_id", player_id)
                .eq("match_id", match_id)
                .execute()
            )

            if response.data and len(response.data) > 0:
                logger.info(
                    "stats_goal_decremented",
                    player_id=player_id,
                    match_id=match_id,
                    new_total=new_goals,
                )
                return response.data[0]
            return None

        except Exception as e:
            logger.error("stats_decrement_goals_error", player_id=player_id, match_id=match_id, error=str(e))
            return None

    @invalidates_cache(STATS_CACHE_PATTERN)
    def increment_assists(self, player_id: int, match_id: int) -> dict | None:
        """
        Increment assist count for a player in a match.

        Creates stats record if it doesn't exist.

        Args:
            player_id: Player ID
            match_id: Match ID

        Returns:
            Updated stats dict
        """
        try:
            stats = self.get_or_create_match_stats(player_id, match_id)
            if not stats:
                return None

            current_assists = stats.get("assists", 0)

            response = (
                self.client.table("player_match_stats")
                .update({"assists": current_assists + 1, "played": True})
                .eq("player_id", player_id)
                .eq("match_id", match_id)
                .execute()
            )

            if response.data and len(response.data) > 0:
                logger.info(
                    "stats_assist_incremented",
                    player_id=player_id,
                    match_id=match_id,
                    new_total=current_assists + 1,
                )
                return response.data[0]
            return None

        except Exception as e:
            logger.error("stats_increment_assists_error", player_id=player_id, match_id=match_id, error=str(e))
            return None

    @invalidates_cache(STATS_CACHE_PATTERN)
    def decrement_assists(self, player_id: int, match_id: int) -> dict | None:
        """
        Decrement assist count for a player in a match.

        Won't go below 0.

        Args:
            player_id: Player ID
            match_id: Match ID

        Returns:
            Updated stats dict
        """
        try:
            stats = self.get_match_stats(player_id, match_id)
            if not stats:
                return None

            current_assists = stats.get("assists", 0)
            new_assists = max(0, current_assists - 1)

            response = (
                self.client.table("player_match_stats")
                .update({"assists": new_assists})
                .eq("player_id", player_id)
                .eq("match_id", match_id)
                .execute()
            )

            if response.data and len(response.data) > 0:
                logger.info(
                    "stats_assist_decremented",
                    player_id=player_id,
                    match_id=match_id,
                    new_total=new_assists,
                )
                return response.data[0]
            return None

        except Exception as e:
            logger.error("stats_decrement_assists_error", player_id=player_id, match_id=match_id, error=str(e))
            return None

    @invalidates_cache(STATS_CACHE_PATTERN)
    def set_started(self, player_id: int, match_id: int, started: bool) -> dict | None:
        """
        Set whether a player started a match.

        Args:
            player_id: Player ID
            match_id: Match ID
            started: True if player started

        Returns:
            Updated stats dict
        """
        try:
            # Ensure record exists
            self.get_or_create_match_stats(player_id, match_id)

            update_data = {"started": started}
            if started:
                update_data["played"] = True

            response = (
                self.client.table("player_match_stats")
                .update(update_data)
                .eq("player_id", player_id)
                .eq("match_id", match_id)
                .execute()
            )

            if response.data and len(response.data) > 0:
                logger.info("stats_started_updated", player_id=player_id, match_id=match_id, started=started)
                return response.data[0]
            return None

        except Exception as e:
            logger.error("stats_set_started_error", player_id=player_id, match_id=match_id, error=str(e))
            return None

    @invalidates_cache(STATS_CACHE_PATTERN)
    def get_starter_ids(self, match_id: int) -> list[int]:
        """Players recorded as starters for a match (set at kickoff, SB-671)."""
        response = (
            self.client.table("player_match_stats")
            .select("player_id")
            .eq("match_id", match_id)
            .eq("started", True)
            .execute()
        )
        return [row["player_id"] for row in (response.data or [])]

    @invalidates_cache(STATS_CACHE_PATTERN)
    def mark_played(self, player_id: int, match_id: int) -> None:
        """Record that a player appeared — e.g. came on as a substitute (SB-1227)."""
        self.get_or_create_match_stats(player_id, match_id)
        self.client.table("player_match_stats").update({"played": True}).eq("player_id", player_id).eq(
            "match_id", match_id
        ).execute()

    @invalidates_cache(STATS_CACHE_PATTERN)
    def record_minutes(self, match_id: int, minutes_by_player: dict[int, int]) -> None:
        """Write derived minutes for each player who appeared (SB-1227)."""
        for player_id, minutes in minutes_by_player.items():
            self.get_or_create_match_stats(player_id, match_id)
            self.client.table("player_match_stats").update({"minutes_played": minutes, "played": True}).eq(
                "player_id", player_id
            ).eq("match_id", match_id).execute()
        logger.info("stats_minutes_recorded", match_id=match_id, players=len(minutes_by_player))

    def update_minutes(self, player_id: int, match_id: int, minutes: int) -> dict | None:
        """
        Update minutes played for a player in a match.

        Args:
            player_id: Player ID
            match_id: Match ID
            minutes: Minutes played

        Returns:
            Updated stats dict
        """
        try:
            # Ensure record exists
            self.get_or_create_match_stats(player_id, match_id)

            response = (
                self.client.table("player_match_stats")
                .update({"minutes_played": minutes})
                .eq("player_id", player_id)
                .eq("match_id", match_id)
                .execute()
            )

            if response.data and len(response.data) > 0:
                logger.info("stats_minutes_updated", player_id=player_id, match_id=match_id, minutes=minutes)
                return response.data[0]
            return None

        except Exception as e:
            logger.error("stats_update_minutes_error", player_id=player_id, match_id=match_id, error=str(e))
            return None

    # === Batch Operations ===

    @invalidates_cache(STATS_CACHE_PATTERN)
    def record_match_appearance(
        self, player_id: int, match_id: int, started: bool = False, minutes: int = 0
    ) -> dict | None:
        """
        Record a player's appearance in a match.

        Convenience method to set started and minutes at once.

        Args:
            player_id: Player ID
            match_id: Match ID
            started: Whether player started
            minutes: Minutes played

        Returns:
            Updated stats dict
        """
        try:
            # Ensure record exists
            self.get_or_create_match_stats(player_id, match_id)

            response = (
                self.client.table("player_match_stats")
                .update({"started": started, "played": True, "minutes_played": minutes})
                .eq("player_id", player_id)
                .eq("match_id", match_id)
                .execute()
            )

            if response.data and len(response.data) > 0:
                logger.info(
                    "stats_appearance_recorded",
                    player_id=player_id,
                    match_id=match_id,
                    started=started,
                    minutes=minutes,
                )
                return response.data[0]
            return None

        except Exception as e:
            logger.error(
                "stats_record_appearance_error",
                player_id=player_id,
                match_id=match_id,
                error=str(e),
            )
            return None
