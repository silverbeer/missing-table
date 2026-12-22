"""
Match data access layer for MissingTable.

Provides data access objects for matches, teams, leagues, divisions, seasons,
and related soccer/futbol data using Supabase.
"""

import os
from datetime import UTC, datetime, timedelta

import structlog
from dotenv import load_dotenv
from postgrest.exceptions import APIError

from dao.base_dao import (
    MATCHES_READ_RELATION,
    BaseDAO,
    clear_cache,
    dao_cache,
    invalidates_cache,
)
from dao.exceptions import DuplicateRecordError
from dao.live_shootout import DEFAULT_SHOOTOUT_BEST_OF, shootout_eligible
from dao.side_age_groups import side_age_group, team_age_group_filter
from dao.standings import (
    calculate_standings_with_extras,
    count_outside_table_opponents,
    filter_by_match_types,
    filter_completed_matches,
    filter_matches_in_division,
    filter_matches_involving,
    shootout_competitions,
    teams_in_division,
)
from dao.supabase_client import create_supabase_client

logger = structlog.get_logger()

# Cache patterns for invalidation
MATCHES_CACHE_PATTERN = "mt:dao:matches:*"

# How long one match (the match page, the MOTD card, the share modal) stays
# cached. The ingest worker writes scores where it cannot clear the API's
# cache, so this TTL is what bounds how long a scraped score stays invisible
# there. The default 24 hours left a played Match of the Day "Scheduled" all
# evening while the tournament list beside it showed the result (SB-2111).
# Same bound as the tournament reads (TOURNAMENT_SCORE_CACHE_TTL, SB-1756).
MATCH_BY_ID_CACHE_TTL = 60

# The LIVE tab's poll (GET /api/matches/live): every signed-in tab asks every
# 30 s, and almost always learns that nothing is live (SB-2285). Writes through
# this DAO clear it at once (kick-off, goal, full time all invalidate
# MATCHES_CACHE_PATTERN); the TTL bounds anything written elsewhere, such as
# the ingest worker, which cannot reach the API's cache.
LIVE_MATCHES_CACHE_TTL = 15


class _Unset:
    """A field the caller never mentioned, as distinct from one set to null.

    PATCH has to tell "leave the shootout alone" apart from "there was no
    shootout after all", and None cannot carry both meanings (SB-913).
    """

    def __repr__(self) -> str:  # pragma: no cover - debugging aid
        return "UNSET"

    def __bool__(self) -> bool:
        return False


UNSET = _Unset()
PLAYOFF_CACHE_PATTERN = "mt:dao:playoffs:*"
TOURNAMENTS_CACHE_PATTERN = "mt:dao:tournaments:*"

# Values `match_type` accepts beyond a competition name.
#
# QUALIFYING is the union of the types flagged counts_for_qualification, read
# from the data rather than named here — the whole point of SB-849 is that the
# Matches chips, `mt team matches -c` and this table cannot disagree about what
# qualifies. ALL is every competition, friendlies and tournaments included,
# which is a different and much less useful question.
STANDINGS_QUALIFYING = "qualifying"
STANDINGS_ALL = "all"

# PostgREST's "could not find the column in the schema cache": a column the
# code writes has not been migrated into this database yet. `migrate prod` is
# run by hand, and the ingest worker is rebuilt by hand, each on its own
# schedule, so for matches.location (SB-1874) the ingest writes the match
# without it rather than losing it.
_COLUMN_NOT_FOUND = "PGRST204"


def _location_not_migrated(error: APIError) -> bool:
    """Whether a write failed only because matches.location does not exist yet."""
    return error.code == _COLUMN_NOT_FOUND and "location" in str(error.message or "")


def qualifying_match_type_ids(match_types: list[dict]) -> list[int] | None:
    """The competitions flagged counts_for_qualification (League, Flex). None = all.

    Read from the flag rather than named here, so every surface agrees on what
    qualifies (SB-849). No flagged type at all means the lookup failed or the
    data is unset; filtering on an empty list would blank the preview, so that
    falls back to every competition instead.
    """
    return [t["id"] for t in match_types if t.get("counts_for_qualification")] or None


def form_match_type_ids(match_types: list[dict], match_type_id: int | None) -> list[int] | None:
    """Which competitions a match preview's recent form draws from. None = all.

    A League or Flex match is previewed against League and Flex form only:
    a tournament result says little about the competition at stake (SB-1346).
    Any other match — a tournament, a friendly, or no type at all — keeps
    every result.
    """
    qualifying = qualifying_match_type_ids(match_types)
    if qualifying is None or match_type_id not in qualifying:
        return None
    return qualifying


def _birth_year_from_labels(age_group_name: str | None, season_name: str | None) -> int | None:
    """Derive a squad's birth year from its age group + season.

    Formula: season_end_year - age_number. For example, a U14 squad in
    the "2025-2026" season has birth year 2026 - 14 = 2012. The same
    cohort the prior year (U13 in "2024-2025") yields 2025 - 13 = 2012,
    so the comparison correctly tracks the squad as it ages up.
    """
    try:
        age_num = int(age_group_name.lstrip("Uu"))
        end_year = int(season_name.split("-")[-1])
    except (AttributeError, ValueError, TypeError, IndexError):
        return None
    return end_year - age_num


# Load environment variables with environment-specific support
def load_environment():
    """Load environment variables based on APP_ENV or default to local."""
    # First load base .env file
    load_dotenv()

    # Determine which environment to use
    app_env = os.getenv("APP_ENV", "local")  # Default to local

    # Load environment-specific file
    env_file = f".env.{app_env}"
    if os.path.exists(env_file):
        load_dotenv(env_file, override=False)
    else:
        # Fallback to .env.local for backwards compatibility
        if os.path.exists(".env.local"):
            load_dotenv(".env.local", override=False)


class SupabaseConnection:
    """Manage the connection to Supabase with SSL workaround."""

    def __init__(self):
        """Initialize Supabase client with custom SSL configuration."""
        load_environment()
        self.url = os.getenv("SUPABASE_URL")
        # Backend should always use SERVICE_KEY for administrative operations
        service_key = os.getenv("SUPABASE_SERVICE_KEY")
        anon_key = os.getenv("SUPABASE_ANON_KEY")
        self.key = service_key or anon_key

        if not self.url or not self.key:
            raise ValueError("SUPABASE_URL and SUPABASE_ANON_KEY (or SUPABASE_SERVICE_KEY) must be set in .env file")

        # Debug output - check what keys are actually set
        key_type = "SERVICE_KEY" if service_key and self.key == service_key else "ANON_KEY"
        logger.info(f"DEBUG SupabaseConnection: key_type={key_type}, service_key_present={bool(service_key)}")

        # PostgREST over a thread-safe HTTP/1.1 pool (SB-1999). The old
        # options={"httpx_client": ...} dict was never applied: create_client
        # wants ClientOptions, raised, and fell back to the default HTTP/2
        # client, which fails when several threads share it.
        self.client = create_supabase_client(self.url, self.key)
        logger.debug("Connection to Supabase established")

    def get_client(self):
        """Get the Supabase client instance."""
        return self.client


# How long after kick-off a result is expected to be published. A youth match
# plus stoppage, admin, and someone actually entering the score: three hours is
# late enough not to ask before anyone could have answered, early enough that a
# midday match is chased the same afternoon (SB-1058).
SCORE_GRACE = timedelta(hours=3)

# How far ahead a missing kick-off time is worth chasing. Beyond this the
# fixture is too far out for a missing time to mean anything is wrong.
KICKOFF_HORIZON_DAYS = 14


# The matches.source values the scraper writes. The live sender is
# match-scraper-agent; match-scraper is the older one and the default for a
# message that names none. A row with any other source was entered by a person
# (SB-1747, SB-1787).
FEED_SOURCES = frozenset({"match-scraper", "match-scraper-agent"})

# PostgREST caps a response at max_rows (1000); a season read pages under it.
_SEASON_PAGE = 1000

# Rows per page of GET /api/agent/season-matches (SB-1787): the default, and the
# most a caller may ask for — one PostgREST response at most.
AGENT_SEASON_PAGE = 500
AGENT_SEASON_PAGE_MAX = _SEASON_PAGE


def count_matches(matches: list[dict]) -> list[dict]:
    """Count matches the way the `match_counts` RPC does (SB-2286). Pure.

    One row per (division_id, age_group_id, match_type_id) with `matches` and
    `played`; played is filter_completed_matches' rule. The match type is read
    from `match_type_id` or an embedded `match_type`, whose name is kept.
    """
    played_ids = {id(m) for m in filter_completed_matches(matches)}
    counts: dict[tuple, dict] = {}
    for match in matches:
        match_type = match.get("match_type") or {}
        type_id = match.get("match_type_id", match_type.get("id"))
        key = (match.get("division_id"), match.get("age_group_id"), type_id)
        row = counts.setdefault(
            key,
            {
                "division_id": key[0],
                "age_group_id": key[1],
                "match_type_id": key[2],
                "match_type_name": match_type.get("name"),
                "matches": 0,
                "played": 0,
            },
        )
        row["matches"] += 1
        if id(match) in played_ids:
            row["played"] += 1
    return list(counts.values())


def read_all_pages(build_query) -> list[dict]:
    """Every row a query matches, read in pages under PostgREST's max_rows (SB-2266).

    PostgREST caps one response at max_rows (1000) and says nothing when it
    does: a read of a whole season or age group, about 1,700 matches each in
    2026-2027, silently lost every row after the first 1,000.

    `build_query` returns a fresh, ordered query on each call. A builder keeps
    its range parameters, so one cannot be reused across pages, and the order
    must end on a unique column or rows shift between pages. Paging stops on
    an empty page, not a short one: a server whose max_rows is below the page
    size returns short pages that are not the last.
    """
    rows: list[dict] = []
    while True:
        page = build_query().range(len(rows), len(rows) + _SEASON_PAGE - 1).execute().data or []
        if not page:
            return rows
        rows.extend(page)


# What the reconcile reads of each match. Explicit rather than `*`: nothing
# that names a user leaves this method.
_AGENT_SEASON_COLUMNS = (
    "id, match_id, match_date, match_status, home_team_id, away_team_id, "
    "home_score, away_score, home_penalty_score, away_penalty_score, "
    "division_id, source, score_locked, "
    "home_team:teams!matches_home_team_id_fkey(name), "
    "away_team:teams!matches_away_team_id_fkey(name), "
    "match_type:match_types(name)"
)


def _age_group_or_side(age_group_id: int) -> str:
    """PostgREST `or`: the match, or either side of it, is at the age group."""
    a = int(age_group_id)
    return f"age_group_id.eq.{a},home_age_group_id.eq.{a},away_age_group_id.eq.{a}"


def find_same_match(
    matches: list[dict], home_team_id: int, away_team_id: int, age_group_id: int | None = None
) -> dict | None:
    """The fixture between these two sides among one day's matches, if there is one.

    One team row covers every age group, so the same two clubs can meet twice
    on a day. With an age group, only the match at that age group counts
    (SB-2264): taking the other one would put a score on the wrong match.
    """
    for match in matches:
        if match.get("home_team_id") != home_team_id or match.get("away_team_id") != away_team_id:
            continue
        if age_group_id is None or match.get("age_group_id") == age_group_id:
            return match
    return None


def _in_rated_tournament(match: dict) -> bool:
    """True when the match belongs to a tournament that counts in the MT Power Rating (SB-2186).

    Read from the embedded `tournament` row; a match with no tournament, or a
    select that did not embed one, is False.
    """
    return bool((match.get("tournament") or {}).get("counts_for_power_rating"))


def _flatten_match(match: dict) -> dict:
    """A match row with its embeds, as the flat dict get_all_matches returns."""
    return {
        "id": match["id"],
        "match_date": match["match_date"],
        "scheduled_kickoff": match.get("scheduled_kickoff"),
        "home_team_id": match["home_team_id"],
        "away_team_id": match["away_team_id"],
        "home_team_name": match["home_team"]["name"] if match.get("home_team") else "Unknown",
        "away_team_name": match["away_team"]["name"] if match.get("away_team") else "Unknown",
        "home_team_club": match["home_team"].get("club") if match.get("home_team") else None,
        "away_team_club": match["away_team"].get("club") if match.get("away_team") else None,
        "home_score": match["home_score"],
        "away_score": match["away_score"],
        # A Flex draw is decided on penalties, and the pair is stored;
        # leaving it out of the flatten is why the page showed a draw
        # and why the ingest re-wrote it every run (SB-1026).
        "home_penalty_score": match.get("home_penalty_score"),
        "away_penalty_score": match.get("away_penalty_score"),
        "season_id": match["season_id"],
        "season_name": match["season"]["name"] if match.get("season") else "Unknown",
        "season_start_date": match["season"].get("start_date") if match.get("season") else None,
        "age_group_id": match["age_group_id"],
        "age_group_name": match["age_group"]["name"] if match.get("age_group") else "Unknown",
        "home_age_group_id": match.get("home_age_group_id"),
        "away_age_group_id": match.get("away_age_group_id"),
        "match_type_id": match["match_type_id"],
        "match_type_name": match["match_type"]["name"] if match.get("match_type") else "Unknown",
        "division_id": match.get("division_id"),
        "division_name": match["division"]["name"] if match.get("division") else "Unknown",
        "league_id": match["division"]["league_id"] if match.get("division") else None,
        "league_name": match["division"]["leagues"]["name"]
        if match.get("division") and match["division"].get("leagues")
        else "Unknown",
        "division": match.get("division"),  # Include full division object with leagues
        "match_status": match.get("match_status"),
        "scoring_mode": match.get("scoring_mode", "manual"),
        "created_by": match.get("created_by"),
        "updated_by": match.get("updated_by"),
        "source": match.get("source", "manual"),
        "match_id": match.get("match_id"),  # External match identifier
        # The Fixtures "Power Rating" chip: League + Flex + these (SB-2186).
        "tournament_id": match.get("tournament_id"),
        "in_rated_tournament": _in_rated_tournament(match),
        "created_at": match["created_at"],
        "updated_at": match["updated_at"],
    }


class MatchDAO(BaseDAO):
    """Data Access Object for match and league data using normalized schema."""

    # === Core Match Methods ===

    def get_match_by_external_id(self, external_match_id: str) -> dict | None:
        """Get a match by its external match_id (from match-scraper).

        This is used for deduplication - checking if a match from match-scraper
        already exists in the database.

        Returns:
            Match dict with flattened structure, or None if not found
        """
        try:
            response = (
                self.client.table("matches")
                .select("""
                    *,
                    home_team:teams!matches_home_team_id_fkey(id, name),
                    away_team:teams!matches_away_team_id_fkey(id, name),
                    season:seasons(id, name, start_date),
                    age_group:age_groups(id, name),
                    match_type:match_types(id, name),
                    division:divisions(id, name)
                """)
                .eq("match_id", external_match_id)
                .limit(1)
                .execute()
            )

            if response.data and len(response.data) > 0:
                match = response.data[0]
                # Flatten to match format from get_match_by_id
                flat_match = {
                    "id": match["id"],
                    "match_date": match["match_date"],
                    "scheduled_kickoff": match.get("scheduled_kickoff"),
                    "home_team_id": match["home_team_id"],
                    "away_team_id": match["away_team_id"],
                    "home_team_name": match["home_team"]["name"] if match.get("home_team") else "Unknown",
                    "away_team_name": match["away_team"]["name"] if match.get("away_team") else "Unknown",
                    "home_score": match["home_score"],
                    "away_score": match["away_score"],
                    # A Flex draw is decided on penalties, and the pair is stored;
                    # leaving it out of the flatten is why the page showed a draw
                    # and why the ingest re-wrote it every run (SB-1026).
                    "home_penalty_score": match.get("home_penalty_score"),
                    "away_penalty_score": match.get("away_penalty_score"),
                    "season_id": match["season_id"],
                    "season_name": match["season"]["name"] if match.get("season") else "Unknown",
                    "season_start_date": match["season"].get("start_date") if match.get("season") else None,
                    "age_group_id": match["age_group_id"],
                    "age_group_name": match["age_group"]["name"] if match.get("age_group") else "Unknown",
                    "home_age_group_id": match.get("home_age_group_id"),
                    "away_age_group_id": match.get("away_age_group_id"),
                    "match_type_id": match["match_type_id"],
                    "match_type_name": match["match_type"]["name"] if match.get("match_type") else "Unknown",
                    "division_id": match.get("division_id"),
                    "division_name": match["division"]["name"] if match.get("division") else "Unknown",
                    "match_status": match.get("match_status"),
                    "scoring_mode": match.get("scoring_mode", "manual"),
                    "created_by": match.get("created_by"),
                    "updated_by": match.get("updated_by"),
                    "source": match.get("source", "manual"),
                    "match_id": match.get("match_id"),
                    # A person locked the score; the ingest holds the feed's
                    # score and status for it (SB-1787).
                    "score_locked": bool(match.get("score_locked")),
                    # Tournament filing. Left out, an unchanged tournament
                    # rescrape reads as changed and is re-written every run
                    # (SB-1747) — the same trap as the shootout above.
                    "tournament_id": match.get("tournament_id"),
                    "tournament_group": match.get("tournament_group"),
                    "tournament_round": match.get("tournament_round"),
                    "tournament_round_order": match.get("tournament_round_order"),
                    "created_at": match["created_at"],
                    "updated_at": match["updated_at"],
                }
                # Only when the column exists: the ingest reads an absent key
                # as "not migrated here" and leaves location alone (SB-1874).
                if "location" in match:
                    flat_match["location"] = match["location"]
                return flat_match
            return None

        except Exception:
            logger.exception("Error getting match by external ID", external_match_id=external_match_id)
            return None

    def get_match_by_teams_and_date(
        self, home_team_id: int, away_team_id: int, match_date: str, age_group_id: int | None = None
    ) -> dict | None:
        """Get a match by home/away teams, date, and optionally age group.

        This is used as a fallback for deduplication when match_id is not populated
        (e.g., manually-entered matches without external match IDs).

        Args:
            home_team_id: Database ID of home team
            away_team_id: Database ID of away team
            match_date: ISO format date string (YYYY-MM-DD)
            age_group_id: Optional database ID of age group (recommended to avoid false matches)

        Returns:
            Match dict with flattened structure, or None if not found
        """
        try:
            query = (
                self.client.table("matches")
                .select("""
                    *,
                    home_team:teams!matches_home_team_id_fkey(id, name),
                    away_team:teams!matches_away_team_id_fkey(id, name),
                    season:seasons(id, name, start_date),
                    age_group:age_groups(id, name),
                    match_type:match_types(id, name),
                    division:divisions(id, name)
                """)
                .eq("home_team_id", home_team_id)
                .eq("away_team_id", away_team_id)
                .eq("match_date", match_date)
            )

            # Add age_group filter if provided (prevents matching different age groups)
            if age_group_id is not None:
                query = query.eq("age_group_id", age_group_id)

            response = query.limit(1).execute()

            if response.data and len(response.data) > 0:
                match = response.data[0]
                # Flatten to match format from get_match_by_id
                flat_match = {
                    "id": match["id"],
                    "match_date": match["match_date"],
                    "scheduled_kickoff": match.get("scheduled_kickoff"),
                    "home_team_id": match["home_team_id"],
                    "away_team_id": match["away_team_id"],
                    "home_team_name": match["home_team"]["name"] if match.get("home_team") else "Unknown",
                    "away_team_name": match["away_team"]["name"] if match.get("away_team") else "Unknown",
                    "home_score": match["home_score"],
                    "away_score": match["away_score"],
                    # A Flex draw is decided on penalties, and the pair is stored;
                    # leaving it out of the flatten is why the page showed a draw
                    # and why the ingest re-wrote it every run (SB-1026).
                    "home_penalty_score": match.get("home_penalty_score"),
                    "away_penalty_score": match.get("away_penalty_score"),
                    "season_id": match["season_id"],
                    "season_name": match["season"]["name"] if match.get("season") else "Unknown",
                    "season_start_date": match["season"].get("start_date") if match.get("season") else None,
                    "age_group_id": match["age_group_id"],
                    "age_group_name": match["age_group"]["name"] if match.get("age_group") else "Unknown",
                    "home_age_group_id": match.get("home_age_group_id"),
                    "away_age_group_id": match.get("away_age_group_id"),
                    "match_type_id": match["match_type_id"],
                    "match_type_name": match["match_type"]["name"] if match.get("match_type") else "Unknown",
                    "division_id": match.get("division_id"),
                    "division_name": match["division"]["name"] if match.get("division") else "Unknown",
                    "match_status": match.get("match_status"),
                    "scoring_mode": match.get("scoring_mode", "manual"),
                    "created_by": match.get("created_by"),
                    "updated_by": match.get("updated_by"),
                    "source": match.get("source", "manual"),
                    "match_id": match.get("match_id"),
                    # A person locked the score; the ingest holds the feed's
                    # score and status for it (SB-1787).
                    "score_locked": bool(match.get("score_locked")),
                    # Tournament filing. Left out, an unchanged tournament
                    # rescrape reads as changed and is re-written every run
                    # (SB-1747) — the same trap as the shootout above.
                    "tournament_id": match.get("tournament_id"),
                    "tournament_group": match.get("tournament_group"),
                    "tournament_round": match.get("tournament_round"),
                    "tournament_round_order": match.get("tournament_round_order"),
                    "created_at": match["created_at"],
                    "updated_at": match["updated_at"],
                }
                # Only when the column exists: the ingest reads an absent key
                # as "not migrated here" and leaves location alone (SB-1874).
                if "location" in match:
                    flat_match["location"] = match["location"]
                return flat_match
            return None

        except Exception:
            logger.exception("Error getting match by teams and date")
            return None

    @invalidates_cache(MATCHES_CACHE_PATTERN, PLAYOFF_CACHE_PATTERN, TOURNAMENTS_CACHE_PATTERN)
    def update_match_external_id(self, match_id: int, external_match_id: str) -> bool:
        """Update only the external match_id field on an existing match.

        This is used when a manually-entered match is matched with a scraped match,
        allowing future scrapes to use the external_match_id for deduplication.

        Args:
            match_id: Database ID of the match to update
            external_match_id: External match ID from match-scraper (e.g., "98966")

        Returns:
            True if update successful, False otherwise
        """
        try:
            response = (
                self.client.table("matches")
                .update(
                    {
                        "match_id": external_match_id,
                        "source": "match-scraper",  # Update source to indicate scraper now manages this
                    }
                )
                .eq("id", match_id)
                .execute()
            )

            if response.data:
                logger.info(
                    "Updated match with external match_id",
                    match_id=match_id,
                    external_match_id=external_match_id,
                )
                return True
            return False

        except Exception:
            logger.exception("Error updating match external_id")
            return False

    @invalidates_cache(MATCHES_CACHE_PATTERN, PLAYOFF_CACHE_PATTERN, TOURNAMENTS_CACHE_PATTERN)
    def create_match(
        self,
        home_team_id: int,
        away_team_id: int,
        match_date: str,
        season_id: int,
        home_score: int | None = None,
        away_score: int | None = None,
        match_status: str = "scheduled",
        source: str = "manual",
        match_id: str | None = None,
        age_group_id: int = 1,
        division_id: int | None = None,
        match_type_id: int | None = None,
        scheduled_kickoff: str | None = None,
        home_penalty_score: int | None = None,
        away_penalty_score: int | None = None,
        tournament_id: int | None = None,
        tournament_group: str | None = None,
        tournament_round: str | None = None,
        tournament_round_order: int | None = None,
        location: str | None = None,
    ) -> int | None:
        """Create a new match with pre-resolved IDs.

        Callers are responsible for resolving names to IDs before calling this
        method. The Celery task and API layer both do this already.

        Args:
            home_team_id: Database ID of home team
            away_team_id: Database ID of away team
            match_date: ISO format date string
            season_id: Database ID of season
            home_score: Home team score (optional)
            away_score: Away team score (optional)
            match_status: Match status (scheduled, live, completed, etc.)
            source: Data source (default: "manual", use "match-scraper" for external)
            match_id: External match ID for deduplication (optional)
            age_group_id: Database ID of age group (default: 1)
            division_id: Database ID of division (optional)
            match_type_id: Database ID of competition. Defaults to League when
                the caller does not know — but a caller reading a feed does
                know, and passing None used to be the only option: this method
                hardcoded League, which is how 68 Flex fixtures were created as
                League matches (SB-846/SB-847).
            home_penalty_score: Home shootout score, when a level match went to
                penalties. MLS NEXT Flex fixtures cannot end level (SB-1020).
            away_penalty_score: Away shootout score, same conditions.
            tournament_id: The tournament this match belongs to. A tournament
                match is filed on the tournament and has no division (SB-1747).
            tournament_group: The stored group value, already composed by
                dao.tournament_groups.compose_group — never a raw feed label.
            tournament_round: Round key (e.g. "group_stage").
            tournament_round_order: Position within the round.
            location: Venue and pitch as the feed sends it (SB-1874). Dropped,
                with a warning, on a database the column has not reached yet.

        Returns:
            Created match ID, or None on failure
        """
        try:
            # Validate division for match-scraper sourced matches. A tournament
            # match is the exception: it is filed on the tournament instead.
            if source == "match-scraper" and division_id is None and tournament_id is None:
                logger.error("Division is required for match-scraper sourced matches but was not provided")
                raise ValueError("Division is required for match-scraper sourced matches")

            # League when unstated. Every caller that reads a competition from
            # a feed should pass one; the default is for manual creation paths
            # that have no competition to read.
            match_type_id = match_type_id or 1

            data = {
                "match_date": match_date,
                "home_team_id": home_team_id,
                "away_team_id": away_team_id,
                "home_score": home_score,
                "away_score": away_score,
                "season_id": season_id,
                "age_group_id": age_group_id,
                "match_type_id": match_type_id,
                "division_id": division_id,
                "match_status": match_status,
                "source": source,
            }

            if match_id:
                data["match_id"] = match_id
            if scheduled_kickoff:
                data["scheduled_kickoff"] = scheduled_kickoff
            # Both or neither, and only on a level score — the two CHECK
            # constraints from 20260329000000_add_penalty_shootout_scores.sql.
            # Sending one alone, or either on a decided match, fails the insert
            # and loses the whole fixture rather than just the shootout.
            if home_penalty_score is not None and away_penalty_score is not None:
                data["home_penalty_score"] = home_penalty_score
                data["away_penalty_score"] = away_penalty_score
            if tournament_id is not None:
                data["tournament_id"] = tournament_id
                if tournament_group is not None:
                    data["tournament_group"] = tournament_group
                if tournament_round is not None:
                    data["tournament_round"] = tournament_round
                if tournament_round_order is not None:
                    data["tournament_round_order"] = tournament_round_order
            if location:
                data["location"] = location

            try:
                response = self.client.table("matches").insert(data).execute()
            except APIError as e:
                if "location" not in data or not _location_not_migrated(e):
                    raise
                logger.warning("matches.location is not migrated here; creating the match without it")
                data.pop("location")
                response = self.client.table("matches").insert(data).execute()

            if response.data and len(response.data) > 0:
                return response.data[0]["id"]
            return None

        except Exception:
            logger.exception("Error creating match")
            return None

    def tournament_exists(self, tournament_id: int) -> bool:
        """Whether a tournaments row with this id exists.

        Asked by ingest before filing a match on a tournament (SB-1747): the
        foreign key would reject an unknown id anyway, but as a failed insert
        that is retried three times and then lost in a worker log.

        Raises on a database error — "could not look" must not be recorded as
        "no such tournament".
        """
        response = self.client.table("tournaments").select("id").eq("id", tournament_id).limit(1).execute()
        return bool(response.data)

    @invalidates_cache(MATCHES_CACHE_PATTERN, PLAYOFF_CACHE_PATTERN, TOURNAMENTS_CACHE_PATTERN)
    def update_ingested_tournament_match(self, match_id: int, updates: dict) -> bool:
        """Write an ingest update to a match that is on a tournament.

        The ingest task writes league updates straight to the table. A
        tournament match goes through here so that, in a process sharing the
        API's cache, the tournament reads are cleared with the write (SB-1747).

        Returns whether a row was written. Raises on a database error; the
        cache is only cleared when the write did not raise.

        The clear only happens in a process that shares the API's cache
        (CACHE_ENABLED=true and a reachable REDIS_URL). The ingest worker
        has neither and cannot clear the API's cache, so there this is a
        plain write. The tournament page is then stale for about a minute at
        most: the tournament reads expire on a short TTL
        (TOURNAMENT_SCORE_CACHE_TTL in tournament_dao, SB-1756), and so does
        the single-match read (MATCH_BY_ID_CACHE_TTL, SB-2111).
        """
        response = self.client.table("matches").update(updates).eq("id", match_id).execute()
        return bool(response.data)

    # === Match Methods ===

    def get_all_matches(
        self,
        season_id: int | None = None,
        age_group_id: int | None = None,
        division_id: int | None = None,
        team_id: int | None = None,
        match_type: str | None = None,
        start_date: str | None = None,
        end_date: str | None = None,
        include_test: bool = False,
        *,
        raise_on_error: bool = False,
    ) -> list[dict]:
        """Get all matches with optional filters.

        Args:
            season_id: Filter by season ID
            age_group_id: Filter by age group ID
            division_id: Filter by division ID
            team_id: Filter by team ID (home or away)
            match_type: Filter by match type name
            start_date: Filter by start date (YYYY-MM-DD)
            end_date: Filter by end date (YYYY-MM-DD)
            include_test: SB-591 test partition. Real/anonymous viewers pass
                False (test matches hidden); admins + test users pass True.
            raise_on_error: Re-raise query failures instead of returning [].
                The default keeps the endpoints' behaviour; MT AI tools pass True
                so a failed read is not mistaken for "no matches" (SB-1142).
        """
        try:
            response_data = read_all_pages(
                lambda: self._all_matches_query(
                    season_id, age_group_id, division_id, team_id, start_date, end_date, include_test
                )
            )

            # Filter by match_type name if specified (post-query filtering)
            filtered_matches = response_data
            if match_type:
                filtered_matches = [
                    match for match in response_data if match.get("match_type", {}).get("name") == match_type
                ]

            # Flatten the response for easier use
            return [_flatten_match(match) for match in filtered_matches]

        except Exception:
            logger.exception("Error querying matches")
            if raise_on_error:
                raise
            return []

    def _all_matches_query(
        self,
        season_id: int | None,
        age_group_id: int | None,
        division_id: int | None,
        team_id: int | None,
        start_date: str | None,
        end_date: str | None,
        include_test: bool,
    ):
        """get_all_matches' query, newest first, built fresh for each page."""
        query = self.client.table(MATCHES_READ_RELATION).select("""
            *,
            home_team:teams!matches_home_team_id_fkey(id, name, club:clubs(id, name, logo_url)),
            away_team:teams!matches_away_team_id_fkey(id, name, club:clubs(id, name, logo_url)),
            season:seasons(id, name, start_date),
            age_group:age_groups(id, name),
            match_type:match_types(id, name),
            division:divisions(id, name, league_id, leagues!divisions_league_id_fkey(id, name)),
            tournament:tournaments(id, counts_for_power_rating)
        """)

        # Apply filters
        if not include_test:
            query = query.eq("is_test", False)
        if season_id:
            query = query.eq("season_id", season_id)
        # A team's matches at an age group follow the age group that team
        # fielded, which differs from the match's when it played up (SB-1444).
        if age_group_id and not team_id:
            query = query.eq("age_group_id", age_group_id)
        if division_id:
            query = query.eq("division_id", division_id)

        # Date range filters
        if start_date:
            query = query.gte("match_date", start_date)
        if end_date:
            query = query.lte("match_date", end_date)

        # For team_id, we need to match either home_team_id OR away_team_id
        if team_id and age_group_id:
            query = query.or_(team_age_group_filter(team_id, age_group_id))
        elif team_id:
            query = query.or_(f"home_team_id.eq.{team_id},away_team_id.eq.{team_id}")

        # id breaks ties within a day, so a page boundary cannot repeat or skip a match.
        return query.order("match_date", desc=True).order("id", desc=True)

    def get_season_results(
        self,
        season_id: int,
        age_group_id: int,
        league_ids: list[int] | tuple[int, ...],
        match_type_ids: list[int] | tuple[int, ...],
        statuses: tuple[str, ...] = ("completed", "forfeit"),
        include_test: bool = False,
    ) -> list[dict]:
        """A season's results at one age group across whole leagues (SB-1781).

        `get_all_matches` reads one response, and PostgREST caps a response at
        max_rows (1000): a league-wide season is more than that, so this filters
        in the database (league through the division embed, match type, status)
        and pages with `.range()`. Rows are in `get_all_matches`' flat shape.

        A match is read when it or either side is at the age group: a side that
        played up into another age group's match keeps its own age (SB-1444), and
        the caller decides per side (`effective_side_age_groups`).

        Paging stops on an empty page, not a short one: a server whose max_rows is
        below the page size returns short pages that are not the last.

        Raises on a database error: "could not read" must not look like "no results".
        """

        def build():
            query = (
                self.client.table(MATCHES_READ_RELATION)
                .select("""
                    *,
                    home_team:teams!matches_home_team_id_fkey(id, name, club:clubs(id, name, logo_url)),
                    away_team:teams!matches_away_team_id_fkey(id, name, club:clubs(id, name, logo_url)),
                    season:seasons(id, name, start_date),
                    age_group:age_groups(id, name),
                    match_type:match_types(id, name),
                    division:divisions!inner(id, name, league_id, leagues!divisions_league_id_fkey(id, name))
                """)
                .eq("season_id", season_id)
                .or_(_age_group_or_side(age_group_id))
                .in_("division.league_id", list(league_ids))
                .in_("match_type_id", list(match_type_ids))
                .in_("match_status", list(statuses))
            )
            if not include_test:
                query = query.eq("is_test", False)
            return query.order("match_date").order("id")

        return [_flatten_match(match) for match in read_all_pages(build)]

    def _season_id_by_name(self, season_name: str) -> int | None:
        """Resolve a season name to its id, or None when unknown."""
        response = self.client.table("seasons").select("id").eq("name", season_name).limit(1).execute()
        return response.data[0]["id"] if response.data else None

    def get_match_summary(
        self,
        season_name: str,
        score_from: str | None = None,
        score_to: str | None = None,
        include_test: bool = False,
    ) -> list[dict]:
        """Get match summary statistics grouped by age group, league, and division.

        Used by the match-scraper-agent to understand what MT already has
        and make smart decisions about what to scrape.

        Aggregated in the database (SB-1057). This used to read every
        non-cancelled match in the season — 5,272 rows for 2026-2027, in six
        paginated round trips — and count them in Python, which put the whole
        season on the wire to produce 119 rows of counts and tripped Supabase's
        gateway timeout on every cold call. The agent runs hours apart, so it was
        always the cold caller: it lost four consecutive production runs to it on
        2026-09-11/12.

        A match counts toward needs_score once SCORE_GRACE has passed since its
        kick-off rather than once the calendar day has ended (SB-1058). The grace
        is passed to the function rather than defined there, so this module stays
        the one place it is written down.

        Args:
            season_name: Season name, e.g. '2025-2026'.
            score_from: If set, only count needs_score for matches >= this date.
            score_to: If set, only count needs_score for matches <= this date.
            include_test: SB-591 test partition. Defaults False so the scraper
                agent's "what is missing" counts are not skewed by hand-created
                test fixtures, which are never scraped.
        """
        from datetime import date

        season_id = self._season_id_by_name(season_name)
        if season_id is None:
            return []

        now = datetime.now(UTC)
        response = self.client.rpc(
            "agent_match_summary",
            {
                "p_season_id": season_id,
                "p_now": now.isoformat(),
                "p_today": date.today().isoformat(),
                "p_score_from": score_from,
                "p_score_to": score_to,
                "p_score_grace": f"{SCORE_GRACE.total_seconds()} seconds",
                "p_kickoff_horizon_days": KICKOFF_HORIZON_DAYS,
                "p_include_test": include_test,
            },
        ).execute()

        # Shape kept byte-identical to the Python implementation this replaced:
        # the planner in match-scraper reads these keys, and the two ran
        # side by side against the live season to prove they agree.
        return [
            {
                "age_group": row["age_group"],
                "league": row["league"],
                "division": row["division"],
                "total": row["total"],
                "by_status": row["by_status"] or {},
                "needs_score": row["needs_score"],
                "needs_kickoff": row["needs_kickoff"],
                "date_range": {
                    "earliest": row["earliest"],
                    "latest": row["latest"],
                },
                "last_played_date": row["last_played_date"],
            }
            for row in (response.data or [])
        ]

    def get_bootstrap_divisions(self, season_name: str, include_test: bool = False) -> list[dict]:
        """Divisions that exist but hold no matches for this season (SB-839).

        The agent's targets are derived from matches MT already has, which makes
        a division with none of them invisible:

            no matches -> not advertised -> never scraped -> no matches

        That is not a hypothetical. On 2026-08-26, with the season's reference
        data fully in place, `get_match_summary("2026-2027")` returned exactly
        one target — `Unknown | Unknown`, a friendly with no division — so the
        agent would have scraped nothing at all for the new season.

        These are returned separately from `targets` rather than mixed in with
        a zero count, because they answer a different question. A target says
        "here is what MT has and what it is missing"; this says "MT has nothing
        here, go and look". The consumer needs the distinction: the first is
        incremental sync, the second is a first load.

        Age groups are deliberately absent. MT cannot know which age groups a
        brand-new division serves — nothing has ever been scraped for it — and
        guessing would send the scraper after combinations that do not exist
        (U13 has no Flex; U15 has no Pathway). The source feed carries that
        structure, so the scraper resolves it.

        Computed in the database by agent_bootstrap_divisions (SB-1080). This
        used to fetch the division_id of every match in the season — 5,331 rows
        in six round trips for 2026-2027, growing with every fixture — to find
        about twenty divisions. The rules live in that function now: retired
        leagues are never offered, test leagues only with include_test, and
        rows come back ordered by league then division.
        """
        season_id = self._season_id_by_name(season_name)
        if season_id is None:
            return []

        try:
            response = self.client.rpc(
                "agent_bootstrap_divisions",
                {"p_season_id": season_id, "p_include_test": include_test},
            ).execute()
        except Exception:
            # This runs inside the agent's status endpoint. Losing bootstrap
            # hints degrades discovery; raising would take down the whole plan.
            logger.exception("Error computing bootstrap divisions", season_name=season_name)
            return []

        return [
            {"division_id": row["division_id"], "division": row["division"], "league": row["league"]}
            for row in (response.data or [])
        ]

    def get_matches_by_team(
        self,
        team_id: int,
        season_id: int | None = None,
        age_group_id: int | None = None,
        include_test: bool = False,
    ) -> list[dict]:
        """Get all matches for a specific team.

        include_test gates the SB-591 test partition.
        """
        try:
            query = self.client.table(MATCHES_READ_RELATION).select("""
                *,
                home_team:teams!matches_home_team_id_fkey(id, name, club:clubs(id, name, logo_url)),
                away_team:teams!matches_away_team_id_fkey(id, name, club:clubs(id, name, logo_url)),
                season:seasons(id, name, start_date),
                age_group:age_groups(id, name),
                match_type:match_types(id, name),
                division:divisions(id, name),
                tournament:tournaments(id, counts_for_power_rating)
            """)

            if not include_test:
                query = query.eq("is_test", False)

            # At an age group, follow the age group this team fielded — not the
            # match's — so a side that played up still finds the match (SB-1444).
            if age_group_id:
                query = query.or_(team_age_group_filter(team_id, age_group_id))
            else:
                query = query.or_(f"home_team_id.eq.{team_id},away_team_id.eq.{team_id}")

            if season_id:
                query = query.eq("season_id", season_id)

            response = query.order("match_date", desc=True).execute()

            # Flatten response (same as get_all_matches)
            matches = []
            for match in response.data:
                flat_match = {
                    "id": match["id"],
                    "match_date": match["match_date"],
                    "scheduled_kickoff": match.get("scheduled_kickoff"),
                    "home_team_id": match["home_team_id"],
                    "away_team_id": match["away_team_id"],
                    "home_team_name": match["home_team"]["name"] if match.get("home_team") else "Unknown",
                    "away_team_name": match["away_team"]["name"] if match.get("away_team") else "Unknown",
                    "home_team_club": match["home_team"].get("club") if match.get("home_team") else None,
                    "away_team_club": match["away_team"].get("club") if match.get("away_team") else None,
                    "home_score": match["home_score"],
                    "away_score": match["away_score"],
                    # A Flex draw is decided on penalties, and the pair is stored;
                    # leaving it out of the flatten is why the page showed a draw
                    # and why the ingest re-wrote it every run (SB-1026).
                    "home_penalty_score": match.get("home_penalty_score"),
                    "away_penalty_score": match.get("away_penalty_score"),
                    "season_id": match["season_id"],
                    "season_name": match["season"]["name"] if match.get("season") else "Unknown",
                    "season_start_date": match["season"].get("start_date") if match.get("season") else None,
                    "age_group_id": match["age_group_id"],
                    "age_group_name": match["age_group"]["name"] if match.get("age_group") else "Unknown",
                    "home_age_group_id": match.get("home_age_group_id"),
                    "away_age_group_id": match.get("away_age_group_id"),
                    "match_type_id": match["match_type_id"],
                    "match_type_name": match["match_type"]["name"] if match.get("match_type") else "Unknown",
                    "division_id": match.get("division_id"),
                    "division_name": match["division"]["name"] if match.get("division") else "Unknown",
                    "division": match.get("division"),  # Include full division object with leagues
                    "match_status": match.get("match_status"),
                    "scoring_mode": match.get("scoring_mode", "manual"),
                    "created_by": match.get("created_by"),
                    "updated_by": match.get("updated_by"),
                    "source": match.get("source", "manual"),
                    "match_id": match.get("match_id"),  # External match identifier
                    # The Fixtures "Power Rating" chip: League + Flex + these (SB-2186).
                    "tournament_id": match.get("tournament_id"),
                    "in_rated_tournament": _in_rated_tournament(match),
                    "created_at": match.get("created_at"),
                    "updated_at": match.get("updated_at"),
                }
                matches.append(flat_match)

            return matches

        except Exception:
            logger.exception("Error querying matches by team")
            return []

    def get_match_preview(
        self,
        home_team_id: int,
        away_team_id: int,
        season_id: int | None = None,
        age_group_id: int | None = None,
        recent_count: int = 5,
        include_test: bool = False,
        match_type_id: int | None = None,
        home_age_group_id: int | None = None,
        away_age_group_id: int | None = None,
        *,
        raise_on_error: bool = False,
    ) -> dict:
        """Get match preview data: recent form, common opponents, and head-to-head history.

        Args:
            home_team_id: ID of the home team in the upcoming match
            away_team_id: ID of the away team in the upcoming match
            season_id: Season for recent form and common opponents (None = all seasons)
            age_group_id: Optional filter to restrict to a specific age group
            recent_count: How many recent matches to return per team
            include_test: SB-591 test partition gate
            match_type_id: The previewed match's competition; a qualifying one
                narrows recent form to qualifying competitions (SB-1346)
            home_age_group_id / away_age_group_id: one team's own season age,
                when it is not the match's: a pro academy's U15 side plays its
                league at U16 (SB-1908). Recent form and common opponents read
                each team at its own age; head-to-head keeps the match's cohort.

        Returns:
            Dict with home_team_recent, away_team_recent, common_opponents, head_to_head.
            A failed read returns them all empty, which looks like "none"; with
            raise_on_error it raises instead (mt-mcp's get_match_preview, SB-2185).
        """
        select_str = """
            *,
            home_team:teams!matches_home_team_id_fkey(id, name),
            away_team:teams!matches_away_team_id_fkey(id, name),
            season:seasons(id, name, start_date),
            age_group:age_groups(id, name),
            match_type:match_types(id, name),
            division:divisions(id, name)
        """

        def flatten(match: dict) -> dict:
            return {
                "id": match["id"],
                "match_date": match["match_date"],
                "scheduled_kickoff": match.get("scheduled_kickoff"),
                "home_team_id": match["home_team_id"],
                "away_team_id": match["away_team_id"],
                "home_team_name": match["home_team"]["name"] if match.get("home_team") else "Unknown",
                "away_team_name": match["away_team"]["name"] if match.get("away_team") else "Unknown",
                "home_score": match["home_score"],
                "away_score": match["away_score"],
                # A Flex draw is decided on penalties, and the pair is stored;
                # leaving it out of the flatten is why the page showed a draw
                # and why the ingest re-wrote it every run (SB-1026).
                "home_penalty_score": match.get("home_penalty_score"),
                "away_penalty_score": match.get("away_penalty_score"),
                "season_id": match["season_id"],
                "season_name": match["season"]["name"] if match.get("season") else "Unknown",
                "season_start_date": match["season"].get("start_date") if match.get("season") else None,
                "age_group_id": match["age_group_id"],
                "age_group_name": match["age_group"]["name"] if match.get("age_group") else "Unknown",
                "match_type_id": match["match_type_id"],
                "match_type_name": match["match_type"]["name"] if match.get("match_type") else "Unknown",
                "division_id": match.get("division_id"),
                "division_name": match["division"]["name"] if match.get("division") else "Unknown",
                "match_status": match.get("match_status"),
                "scoring_mode": match.get("scoring_mode", "manual"),
                "source": match.get("source", "manual"),
                "match_id": match.get("match_id"),
                "created_at": match.get("created_at"),
                "updated_at": match.get("updated_at"),
            }

        team_ages = {
            home_team_id: home_age_group_id or age_group_id,
            away_team_id: away_age_group_id or age_group_id,
        }

        def build_base_query(team_id: int):
            q = (
                self.client.table(MATCHES_READ_RELATION)
                .select(select_str)
                .or_(f"home_team_id.eq.{team_id},away_team_id.eq.{team_id}")
                .in_("match_status", ["completed", "forfeit"])
            )
            if not include_test:
                q = q.eq("is_test", False)
            if season_id:
                q = q.eq("season_id", season_id)
            if team_ages.get(team_id):
                q = q.eq("age_group_id", team_ages[team_id])
            return q

        def birth_year(age_group_name: str | None, season_name: str | None) -> int | None:
            """Derive a squad's birth year from its age group + season.

            Teams are stored per-club (one team_id shared across every age
            group), so an age group label like "U14" only identifies a squad
            when paired with the season it was played in. A U14 squad in
            2025-2026 was born in 2026 - 14 = 2012, and that same group of kids
            was U13 in 2024-2025 (2025 - 13 = 2012). Birth year therefore
            follows the cohort as it ages up year to year.
            """
            try:
                age_num = int(age_group_name.lstrip("Uu"))
                end_year = int(season_name.split("-")[-1])
            except (AttributeError, ValueError, TypeError, IndexError):
                return None
            return end_year - age_num

        try:
            types_resp = self.client.table("match_types").select("id, counts_for_qualification").execute()
            match_types = types_resp.data or []

            def scoped(q, type_ids: list[int] | None):
                return q if type_ids is None else q.in_("match_type_id", type_ids)

            # --- Recent form for each team ---
            # Every competition, unless the previewed match is a qualifying one.
            form_type_ids = form_match_type_ids(match_types, match_type_id)
            home_resp = (
                scoped(build_base_query(home_team_id), form_type_ids)
                .order("match_date", desc=True)
                .limit(recent_count)
                .execute()
            )
            away_resp = (
                scoped(build_base_query(away_team_id), form_type_ids)
                .order("match_date", desc=True)
                .limit(recent_count)
                .execute()
            )
            home_recent = [flatten(m) for m in (home_resp.data or [])]
            away_recent = [flatten(m) for m in (away_resp.data or [])]

            # --- Common opponents (season-scoped, League/Flex only) ---
            # Fetch all season matches for both teams to find shared opponents.
            # Only qualifying competitions compare like with like: a tournament
            # or friendly result is not evidence about a league match, and a
            # tournament draw must not turn up as a "shared" opponent (SB-1347).
            common_type_ids = qualifying_match_type_ids(match_types)
            home_all_resp = (
                scoped(build_base_query(home_team_id), common_type_ids).order("match_date", desc=True).execute()
            )
            away_all_resp = (
                scoped(build_base_query(away_team_id), common_type_ids).order("match_date", desc=True).execute()
            )
            home_all = [flatten(m) for m in (home_all_resp.data or [])]
            away_all = [flatten(m) for m in (away_all_resp.data or [])]

            def extract_opponents(matches: list[dict], team_id: int) -> dict[int, str]:
                """Return {opponent_id: opponent_name} excluding the two preview teams."""
                opps: dict[int, str] = {}
                for m in matches:
                    if m["home_team_id"] == team_id:
                        opp_id, opp_name = m["away_team_id"], m["away_team_name"]
                    else:
                        opp_id, opp_name = m["home_team_id"], m["home_team_name"]
                    # Exclude head-to-head matches between the two preview teams
                    if opp_id not in (home_team_id, away_team_id):
                        opps[opp_id] = opp_name
                return opps

            home_opps = extract_opponents(home_all, home_team_id)
            away_opps = extract_opponents(away_all, away_team_id)
            common_ids = sorted(set(home_opps) & set(away_opps), key=lambda i: home_opps[i])

            common_opponents = []
            for opp_id in common_ids:
                home_vs = [m for m in home_all if opp_id in (m["home_team_id"], m["away_team_id"])]
                away_vs = [m for m in away_all if opp_id in (m["home_team_id"], m["away_team_id"])]
                common_opponents.append(
                    {
                        "opponent_id": opp_id,
                        "opponent_name": home_opps[opp_id],
                        "home_team_matches": home_vs,
                        "away_team_matches": away_vs,
                    }
                )

            # --- Head-to-head history (same birth-year cohort, all seasons) ---
            # Teams are stored per-club, so this club pair can meet on the same
            # day across several age groups (U13/U14/U15/U16 are different kids).
            # We scope H2H to the previewed match's birth-year cohort so it
            # follows the SAME squad as it ages up year to year (U14 this season
            # ⇄ U13 last season), across every match type (league, tournament,
            # friendly) — tournament opponents need not share a league. If the
            # previewed age group / season can't be resolved, fall back to the
            # unfiltered list rather than returning nothing.
            target_birth_year = None
            if age_group_id and season_id:
                ag_lookup = self.client.table("age_groups").select("name").eq("id", age_group_id).execute()
                season_lookup = self.client.table("seasons").select("name").eq("id", season_id).execute()
                ag_name = ag_lookup.data[0]["name"] if ag_lookup.data else None
                season_name = season_lookup.data[0]["name"] if season_lookup.data else None
                target_birth_year = _birth_year_from_labels(ag_name, season_name)

            h2h_query = (
                self.client.table(MATCHES_READ_RELATION)
                .select(select_str)
                .or_(f"home_team_id.eq.{home_team_id},away_team_id.eq.{home_team_id}")
                .in_("match_status", ["completed", "forfeit"])
            )
            if not include_test:
                h2h_query = h2h_query.eq("is_test", False)
            h2h_resp = h2h_query.order("match_date", desc=True).execute()
            head_to_head = [
                flatten(m) for m in (h2h_resp.data or []) if away_team_id in (m["home_team_id"], m["away_team_id"])
            ]
            if target_birth_year is not None:
                head_to_head = [
                    m
                    for m in head_to_head
                    if _birth_year_from_labels(m["age_group_name"], m["season_name"]) == target_birth_year
                ]

            return {
                "home_team_id": home_team_id,
                "away_team_id": away_team_id,
                "home_team_recent": home_recent,
                "away_team_recent": away_recent,
                "common_opponents": common_opponents,
                "head_to_head": head_to_head,
            }

        except Exception:
            logger.exception("Error building match preview")
            if raise_on_error:
                raise
            return {
                "home_team_id": home_team_id,
                "away_team_id": away_team_id,
                "home_team_recent": [],
                "away_team_recent": [],
                "common_opponents": [],
                "head_to_head": [],
            }

    @invalidates_cache(MATCHES_CACHE_PATTERN, PLAYOFF_CACHE_PATTERN, TOURNAMENTS_CACHE_PATTERN)
    def add_match(
        self,
        home_team_id: int,
        away_team_id: int,
        match_date: str,
        home_score: int,
        away_score: int,
        season_id: int,
        age_group_id: int,
        match_type_id: int,
        division_id: int | None = None,
        status: str | None = "scheduled",
        created_by: str | None = None,
        source: str = "manual",
        external_match_id: str | None = None,
        scheduled_kickoff: str | None = None,
        home_age_group_id: int | None = None,
        away_age_group_id: int | None = None,
    ) -> bool:
        """Add a new match with audit trail and optional external match_id.

        home_age_group_id / away_age_group_id are for a side that played up or
        down (SB-1444); omitted or equal to age_group_id, they store as NULL.
        """
        try:
            data = {
                "match_date": match_date,
                "home_team_id": home_team_id,
                "away_team_id": away_team_id,
                "home_score": home_score,
                "away_score": away_score,
                "season_id": season_id,
                "age_group_id": age_group_id,
                "match_type_id": match_type_id,
                "source": source,
            }

            # Add optional fields
            if division_id:
                data["division_id"] = division_id
            if status:
                data["match_status"] = status  # Map status to match_status column
            if created_by:
                data["created_by"] = created_by
            if external_match_id:
                data["match_id"] = external_match_id
            if scheduled_kickoff:
                data["scheduled_kickoff"] = scheduled_kickoff
            for column, value in (("home_age_group_id", home_age_group_id), ("away_age_group_id", away_age_group_id)):
                if side_age_group(value, age_group_id) is not None:
                    data[column] = value

            response = self.client.table("matches").insert(data).execute()

            return bool(response.data)

        except APIError as e:
            error_dict = e.args[0] if e.args else {}
            if error_dict.get("code") == "23505":
                # Duplicate key violation
                logger.warning(
                    "Duplicate match detected",
                    home_team_id=home_team_id,
                    away_team_id=away_team_id,
                    match_date=match_date,
                    details=error_dict.get("details"),
                )
                raise DuplicateRecordError(
                    message="A match with these teams on this date already exists",
                    details=error_dict.get("details"),
                ) from e
            logger.exception("Error adding match")
            return False
        except Exception:
            logger.exception("Error adding match")
            return False

    @invalidates_cache(MATCHES_CACHE_PATTERN, PLAYOFF_CACHE_PATTERN, TOURNAMENTS_CACHE_PATTERN)
    def add_match_with_external_id(
        self,
        home_team_id: int,
        away_team_id: int,
        match_date: str,
        home_score: int,
        away_score: int,
        season_id: int,
        age_group_id: int,
        match_type_id: int,
        external_match_id: str,
        division_id: int | None = None,
        created_by: str | None = None,
        source: str = "match-scraper",
    ) -> bool:
        """Add a new match with external match_id and audit trail.

        This is a convenience wrapper around add_match() for backwards compatibility.
        Consider using add_match() directly with external_match_id parameter.
        """
        return self.add_match(
            home_team_id=home_team_id,
            away_team_id=away_team_id,
            match_date=match_date,
            home_score=home_score,
            away_score=away_score,
            season_id=season_id,
            age_group_id=age_group_id,
            match_type_id=match_type_id,
            division_id=division_id,
            created_by=created_by,
            source=source,
            external_match_id=external_match_id,
        )

    @invalidates_cache(MATCHES_CACHE_PATTERN, PLAYOFF_CACHE_PATTERN, TOURNAMENTS_CACHE_PATTERN)
    def update_match(
        self,
        match_id: int,
        home_team_id: int,
        away_team_id: int,
        match_date: str,
        home_score: int,
        away_score: int,
        season_id: int,
        age_group_id: int,
        match_type_id: int,
        division_id: int | None = None,
        status: str | None = None,
        updated_by: str | None = None,
        external_match_id: str | None = None,
        scheduled_kickoff: str | None = None,
        half_duration: int | None = None,
        home_penalty_score: int | _Unset | None = UNSET,
        away_penalty_score: int | _Unset | None = UNSET,
        home_age_group_id: int | _Unset | None = UNSET,
        away_age_group_id: int | _Unset | None = UNSET,
    ) -> dict | None:
        """Update an existing match with audit trail and optional external match_id.

        Returns the updated match data to avoid read-after-write consistency issues.
        """
        try:
            data = {
                "match_date": match_date,
                "home_team_id": home_team_id,
                "away_team_id": away_team_id,
                "home_score": home_score,
                "away_score": away_score,
                "season_id": season_id,
                "age_group_id": age_group_id,
                "match_type_id": match_type_id,
                "division_id": division_id,
            }

            # Add optional fields
            if status:
                data["match_status"] = status
            if updated_by:
                data["updated_by"] = updated_by
            if external_match_id is not None:  # Allow explicit None to clear match_id
                data["match_id"] = external_match_id
            if scheduled_kickoff is not None:  # Allow explicit None to clear scheduled_kickoff
                data["scheduled_kickoff"] = scheduled_kickoff
            # Minutes per half (SB-678). start_first_half is idempotent, so this
            # is the only way to correct a duration chosen wrongly at kickoff.
            if half_duration is not None:
                data["half_duration"] = half_duration
            # Shootout result, guarded like every other optional field above:
            # a caller that says nothing about penalties must not wipe one that
            # is already recorded.
            # UNSET means the caller said nothing, so an existing shootout
            # survives an unrelated write; an explicit None clears one that
            # should never have been recorded (SB-913).
            if home_penalty_score is not UNSET:
                data["home_penalty_score"] = home_penalty_score
            if away_penalty_score is not UNSET:
                data["away_penalty_score"] = away_penalty_score
            # Per-side age group (SB-1444): UNSET leaves a playing-up side as
            # it is; a value equal to the match's age group, or None, clears it.
            if home_age_group_id is not UNSET:
                data["home_age_group_id"] = side_age_group(home_age_group_id, age_group_id)
            if away_age_group_id is not UNSET:
                data["away_age_group_id"] = side_age_group(away_age_group_id, age_group_id)

            # Execute update
            response = self.client.table("matches").update(data).eq("id", match_id).execute()

            # Check if update actually affected any rows
            if not response.data or len(response.data) == 0:
                logger.warning("Update match failed - no rows affected", match_id=match_id)
                # Return None to signal failure
                return None

            # Clear cache BEFORE re-fetch to avoid returning stale cached data.
            # The @invalidates_cache decorator clears AFTER the function returns,
            # but get_match_by_id uses @dao_cache and would hit stale cache.
            clear_cache(MATCHES_CACHE_PATTERN)
            clear_cache(PLAYOFF_CACHE_PATTERN)
            clear_cache(TOURNAMENTS_CACHE_PATTERN)

            # Get the updated match to return with full relations.
            # include_test=True: read-back of an authorised write (SB-649 class)
            # — without it a PATCH against the TSC test world returns None and
            # the endpoint reports failure for an update that succeeded.
            return self.get_match_by_id(match_id, include_test=True)

        except Exception:
            logger.exception("Error updating match")
            return None

    def get_team_matches_through(self, team_id: int, age_group_id: int, through_date: str) -> list[dict]:
        """The team's matches at one age group on or before a day, newest first (SB-2116).

        Played or not; the caller picks. Test matches never: they are not a
        real team's record.
        """
        response = (
            self.client.table(MATCHES_READ_RELATION)
            .select("id, match_date, scheduled_kickoff, match_status, home_team_id, away_team_id, age_group_id")
            .or_(f"home_team_id.eq.{team_id},away_team_id.eq.{team_id}")
            .eq("age_group_id", age_group_id)
            .eq("is_test", False)
            .lte("match_date", through_date)
            .order("match_date", desc=True)
            .limit(20)
            .execute()
        )
        return response.data or []

    @dao_cache("matches:by_id:{match_id}:{include_test}", ttl=MATCH_BY_ID_CACHE_TTL)
    def get_match_by_id(
        self, match_id: int, include_test: bool = False, *, raise_on_error: bool = False
    ) -> dict | None:
        """Get a single match by ID with all related data.

        raise_on_error re-raises a failed read instead of returning None, so a
        caller can tell "no such match" from "could not check" (SB-1780).

        include_test gates the SB-591 test partition. The cache key varies by
        include_test so a test match fetched by an admin is never served from
        cache to a real viewer (and a real viewer's miss is never cached as the
        admin's answer).
        """
        try:
            query = (
                self.client.table(MATCHES_READ_RELATION)
                .select("""
                    *,
                    home_team:teams!matches_home_team_id_fkey(
                        id, name,
                        club:clubs(id, name, logo_url, primary_color, secondary_color),
                        division:divisions(id, leagues(sport_type)),
                        league:leagues(id, name)
                    ),
                    away_team:teams!matches_away_team_id_fkey(
                        id, name,
                        club:clubs(id, name, logo_url, primary_color, secondary_color),
                        league:leagues(id, name)
                    ),
                    season:seasons(id, name, start_date),
                    age_group:age_groups(id, name),
                    match_type:match_types(id, name),
                    division:divisions(id, name, leagues(id, name, sport_type)),
                    tournament:tournaments(id, name, logo_url, location, shootout_points)
                """)
                .eq("id", match_id)
            )
            if not include_test:
                query = query.eq("is_test", False)
            response = query.execute()

            if response.data and len(response.data) > 0:
                match = response.data[0]
                # Extract sport_type from division -> leagues (match division)
                division = match.get("division") or {}
                league = division.get("leagues") or {}
                sport_type = league.get("sport_type")

                # Fallback: get sport_type from home team's division -> league
                if not sport_type:
                    home_team = match.get("home_team") or {}
                    team_div = home_team.get("division") or {}
                    team_league = team_div.get("leagues") or {}
                    sport_type = team_league.get("sport_type", "soccer")

                tournament = match.get("tournament") or None

                # Per-team primary league (needed for tournament matches
                # where the match itself has no division/league but we
                # still want to know which league the teams come from).
                home_team_league = (match.get("home_team") or {}).get("league") or {}
                away_team_league = (match.get("away_team") or {}).get("league") or {}

                # Flatten the response to match the format from get_all_matches
                flat_match = {
                    "id": match["id"],
                    "match_date": match["match_date"],
                    "scheduled_kickoff": match.get("scheduled_kickoff"),
                    "home_team_id": match["home_team_id"],
                    "away_team_id": match["away_team_id"],
                    "home_team_name": match["home_team"]["name"] if match.get("home_team") else "Unknown",
                    "away_team_name": match["away_team"]["name"] if match.get("away_team") else "Unknown",
                    "home_team_club": match["home_team"].get("club") if match.get("home_team") else None,
                    "away_team_club": match["away_team"].get("club") if match.get("away_team") else None,
                    "home_team_league_name": home_team_league.get("name"),
                    "away_team_league_name": away_team_league.get("name"),
                    "home_score": match["home_score"],
                    "away_score": match["away_score"],
                    # A Flex draw is decided on penalties, and the pair is stored;
                    # leaving it out of the flatten is why the page showed a draw
                    # and why the ingest re-wrote it every run (SB-1026).
                    "home_penalty_score": match.get("home_penalty_score"),
                    "away_penalty_score": match.get("away_penalty_score"),
                    "season_id": match["season_id"],
                    "season_name": match["season"]["name"] if match.get("season") else "Unknown",
                    "season_start_date": match["season"].get("start_date") if match.get("season") else None,
                    "age_group_id": match["age_group_id"],
                    "age_group_name": match["age_group"]["name"] if match.get("age_group") else "Unknown",
                    "home_age_group_id": match.get("home_age_group_id"),
                    "away_age_group_id": match.get("away_age_group_id"),
                    "match_type_id": match["match_type_id"],
                    "match_type_name": match["match_type"]["name"] if match.get("match_type") else "Unknown",
                    "division_id": match.get("division_id"),
                    "division_name": match["division"]["name"] if match.get("division") else "Unknown",
                    "division": match.get("division"),  # Include full division object with leagues
                    "tournament_id": match.get("tournament_id"),
                    "tournament_name": tournament["name"] if tournament else None,
                    "tournament_logo_url": tournament.get("logo_url") if tournament else None,
                    # The venue ("Mesa, Arizona"): the Fest card shows kickoff in venue time (SB-1883)
                    "tournament_location": tournament.get("location") if tournament else None,
                    # A level match with a shootout is a PK win / loss here (MLS NEXT
                    # Fest, SB-2122). Needs migration 20261212120000 in place first.
                    "tournament_shootout_points": bool(tournament.get("shootout_points")) if tournament else False,
                    "tournament_group": match.get("tournament_group"),
                    "tournament_round": match.get("tournament_round"),
                    "location": match.get("location"),  # venue and pitch, from the feed (SB-1874)
                    "sport_type": sport_type,
                    "match_status": match.get("match_status"),
                    "scoring_mode": match.get("scoring_mode", "manual"),
                    "created_by": match.get("created_by"),
                    "updated_by": match.get("updated_by"),
                    "source": match.get("source", "manual"),
                    "match_id": match.get("match_id"),  # External match identifier
                    "created_at": match["created_at"],
                    "updated_at": match["updated_at"],
                    # Live match clock fields
                    "kickoff_time": match.get("kickoff_time"),
                    "halftime_start": match.get("halftime_start"),
                    "second_half_start": match.get("second_half_start"),
                    "match_end_time": match.get("match_end_time"),
                    "shootout_start": match.get("shootout_start"),  # live penalty shootout (SB-2127)
                    "shootout_best_of": match.get("shootout_best_of"),
                    "half_duration": match.get("half_duration", 45),
                    # The dispatcher loads with include_test=True and narrows the
                    # audience on this flag; dropping it made every rehearsal
                    # look real (SB-1534).
                    "is_test": bool(match.get("is_test", False)),
                }
                return flat_match
            else:
                return None

        except Exception:
            logger.exception("Error retrieving match by ID")
            if raise_on_error:
                raise
            return None

    @invalidates_cache(MATCHES_CACHE_PATTERN, TOURNAMENTS_CACHE_PATTERN)
    def delete_match(self, match_id: int) -> bool:
        """Delete a match."""
        try:
            self.client.table("matches").delete().eq("id", match_id).execute()

            return True  # Supabase delete returns empty data even on success

        except Exception:
            logger.exception("Error deleting match")
            return False

    def qualifying_match_type_names(self) -> set[str]:
        """The competitions flagged as counting towards cup qualification.

        Read from match_types.counts_for_qualification rather than listed in
        code, so a new qualifying competition is one flag in one row and every
        surface agrees (SB-849).
        """
        try:
            response = self.client.table("match_types").select("name").eq("counts_for_qualification", True).execute()
            return {row["name"] for row in (response.data or []) if row.get("name")}
        except Exception:
            logger.exception("Error reading qualifying match types")
            return set()

    def _match_type_names(self, match_type: str | None) -> set[str] | None:
        """Which competition names a `match_type` argument selects. None = all."""
        if match_type is None or match_type == STANDINGS_ALL:
            return None
        if match_type == STANDINGS_QUALIFYING:
            return self.qualifying_match_type_names()
        return {match_type}

    @dao_cache("matches:standings:{season_id}:{age_group_id}:{division_id}:{match_type}:{include_test}")
    def get_standings(
        self,
        season_id: int | None = None,
        age_group_id: int | None = None,
        division_id: int | None = None,
        match_type: str = "League",
        include_test: bool = False,
        *,
        raise_on_error: bool = False,
    ) -> dict:
        """
        Standings plus the coverage needed to read them honestly.

        Args:
            season_id: Filter by season
            age_group_id: Filter by age group
            division_id: Filter by division
            match_type: A competition name, "qualifying" (every competition
                flagged counts_for_qualification) or "all" (every competition).
            include_test: SB-591 test partition. A test match must not move a
                real team's points, so this is part of the cache key — the two
                audiences never share a computed table.
            raise_on_error: Re-raise failures instead of returning an empty
                table. The default keeps /api/table's behaviour; the MT AI
                get_standings tool passes True so a failed read is not
                mistaken for "no matches played" (SB-1496).

        Returns:
            {"standings": [...], "coverage": {...}}

        A single competition is a standing: every match counted was played
        between two teams in the table. A combined view is not. Flex brackets
        cut across Homegrown divisions, so folding Flex into a Homegrown table
        counts results against opponents the table does not list. That is a
        record, and `coverage` carries what the UI needs to say so — per
        CLAUDE.md, a cross-team statistic ships with its coverage or it does
        not ship.
        """
        try:
            names = self._match_type_names(match_type)
            combined = names is None or len(names) > 1

            logger.info(
                "generating league table from database",
                season_id=season_id,
                age_group_id=age_group_id,
                division_id=division_id,
                match_type=match_type,
            )

            # A combined view must not filter by division in the query: a
            # team's Flex matches carry the Flex bracket's division_id, so the
            # database filter would drop exactly the matches being combined.
            # The division work happens below, over team ids.
            fetch_division_id = None if combined else division_id
            matches = self._fetch_matches_for_standings(
                season_id, age_group_id, fetch_division_id, include_test=include_test
            )
            fixtures = filter_by_match_types(matches, names)
            matches = filter_completed_matches(fixtures)

            # `fixtures` is everything scheduled for the selection, played or
            # not, so an empty table can say "16 fixtures, none played yet"
            # rather than show a bare header (SB-1043).
            if not combined:
                # Everyone who played gets a row unless the table has guests:
                # they lose the row, their opponents keep the result (SB-1598).
                only_team_ids = None
                if division_id:
                    fixtures = filter_matches_in_division(fixtures, division_id)
                    matches = filter_matches_in_division(matches, division_id)
                    guests = self._guest_team_ids(season_id, age_group_id, division_id)
                    if guests:
                        only_team_ids = teams_in_division(fixtures, division_id) - guests
                return {
                    "standings": calculate_standings_with_extras(matches, only_team_ids),
                    "coverage": self._coverage(match_type, names, matches, None, len(fixtures)),
                }

            if not division_id:
                # No division asked for, so there is no outside-the-table.
                return {
                    "standings": calculate_standings_with_extras(matches),
                    "coverage": self._coverage(match_type, names, matches, None, len(fixtures)),
                }

            # The table is the division's teams; the matches counted are those
            # teams' matches in any of the selected competitions. The roster
            # comes from every fixture filed to the division, so a team with
            # only scheduled matches is still in the table it is registered
            # to — it has no row yet, but its fixtures count.
            roster = teams_in_division(fixtures, division_id) - self._guest_team_ids(
                season_id, age_group_id, division_id
            )
            counted = filter_matches_involving(matches, roster)
            scheduled = filter_matches_involving(fixtures, roster)

            return {
                "standings": calculate_standings_with_extras(counted, roster),
                "coverage": self._coverage(match_type, names, counted, roster, len(scheduled)),
            }

        except Exception:
            logger.exception("Error generating league table")
            if raise_on_error:
                raise
            return {"standings": [], "coverage": self._coverage(match_type, None, [], None)}

    @staticmethod
    def _coverage(
        match_type: str | None,
        names: set[str] | None,
        matches: list[dict],
        roster: set[int] | None,
        fixtures: int = 0,
    ) -> dict:
        """What the caller needs in order to caption the table truthfully."""
        against_outsiders, outsiders = (0, 0) if roster is None else count_outside_table_opponents(matches, roster)
        # How many played matches each selected competition contributes, zero
        # included: a combined view that is silently all League because no
        # Flex has been played yet looks like a bug until it says so.
        by_competition: dict[str, int] = dict.fromkeys(names or [], 0)
        for match in matches:
            name = (match.get("match_type") or {}).get("name")
            if name:
                by_competition[name] = by_competition.get(name, 0) + 1
        return {
            "match_type": match_type,
            "competitions": sorted(names) if names is not None else None,
            "matches_counted": len(matches),
            "fixtures": fixtures,
            "counted_by_competition": dict(sorted(by_competition.items())),
            "matches_vs_outside_table": against_outsiders,
            "teams_outside_table": outsiders,
            # Which of the counted competitions score a shootout (winner 2,
            # loser 1). The reader needs this to see why 1W 2D is worth 7,
            # and a combined table can hold both models at once (SB-1027).
            "shootout_points": shootout_competitions(matches),
        }

    @dao_cache("matches:team_active:{season_id}:{team_id}:{include_test}")
    def team_has_matches_in_season(self, team_id: int, season_id: int, include_test: bool = False) -> bool:
        """Whether a team has at least one match, home or away, in a season.

        What "active" means for get_my_team (SB-1322): derived from scraped
        fixtures, so a team that stops playing drops out and one that returns
        comes back with no flag to maintain. An existence check (`limit 1`), not a
        season's match list — PostgREST caps a response at 1000 rows, and a
        truncated list would read as "no matches".

        Raises on a failed query: returning False there would read as "inactive".
        """
        query = (
            self.client.table(MATCHES_READ_RELATION)
            .select("id")
            .eq("season_id", season_id)
            .or_(f"home_team_id.eq.{team_id},away_team_id.eq.{team_id}")
        )
        if not include_test:
            query = query.eq("is_test", False)
        return bool(query.limit(1).execute().data)

    def _match_counts(
        self, season_id: int | None = None, age_group_id: int | None = None, include_test: bool = False
    ) -> list[dict]:
        """Match counts per (division_id, age_group_id, match_type_id): `matches` and `played` (SB-2286).

        The database groups them (`match_counts` RPC): a few hundred rows
        instead of paging a season's 15,700 matches through PostgREST to count
        them here. Until the migration reaches an environment the RPC is
        missing, and the same rows are counted from a paged read, so a backend
        deployed ahead of its migration answers correctly, only slower.
        """
        try:
            rows = (
                self.client.rpc(
                    "match_counts",
                    {"p_season_id": season_id, "p_age_group_id": age_group_id, "p_include_test": include_test},
                )
                .execute()
                .data
            )
            return [{**row, "matches": int(row["matches"]), "played": int(row["played"])} for row in rows or []]
        except Exception as e:
            logger.warning("match_counts_rpc_unavailable", error=str(e)[:200])

        def build():
            query = self.client.table(MATCHES_READ_RELATION).select(
                "id, division_id, age_group_id, match_type_id, match_status, match_date"
            )
            if not include_test:
                query = query.eq("is_test", False)
            if season_id:
                query = query.eq("season_id", season_id)
            if age_group_id:
                query = query.eq("age_group_id", age_group_id)
            return query.order("id")

        return count_matches(read_all_pages(build))

    @dao_cache("matches:leagues_present:{season_id}:{include_test}")
    def get_leagues_present(self, season_id: int | None = None, include_test: bool = False) -> list[dict]:
        """How many matches each league has in a season.

        Returns `[{"league_id": int, "matches": int}, ...]` — a list, not a map
        keyed by league id, because this is cached: JSON has no integer keys, so
        a dict[int, int] comes back from Redis with string keys and every
        `counts[league_id]` lookup silently misses. The symptom would be every
        league reading as zero matches after the first cache fill, which is
        exactly the wrong answer for a filter that hides leagues with none.

        A league with no matches in the season being viewed has nothing to show,
        and offering it in a filter is the loading-skeleton failure CLAUDE.md
        warns about — a control promising data that is not coming.

        Matches carry a division, not a league, so this resolves through
        divisions. Deliberately NOT through `teams.league_id`: Flex has zero
        teams by that column, because its participants are Homegrown teams, and
        keying on it would hide the newest competition in the product.
        """
        try:
            rows = self._match_counts(season_id=season_id, include_test=include_test)

            divisions = self.client.table("divisions").select("id, league_id").execute().data or []
            league_of = {d["id"]: d.get("league_id") for d in divisions}

            counts: dict[int, int] = {}
            for row in rows:
                league_id = league_of.get(row.get("division_id"))
                if league_id is not None:
                    counts[league_id] = counts.get(league_id, 0) + row["matches"]
            return [{"league_id": league_id, "matches": n} for league_id, n in sorted(counts.items())]
        except Exception:
            logger.exception("Error counting matches per league")
            return []

    @dao_cache("matches:divisions_present:{season_id}:{age_group_id}:{include_test}")
    def get_divisions_present(
        self,
        season_id: int | None = None,
        age_group_id: int | None = None,
        include_test: bool = False,
    ) -> list[dict]:
        """How many fixtures each division holds for a season and age group.

        Returns `[{"division_id": int, "matches": int, "played": int}, ...]` —
        a list, not a map, for the same reason as get_leagues_present: this is
        cached, and a dict[int, int] comes back from Redis with string keys.

        A division with no fixtures at this age group has nothing to show. In
        2026-2027 U15 that is 11 of 12 Homegrown divisions — Pathway does not
        exist at U15, and Florida U15-U19 has sent nothing (SB-1021) — so a
        dropdown offering all 12 is eleven blank tables (SB-1035).

        `matches` and `played` are both returned because "no results yet" and
        "not played here" are different answers, and only the second means
        the division should be hidden.
        """
        try:
            rows = self._match_counts(season_id=season_id, age_group_id=age_group_id, include_test=include_test)

            counts: dict[int, dict[str, int]] = {}
            for counted in rows:
                division_id = counted.get("division_id")
                if division_id is None:
                    continue
                row = counts.setdefault(division_id, {"matches": 0, "played": 0})
                row["matches"] += counted["matches"]
                row["played"] += counted["played"]
            return [{"division_id": division_id, **row} for division_id, row in sorted(counts.items())]
        except Exception:
            logger.exception("Error counting matches per division")
            return []

    def league_family_divisions(self, league_id: int) -> tuple[set[int], set[int]]:
        """(division ids of this league and its child leagues, division ids of this league alone).

        A child league is one of its parent's competitions (Flex under
        Homegrown, SB-1039), so "what does Homegrown play" spans both. The
        second set is what identifies the league's *own* competition.
        """
        leagues = self.client.table("leagues").select("id, parent_league_id").execute().data or []
        family = {league_id} | {lg["id"] for lg in leagues if lg.get("parent_league_id") == league_id}
        divisions = self.client.table("divisions").select("id, league_id").execute().data or []
        in_family = {d["id"] for d in divisions if d.get("league_id") in family}
        own = {d["id"] for d in divisions if d.get("league_id") == league_id}
        return in_family, own

    @dao_cache("matches:competitions:{season_id}:{age_group_id}:{division_id}:{league_id}:{include_test}")
    def get_competitions_present(
        self,
        season_id: int | None = None,
        age_group_id: int | None = None,
        division_id: int | None = None,
        include_test: bool = False,
        league_id: int | None = None,
    ) -> list[dict]:
        """Which competitions this age group (and division, or league) actually plays.

        With `league_id` and no division, the answer spans the league and its
        child leagues — Homegrown's competitions are League and Flex, because
        Flex is a league whose parent is Homegrown (SB-1039). `in_division`
        then counts matches filed to the league's own conferences, so it still
        identifies the competition the league opens on.

        U13 and U14 play no Flex; U13/U14/U15 have no Pro Player Pathway
        divisions. A client needs to know that from the data, because the
        alternative is hardcoded age-group ids in the frontend that will rot
        the first time MLS Next moves the boundary (SB-834/SB-835).

        With a division, the answer is scoped to that division's teams rather
        than to matches carrying its division_id — a Homegrown division's teams
        play Flex under Flex bracket ids, and a Flex tab that never appeared
        for them would be the bug this exists to prevent.

        Returns one row per competition present, in display_order, with:

        - `matches` / `played` — all, and completed. They differ before a
          season starts, and "no results yet" is not the same answer as "this
          competition is not played here".
        - `in_division` — how many of those matches actually carry this
          division_id. Non-zero identifies the division's *own* competition
          (League for Northeast, Flex for Turnpike), which is what a standings
          screen should open on. Deriving that from the league's name instead
          would be the hardcoding this endpoint exists to remove.
        """
        try:
            own_division_ids: set[int] | None = None
            if division_id:
                # Scoped to the division's *teams*, so this needs the matches
                # themselves: one age group, about 1,700 rows.
                matches = self._fetch_matches_for_standings(season_id, age_group_id, None, include_test=include_test)
                roster = teams_in_division(matches, division_id)
                counted = count_matches(filter_matches_involving(matches, roster))
            else:
                # Counts alone answer it, grouped in the database (SB-2286).
                counted = self._match_counts(season_id=season_id, age_group_id=age_group_id, include_test=include_test)
                if league_id:
                    in_family, own_division_ids = self.league_family_divisions(league_id)
                    counted = [c for c in counted if c.get("division_id") in in_family]

            totals: dict[int, dict] = {}
            for count in counted:
                type_id = count.get("match_type_id")
                if type_id is None:
                    continue
                row = totals.setdefault(
                    type_id,
                    {"id": type_id, "name": count.get("match_type_name"), "matches": 0, "played": 0, "in_division": 0},
                )
                row["matches"] += count["matches"]
                row["played"] += count["played"]
                # "Own" is the division asked for, or — for a league query —
                # any conference the league holds directly rather than
                # through a child league.
                filed_to = count.get("division_id")
                if division_id:
                    own = filed_to == division_id
                else:
                    own = own_division_ids is not None and filed_to in own_division_ids
                if own:
                    row["in_division"] += count["matches"]

            if not totals:
                return []

            # The whole row rather than a column list: has_standings (SB-1037)
            # is read from it, and a backend deployed ahead of that migration
            # must still answer rather than 400 on the column name.
            reference = self.client.table("match_types").select("*").execute()
            by_id = {row["id"]: row for row in (reference.data or [])}

            present = []
            for type_id, row in totals.items():
                meta = by_id.get(type_id, {})
                present.append(
                    {
                        **row,
                        "name": meta.get("name") or row["name"],
                        "counts_for_qualification": bool(meta.get("counts_for_qualification")),
                        "display_order": meta.get("display_order"),
                        # Passed through, not coerced: None means the column
                        # does not exist yet, and a client treats that as
                        # "offer it" rather than hiding every competition.
                        "has_standings": meta.get("has_standings"),
                    }
                )

            # NULL display_order sorts last, as it does in the reference query.
            present.sort(key=lambda r: (r["display_order"] is None, r["display_order"] or 0, r["name"] or ""))
            return present

        except Exception:
            logger.exception("Error listing competitions present")
            return []

    def get_league_table(
        self,
        season_id: int | None = None,
        age_group_id: int | None = None,
        division_id: int | None = None,
        match_type: str = "League",
        include_test: bool = False,
    ) -> list[dict]:
        """Standings only. See get_standings for the coverage that goes with them."""
        return self.get_standings(
            season_id=season_id,
            age_group_id=age_group_id,
            division_id=division_id,
            match_type=match_type,
            include_test=include_test,
        )["standings"]

    def _fetch_matches_for_standings(
        self,
        season_id: int | None = None,
        age_group_id: int | None = None,
        division_id: int | None = None,
        include_test: bool = False,
    ) -> list[dict]:
        """
        Fetch matches from database for standings calculation.

        This is a thin data access method that only handles the query.
        All business logic is in pure functions.

        Args:
            season_id: Filter by season
            age_group_id: Filter by age group
            division_id: Filter by division
            include_test: SB-591 test partition gate

        Returns:
            List of match dictionaries from database
        """
        logger.info(
            "fetching matches for standings calculation from database",
            season_id=season_id,
            age_group_id=age_group_id,
            division_id=division_id,
        )

        def build():
            query = self.client.table(MATCHES_READ_RELATION).select("""
                *,
                home_team:teams!matches_home_team_id_fkey(id, name, division_id, club:clubs(id, name, logo_url)),
                away_team:teams!matches_away_team_id_fkey(id, name, division_id, club:clubs(id, name, logo_url)),
                match_type:match_types(*),
                tournament:tournaments(shootout_points)
            """)
            # match_types(*) rather than a column list on purpose: the standings
            # code reads shootout_points (SB-1027) and treats a missing key as
            # off, so a backend deployed before the migration lands still serves
            # tables instead of a 400 on the column name. The tournament's flag
            # (SB-2122) is named: its migration ships ahead of this code.

            # Apply database-level filters
            if not include_test:
                query = query.eq("is_test", False)
            if season_id:
                query = query.eq("season_id", season_id)
            if age_group_id:
                query = query.eq("age_group_id", age_group_id)
            if division_id:
                query = query.eq("division_id", division_id)
            return query.order("id")

        # A combined table reads a whole age group, past 1,000 rows (SB-2266).
        return read_all_pages(build)

    # === Division Guests (SB-1598) ===

    def _guest_team_ids(self, season_id: int | None, age_group_id: int | None, division_id: int | None) -> set[int]:
        """Teams that get no row in this table.

        A guest is per table, so a query that is not for one table has none.
        A failed read returns none too: a backend deployed ahead of the
        migration, or a blip here, must still serve standings.
        """
        if not (season_id and age_group_id and division_id):
            return set()
        try:
            response = (
                self.client.table("division_guests")
                .select("team_id")
                .eq("season_id", season_id)
                .eq("age_group_id", age_group_id)
                .eq("division_id", division_id)
                .execute()
            )
        except Exception:
            logger.warning("could not read division guests", exc_info=True)
            return set()
        return {row["team_id"] for row in response.data or []}

    def list_division_guests(
        self,
        season_id: int | None = None,
        age_group_id: int | None = None,
        division_id: int | None = None,
    ) -> list[dict]:
        """Guests with the names needed to read them, narrowed by what is given."""
        query = self.client.table("division_guests").select(
            "*, team:teams(id, name), division:divisions(id, name, leagues!divisions_league_id_fkey(name)),"
            " age_group:age_groups(id, name), season:seasons(id, name)"
        )
        if season_id:
            query = query.eq("season_id", season_id)
        if age_group_id:
            query = query.eq("age_group_id", age_group_id)
        if division_id:
            query = query.eq("division_id", division_id)
        return query.order("id").execute().data or []

    @invalidates_cache(MATCHES_CACHE_PATTERN)
    def add_division_guest(
        self,
        team_id: int,
        division_id: int,
        age_group_id: int,
        season_id: int,
        reason: str,
        created_by: str | None = None,
    ) -> dict:
        """Hide a team from one table. Adding it twice updates the reason."""
        response = (
            self.client.table("division_guests")
            .upsert(
                {
                    "team_id": team_id,
                    "division_id": division_id,
                    "age_group_id": age_group_id,
                    "season_id": season_id,
                    "reason": reason,
                    "created_by": created_by,
                },
                on_conflict="team_id,division_id,age_group_id,season_id",
            )
            .execute()
        )
        return response.data[0]

    @invalidates_cache(MATCHES_CACHE_PATTERN)
    def remove_division_guest(self, guest_id: int) -> bool:
        """Give a team its row back. False when there was no such guest."""
        response = self.client.table("division_guests").delete().eq("id", guest_id).execute()
        return bool(response.data)

    # === Live Match Methods ===

    @dao_cache("matches:live:{include_test}:{live_scored_only}", ttl=LIVE_MATCHES_CACHE_TTL)
    def get_live_matches(self, include_test: bool = False, live_scored_only: bool = True) -> list[dict]:
        """Get matches that are under way.

        Returns minimal data for the LIVE tab polling.

        `live_scored_only` (the default) narrows that to matches someone is
        actually live-scoring. A match marked in progress so its score can be
        typed in is under way too, but putting it on the LIVE tab promises a
        clock and an event feed nobody is driving (SB-910).

        include_test gates the SB-591 test partition. This is the endpoint an
        Android dry run drives, so a rehearsal must not appear on the public
        LIVE tab.

        Cached for LIVE_MATCHES_CACHE_TTL seconds, per both arguments: pass
        them by name, or the cache cannot build its key and is skipped. A
        failed read raises rather than returning [], which would tell every
        tab that nothing is live (SB-2285).
        """
        try:
            query = (
                self.client.table(MATCHES_READ_RELATION)
                .select("""
                    id,
                    match_status,
                    scoring_mode,
                    match_date,
                    home_score,
                    away_score,
                    home_penalty_score,
                    away_penalty_score,
                    kickoff_time,
                    home_team:teams!matches_home_team_id_fkey(id, name),
                    away_team:teams!matches_away_team_id_fkey(id, name)
                """)
                .eq("match_status", "live")
            )
            if live_scored_only:
                query = query.eq("scoring_mode", "live")
            if not include_test:
                query = query.eq("is_test", False)
            response = query.execute()

            # Flatten the response
            result = []
            for match in response.data or []:
                result.append(
                    {
                        "match_id": match["id"],
                        "match_status": match["match_status"],
                        "scoring_mode": match.get("scoring_mode", "manual"),
                        "match_date": match["match_date"],
                        "home_score": match["home_score"],
                        "away_score": match["away_score"],
                        # A Flex draw is decided on penalties, and the pair is stored;
                        # leaving it out of the flatten is why the page showed a draw
                        # and why the ingest re-wrote it every run (SB-1026).
                        "home_penalty_score": match.get("home_penalty_score"),
                        "away_penalty_score": match.get("away_penalty_score"),
                        "kickoff_time": match.get("kickoff_time"),
                        "home_team_name": match["home_team"]["name"] if match.get("home_team") else "Unknown",
                        "away_team_name": match["away_team"]["name"] if match.get("away_team") else "Unknown",
                    }
                )
            return result

        except Exception:
            logger.exception("Error getting live matches")
            raise

    def get_live_match_state(self, match_id: int, include_test: bool = False) -> dict | None:
        """Get full live match state including clock timestamps.

        Returns match data with clock fields for the live match view.

        include_test gates the SB-591 test partition.
        """
        try:
            query = (
                self.client.table(MATCHES_READ_RELATION)
                .select("""
                    *,
                    home_team:teams!matches_home_team_id_fkey(
                        id, name,
                        club:clubs(id, logo_url),
                        division:divisions(id, leagues(sport_type))
                    ),
                    away_team:teams!matches_away_team_id_fkey(id, name, club:clubs(id, logo_url)),
                    age_group:age_groups(id, name),
                    match_type:match_types(*),
                    tournament:tournaments(shootout_points),
                    division:divisions(id, name, leagues(id, name, sport_type))
                """)
                .eq("id", match_id)
            )
            if not include_test:
                query = query.eq("is_test", False)
            response = query.single().execute()

            if not response.data:
                return None

            match = response.data
            # Extract club logo URLs from nested team -> club relationships
            home_team = match.get("home_team") or {}
            away_team = match.get("away_team") or {}
            home_club = home_team.get("club") or {}
            away_club = away_team.get("club") or {}

            # Extract sport_type from division -> leagues
            division = match.get("division") or {}
            league = division.get("leagues") or {}
            sport_type = league.get("sport_type")

            # Fallback: get sport_type from home team's division -> league
            if not sport_type:
                team_div = home_team.get("division") or {}
                team_league = team_div.get("leagues") or {}
                sport_type = team_league.get("sport_type", "soccer")

            return {
                "match_id": match["id"],
                "match_status": match.get("match_status"),
                "scoring_mode": match.get("scoring_mode", "manual"),
                "match_date": match["match_date"],
                "scheduled_kickoff": match.get("scheduled_kickoff"),
                "home_score": match["home_score"],
                "away_score": match["away_score"],
                # A Flex draw is decided on penalties, and the pair is stored;
                # leaving it out of the flatten is why the page showed a draw
                # and why the ingest re-wrote it every run (SB-1026).
                "home_penalty_score": match.get("home_penalty_score"),
                "away_penalty_score": match.get("away_penalty_score"),
                "kickoff_time": match.get("kickoff_time"),
                "halftime_start": match.get("halftime_start"),
                "second_half_start": match.get("second_half_start"),
                "match_end_time": match.get("match_end_time"),
                # SB-2127: a live penalty shootout, and whether this match may
                # have one (Flex, a shootout-scoring tournament, a knockout).
                "shootout_start": match.get("shootout_start"),
                "shootout_best_of": match.get("shootout_best_of"),
                "shootout_eligible": shootout_eligible(match),
                "tournament_id": match.get("tournament_id"),
                "tournament_round": match.get("tournament_round"),
                "half_duration": match.get("half_duration", 45),
                "season_id": match.get("season_id"),
                "home_team_id": match["home_team_id"],
                "home_team_name": home_team.get("name", "Unknown"),
                "home_team_logo": home_club.get("logo_url"),
                "away_team_id": match["away_team_id"],
                "away_team_name": away_team.get("name", "Unknown"),
                "away_team_logo": away_club.get("logo_url"),
                "age_group_name": match["age_group"]["name"] if match.get("age_group") else None,
                "match_type_name": match["match_type"]["name"] if match.get("match_type") else None,
                "division_name": match["division"]["name"] if match.get("division") else None,
                "sport_type": sport_type,
            }

        except Exception:
            logger.exception("Error getting live match state", match_id=match_id)
            return None

    @invalidates_cache(MATCHES_CACHE_PATTERN, TOURNAMENTS_CACHE_PATTERN)
    def update_match_clock(
        self,
        match_id: int,
        action: str,
        updated_by: str | None = None,
        half_duration: int | None = None,
        occurred_at: str | None = None,
        best_of: int | None = None,
    ) -> dict | None:
        """Update match clock based on action.

        Args:
            match_id: The match to update
            action: Clock action - 'start_first_half', 'start_halftime',
                    'cancel_halftime', 'start_second_half', 'cancel_second_half',
                    'start_shootout', 'cancel_shootout', 'end_match'
            updated_by: UUID of user performing the action
            half_duration: Duration of each half in minutes (only for start_first_half)
            occurred_at: ISO timestamp to record instead of now (offline clients
                syncing a clock action after the fact)

        Returns:
            Updated match state or None on error
        """
        from datetime import datetime

        try:
            now = occurred_at or datetime.now(UTC).isoformat()
            data: dict = {"updated_by": updated_by} if updated_by else {}

            if action == "start_first_half":
                # Start the match - set kickoff time and status to live
                data["kickoff_time"] = now
                data["match_status"] = "live"
                # Starting the clock is what makes this a live-scored match, as
                # opposed to one someone merely marked in progress (SB-910).
                # Declared, not inferred from kickoff_time: a manager can start
                # a clock and then abandon live scoring, and the LIVE tab needs
                # to know the difference.
                data["scoring_mode"] = "live"
                # Set half duration if provided (default is 45)
                if half_duration:
                    data["half_duration"] = half_duration
            elif action == "start_halftime":
                # Mark halftime started
                data["halftime_start"] = now
            elif action == "cancel_halftime":
                # Roll back to the first half — from half time or, since
                # SB-1449, from a second half started by mistake. Clearing
                # both lets the derived clock resume as (now - kickoff_time),
                # the real game time since kickoff, including the time spent
                # mistakenly on the later clock.
                current = self.client.table("matches").select("halftime_start").eq("id", match_id).single().execute()
                if not current.data:
                    logger.warning("cancel_halftime rejected - match not found", match_id=match_id)
                    return None
                if not current.data.get("halftime_start"):
                    logger.warning(
                        "cancel_halftime rejected - halftime not started",
                        match_id=match_id,
                    )
                    return None
                data["halftime_start"] = None
                data["second_half_start"] = None
            elif action == "cancel_second_half":
                # Back to half time (SB-1449): the second half was started too
                # early. The half-time countdown resumes from halftime_start.
                data["second_half_start"] = None
            elif action == "start_second_half":
                # Start second half
                data["second_half_start"] = now
            elif action == "start_shootout":
                # Regulation ended level and goes to penalties (SB-2127). The
                # running score starts at 0-0 so viewers see the tally at once.
                data["shootout_start"] = now
                data["shootout_best_of"] = best_of or DEFAULT_SHOOTOUT_BEST_OF
                data["home_penalty_score"] = 0
                data["away_penalty_score"] = 0
            elif action == "cancel_shootout":
                # Pens were tapped by mistake (no kick recorded yet): back to
                # the end of the second half.
                data["shootout_start"] = None
                data["shootout_best_of"] = None
                data["home_penalty_score"] = None
                data["away_penalty_score"] = None
            elif action == "end_match":
                # End the match
                data["match_end_time"] = now
                data["match_status"] = "completed"
            else:
                logger.warning("Invalid clock action", action=action)
                return None

            response = self.client.table("matches").update(data).eq("id", match_id).execute()

            if not response.data:
                logger.warning("Clock update failed - no rows affected", match_id=match_id)
                return None

            logger.info(
                "match_clock_updated",
                match_id=match_id,
                action=action,
            )

            # Return updated state.
            #
            # include_test=True is required (SB-649): this reads back a row the
            # caller was already authorised to write, so re-applying the test
            # partition here would return None for a test match and make the
            # handler report a 500 for an update that actually succeeded.
            # Visibility is enforced on the read endpoints, not on a write's
            # own read-back.
            return self.get_live_match_state(match_id, include_test=True)

        except Exception:
            logger.exception("Error updating match clock", match_id=match_id, action=action)
            return None

    @invalidates_cache(MATCHES_CACHE_PATTERN, TOURNAMENTS_CACHE_PATTERN)
    def reopen_match(
        self,
        match_id: int,
        updated_by: str | None = None,
    ) -> dict | None:
        """Reopen a completed match — clear match_end_time, set status back to live.

        Score and existing events are preserved. Used to recover from accidental
        end_match clicks.
        """
        try:
            current = (
                self.client.table("matches")
                .select("match_status,match_end_time,second_half_start")
                .eq("id", match_id)
                .single()
                .execute()
            )

            if not current.data:
                logger.warning("Reopen failed - match not found", match_id=match_id)
                return None

            if current.data.get("match_status") != "completed":
                logger.warning(
                    "Reopen rejected - match not completed",
                    match_id=match_id,
                    current_status=current.data.get("match_status"),
                )
                return None

            data: dict = {
                "match_end_time": None,
                "match_status": "live",
            }
            if updated_by:
                data["updated_by"] = updated_by

            response = self.client.table("matches").update(data).eq("id", match_id).execute()

            if not response.data:
                logger.warning("Reopen failed - no rows affected", match_id=match_id)
                return None

            logger.info("match_reopened", match_id=match_id, updated_by=updated_by)
            # include_test=True — read-back of an authorised write (SB-649).
            return self.get_live_match_state(match_id, include_test=True)

        except Exception:
            logger.exception("Error reopening match", match_id=match_id)
            return None

    @invalidates_cache(MATCHES_CACHE_PATTERN, TOURNAMENTS_CACHE_PATTERN)
    def update_penalty_scores(
        self,
        match_id: int,
        home_penalty_score: int | None,
        away_penalty_score: int | None,
        updated_by: str | None = None,
    ) -> bool:
        """Write a live shootout's running score (SB-2127). True on success."""
        try:
            data: dict = {
                "home_penalty_score": home_penalty_score,
                "away_penalty_score": away_penalty_score,
            }
            if updated_by:
                data["updated_by"] = updated_by
            response = self.client.table("matches").update(data).eq("id", match_id).execute()
            return bool(response.data)
        except Exception:
            logger.exception("Error updating penalty scores", match_id=match_id)
            return False

    @invalidates_cache(MATCHES_CACHE_PATTERN, TOURNAMENTS_CACHE_PATTERN)
    def record_shootout(
        self,
        match_id: int,
        best_of: int,
        shootout_start: str,
        home_penalty_score: int,
        away_penalty_score: int,
        updated_by: str | None = None,
    ) -> bool:
        """Mark a finished match as settled by a shootout recorded afterwards (SB-2129).

        Sets the shootout's format and start alongside the score the kicks
        add up to, so the live view shows the kicks. True on success.
        """
        try:
            data: dict = {
                "shootout_start": shootout_start,
                "shootout_best_of": best_of,
                "home_penalty_score": home_penalty_score,
                "away_penalty_score": away_penalty_score,
            }
            if updated_by:
                data["updated_by"] = updated_by
            response = self.client.table("matches").update(data).eq("id", match_id).execute()
            return bool(response.data)
        except Exception:
            logger.exception("Error recording shootout", match_id=match_id)
            return False

    @invalidates_cache(MATCHES_CACHE_PATTERN)
    def update_match_score(
        self,
        match_id: int,
        home_score: int,
        away_score: int,
        updated_by: str | None = None,
    ) -> dict | None:
        """Update match score (used when posting a goal).

        Args:
            match_id: The match to update
            home_score: New home team score
            away_score: New away team score
            updated_by: UUID of user performing the action

        Returns:
            Updated match state or None on error
        """
        try:
            data = {
                "home_score": home_score,
                "away_score": away_score,
            }
            if updated_by:
                data["updated_by"] = updated_by

            response = self.client.table("matches").update(data).eq("id", match_id).execute()

            if not response.data:
                logger.warning("Score update failed - no rows affected", match_id=match_id)
                return None

            logger.info(
                "match_score_updated",
                match_id=match_id,
                home_score=home_score,
                away_score=away_score,
            )

            # include_test=True — read-back of an authorised write (SB-649).
            return self.get_live_match_state(match_id, include_test=True)

        except Exception:
            logger.exception("Error updating match score", match_id=match_id)
            return None

    def get_agent_matches(
        self,
        team: str,
        age_group: str,
        league: str,
        division: str,
        season: str,
        start_date: str | None = None,
        end_date: str | None = None,
        include_test: bool = False,
    ) -> list[dict]:
        """Get individual match records for the audit agent's comparison step.

        Returns matches involving the specified team (home or away) in the
        given age-group/league/division/season. Used by GET /api/agent/matches.

        Args:
            team:       MT canonical team name, e.g. "IFA".
            age_group:  e.g. "U14".
            league:     e.g. "Homegrown".
            division:   e.g. "Northeast".
            season:     e.g. "2025-2026".
            start_date: If set, only return matches on or after this date (YYYY-MM-DD).
            end_date:   If set, only return matches on or before this date (YYYY-MM-DD).
            include_test: SB-591 test partition. Defaults False so the audit
                agent never reports a test fixture as a real-data discrepancy.

        Returns:
            List of match dicts with fields the audit comparator expects.
        """
        # Resolve IDs for the reference dimensions
        season_resp = self.client.table("seasons").select("id").eq("name", season).limit(1).execute()
        if not season_resp.data:
            logger.warning("get_agent_matches.season_not_found", season=season)
            return []
        season_id = season_resp.data[0]["id"]

        ag_resp = self.client.table("age_groups").select("id").eq("name", age_group).limit(1).execute()
        if not ag_resp.data:
            logger.warning("get_agent_matches.age_group_not_found", age_group=age_group)
            return []
        age_group_id = ag_resp.data[0]["id"]

        # Resolve division_id via league join
        div_resp = (
            self.client.table("divisions")
            .select("id, leagues!divisions_league_id_fkey(name)")
            .eq("name", division)
            .execute()
        )
        division_id = None
        for row in div_resp.data or []:
            if row.get("leagues") and row["leagues"].get("name") == league:
                division_id = row["id"]
                break
        if division_id is None:
            logger.warning("get_agent_matches.division_not_found", division=division, league=league)
            return []

        # Resolve team IDs matching the given name
        team_resp = self.client.table("teams").select("id").eq("name", team).execute()
        team_ids = [r["id"] for r in (team_resp.data or [])]
        if not team_ids:
            logger.warning("get_agent_matches.team_not_found", team=team)
            return []

        # Build OR filter for home/away team membership
        or_filter = ",".join(
            [f"home_team_id.eq.{tid}" for tid in team_ids] + [f"away_team_id.eq.{tid}" for tid in team_ids]
        )

        try:
            query = (
                self.client.table(MATCHES_READ_RELATION)
                .select(
                    "match_id, match_date, scheduled_kickoff, home_score, away_score, match_status, "
                    "home_team:teams!matches_home_team_id_fkey(name), "
                    "away_team:teams!matches_away_team_id_fkey(name)"
                )
                .eq("season_id", season_id)
                .eq("age_group_id", age_group_id)
                .eq("division_id", division_id)
                .neq("match_status", "cancelled")
            )
            if not include_test:
                query = query.eq("is_test", False)
            if start_date:
                query = query.gte("match_date", start_date)
            if end_date:
                query = query.lte("match_date", end_date)
            response = query.or_(or_filter).order("match_date", desc=False).execute()
        except Exception:
            logger.exception("get_agent_matches.query_error", team=team)
            return []

        results = []
        for m in response.data or []:
            # Format match_time as "HH:MM" from scheduled_kickoff (UTC)
            match_time = None
            if m.get("scheduled_kickoff"):
                try:
                    from datetime import datetime

                    kt = datetime.fromisoformat(m["scheduled_kickoff"].replace("Z", "+00:00"))
                    if kt.hour or kt.minute:
                        match_time = kt.strftime("%H:%M")
                except (ValueError, AttributeError):
                    pass

            results.append(
                {
                    "external_match_id": m.get("match_id"),
                    "home_team": m["home_team"]["name"] if m.get("home_team") else None,
                    "away_team": m["away_team"]["name"] if m.get("away_team") else None,
                    "match_date": m["match_date"],
                    "match_time": match_time,
                    "home_score": m.get("home_score"),
                    "away_score": m.get("away_score"),
                    "match_status": m.get("match_status"),
                    "age_group": age_group,
                    "league": league,
                    "division": division,
                    "season": season,
                }
            )

        logger.info(
            "get_agent_matches.done",
            team=team,
            age_group=age_group,
            count=len(results),
        )
        return results

    def get_agent_season_matches(
        self,
        season_id: int,
        start_date: str | None = None,
        end_date: str | None = None,
        league_ids: list[int] | None = None,
        page: int = 0,
        page_size: int = AGENT_SEASON_PAGE,
        include_test: bool = False,
    ) -> list[dict]:
        """One page of a season's matches for the reconcile (SB-1787).

        match-scraper's reconcile compares past MT matches with the official
        feed and resends what differs. It needs every match in the window, not
        one team's, so this pages: page `n` is rows `n * page_size` onwards in
        (match_date, id) order. The caller asks for pages 0, 1, 2… and stops at
        the first **empty** page — not a short one — and reads every page
        before sending a change, because a re-dated match moves between pages.

        A page is filled with `.range()` until it holds `page_size` rows or the
        database has no more, so a server whose max_rows is below the page size
        still returns full pages and the offsets of later pages stay right.

        `league_ids` keeps matches whose division is in one of those leagues;
        that leaves out tournament and other division-less matches, which have
        no league. Every status is returned, cancelled included: whether a
        difference is worth resending is the reconcile's call.

        `entered_by_person` is whether `source` is outside FEED_SOURCES — the
        row was entered by a person, the same test the ingest worker uses.
        updated_by is not the signal (the legacy sync endpoint stamps it for the
        scraper, and any edit sets it for good) and is not returned. A person
        who edits a *scraped* row's score is not visible here until a score
        provenance column exists.

        Raises on a database error: "could not read" must not look like "no
        matches", or the reconcile would conclude MT is missing the season.
        """
        page_size = max(1, min(int(page_size), AGENT_SEASON_PAGE_MAX))
        start = max(0, int(page)) * page_size

        columns = _AGENT_SEASON_COLUMNS + (
            ", division:divisions!inner(league_id)" if league_ids else ", division:divisions(league_id)"
        )

        rows: list[dict] = []
        while len(rows) < page_size:
            query = self.client.table(MATCHES_READ_RELATION).select(columns).eq("season_id", season_id)
            if league_ids:
                query = query.in_("division.league_id", list(league_ids))
            if not include_test:
                query = query.eq("is_test", False)
            if start_date:
                query = query.gte("match_date", start_date)
            if end_date:
                query = query.lte("match_date", end_date)
            offset = start + len(rows)
            chunk = (query.order("match_date").order("id").range(offset, start + page_size - 1).execute()).data or []
            if not chunk:
                break
            rows.extend(chunk)

        return [
            {
                "id": m["id"],
                "match_id": m.get("match_id"),
                "match_date": m.get("match_date"),
                "match_status": m.get("match_status"),
                "home_team_id": m.get("home_team_id"),
                "home_team_name": (m.get("home_team") or {}).get("name"),
                "away_team_id": m.get("away_team_id"),
                "away_team_name": (m.get("away_team") or {}).get("name"),
                "home_score": m.get("home_score"),
                "away_score": m.get("away_score"),
                "home_penalty_score": m.get("home_penalty_score"),
                "away_penalty_score": m.get("away_penalty_score"),
                "division_id": m.get("division_id"),
                "league_id": (m.get("division") or {}).get("league_id"),
                "match_type": (m.get("match_type") or {}).get("name"),
                "source": m.get("source"),
                "entered_by_person": (m.get("source") or "match-scraper") not in FEED_SOURCES,
                "score_locked": bool(m.get("score_locked")),
            }
            for m in rows[:page_size]
        ]

    @invalidates_cache(MATCHES_CACHE_PATTERN, PLAYOFF_CACHE_PATTERN, TOURNAMENTS_CACHE_PATTERN)
    def cancel_match(
        self,
        home_team: str,
        away_team: str,
        match_date: str,
        age_group: str,
        league: str,
        division: str,
        season: str,
    ) -> bool:
        """Mark a match as cancelled by natural key.

        Only cancels matches with no score (home_score IS NULL) to avoid
        accidentally cancelling completed matches.

        Returns True if a match was found and cancelled, False if not found.
        """
        # Resolve dimension IDs (same pattern as get_agent_matches)
        season_resp = self.client.table("seasons").select("id").eq("name", season).limit(1).execute()
        if not season_resp.data:
            logger.warning("cancel_match.season_not_found", season=season)
            return False
        season_id = season_resp.data[0]["id"]

        ag_resp = self.client.table("age_groups").select("id").eq("name", age_group).limit(1).execute()
        if not ag_resp.data:
            logger.warning("cancel_match.age_group_not_found", age_group=age_group)
            return False
        age_group_id = ag_resp.data[0]["id"]

        div_resp = (
            self.client.table("divisions")
            .select("id, leagues!divisions_league_id_fkey(name)")
            .eq("name", division)
            .execute()
        )
        division_id = None
        for row in div_resp.data or []:
            if row.get("leagues") and row["leagues"].get("name") == league:
                division_id = row["id"]
                break
        if division_id is None:
            logger.warning("cancel_match.division_not_found", division=division, league=league)
            return False

        home_resp = self.client.table("teams").select("id").eq("name", home_team).execute()
        home_ids = [r["id"] for r in (home_resp.data or [])]
        away_resp = self.client.table("teams").select("id").eq("name", away_team).execute()
        away_ids = [r["id"] for r in (away_resp.data or [])]
        if not home_ids or not away_ids:
            logger.warning("cancel_match.team_not_found", home_team=home_team, away_team=away_team)
            return False

        or_parts = [f"and(home_team_id.eq.{hid},away_team_id.eq.{aid})" for hid in home_ids for aid in away_ids]
        resp = (
            self.client.table("matches")
            .select("id, home_score")
            .eq("season_id", season_id)
            .eq("age_group_id", age_group_id)
            .eq("division_id", division_id)
            .eq("match_date", match_date)
            .is_("home_score", "null")  # safety: never cancel scored matches
            .or_(",".join(or_parts))
            .limit(1)
            .execute()
        )

        if not resp.data:
            logger.warning(
                "cancel_match.not_found",
                home_team=home_team,
                away_team=away_team,
                match_date=match_date,
            )
            return False

        internal_id = resp.data[0]["id"]
        self.client.table("matches").update({"match_status": "cancelled"}).eq("id", internal_id).execute()
        logger.info(
            "cancel_match.done",
            internal_id=internal_id,
            home_team=home_team,
            away_team=away_team,
            match_date=match_date,
        )
        return True

    # Admin CRUD methods for reference data have been moved to:
    # - SeasonDAO (seasons, age_groups)
    # - LeagueDAO (leagues, divisions)
    # - MatchTypeDAO (match_types)
    # Team methods moved to TeamDAO - see dao/team_dao.py
    # Club methods moved to ClubDAO - see dao/club_dao.py
    # User profile and player methods moved to PlayerDAO - see dao/player_dao.py
