"""
Tournament Data Access Object.

Handles all database operations for tournaments, including:
- Tournament CRUD
- Tournament match creation (with auto-create of lightweight opponent teams)
- Public read: tournament list and detail with match results
"""

import structlog
from postgrest.exceptions import APIError

from dao.base_dao import MATCHES_READ_RELATION, BaseDAO, dao_cache, invalidates_cache
from dao.conference_standings import (
    build_conference_standings,
    is_ppp_conference,
    main_event_start,
    result_days,
    rows_through,
    team_conference_id,
    tournament_day,
)
from dao.tournament_announcement import normalize_announcement
from dao.tournament_brackets import build_bracket_options
from dao.tournament_filters import (
    DEFAULT_LIMIT,
    TEAM_SEARCH_DEFAULT_LIMIT,
    build_filters_payload,
    build_schedule_facets,
    build_team_index,
    club_match_filter,
    conference_divisions,
    conference_match_filter,
    empty_page,
    league_conference_ids,
    league_match_ids,
    league_team_ages,
    match_sides,
    match_stage,
    normalize_team_query,
    page_order_ids,
    search_team_index,
    side_leagues,
    stage_needs_groups,
    stage_query_filter,
    team_league,
    unavailable_filters_payload,
)

logger = structlog.get_logger()

TOURNAMENTS_CACHE_PATTERN = "mt:dao:tournaments:*"
# Tournament matches ARE matches — writing one must also bust the matches
# cache (get_match_by_id is @dao_cache under mt:dao:matches:by_id:*). Without
# this, a re-read after a tournament-score write returns the stale pre-write
# row: the SB-77 follower-notify detector sees no change and never fires, and
# even when it does the dispatcher formats the push with the stale score.
MATCHES_CACHE_PATTERN = "mt:dao:matches:*"
# Creating a lightweight opponent adds a row the cached team lists must show —
# otherwise the next Add Match still can't pick it and creates it again (SB-817).
TEAMS_CACHE_PATTERN = "mt:dao:teams:*"

# match_type_id=2 is "Tournament" (seed data)
TOURNAMENT_MATCH_TYPE_ID = 2

VALID_ROUNDS = {
    "group_stage",
    "crossover",
    "round_of_32",
    "round_of_16",
    "quarterfinal",
    "semifinal",
    "final",
    "third_place",
    "wildcard",
    "silver_semifinal",
    "bronze_semifinal",
    "silver_final",
    "bronze_final",
    "showcase",
    "consolation",
    "placement_final",
}

# The columns of one tournament, shared by every tournament read so a new
# column (announcement, SB-1797) reaches the index, the admin list and the
# detail endpoint alike.
TOURNAMENT_SELECT = (
    "id, name, season_id, start_date, end_date, location, description, is_active, logo_url, announcement,"
    # SB-2037: needs the 20261206120000 migration.
    " instagram_handle, instagram_hashtags"
)

# The columns of one match in a tournament's match list. Shared by the detail
# endpoint and the paged one so a row is the same shape from either (SB-1749).
# The tournament is joined for its shootout_points flag (SB-2122), one column
# only: PostgREST would otherwise send the whole tournament row with every
# match. Its migration ships ahead of this code. _flatten_clubs reduces it to
# the one flag.
TOURNAMENT_MATCH_SELECT = """
                    id,
                    match_date,
                    scheduled_kickoff,
                    match_status,
                    home_score,
                    away_score,
                    home_penalty_score,
                    away_penalty_score,
                    tournament_group,
                    tournament_round,
                    tournament_round_order,
                    location,
                    age_group:age_groups!matches_age_group_id_fkey(id, name),
                    home_team:teams!matches_home_team_id_fkey(id, name, club:clubs(id, name, logo_url)),
                    away_team:teams!matches_away_team_id_fkey(id, name, club:clubs(id, name, logo_url)),
                    tournament:tournaments(shootout_points)
                """

# The same columns without matches.location, for a database the SB-1874
# migration has not reached: the match list loses its pitch, not its page.
TOURNAMENT_MATCH_SELECT_WITHOUT_LOCATION = TOURNAMENT_MATCH_SELECT.replace("\n                    location,", "", 1)

# Postgres's "column does not exist", passed through by PostgREST.
_UNDEFINED_COLUMN = "42703"


def _location_not_migrated(error: APIError) -> bool:
    """Whether a match read failed only because matches.location does not exist yet (SB-1874)."""
    return error.code == _UNDEFINED_COLUMN and "location" in str(error.message or "")


# PostgREST's "requested range not satisfiable": an offset past the last row
# of a counted query. For a pager that is an empty page, not a failure.
_RANGE_NOT_SATISFIABLE = "PGRST103"

# PostgREST's "could not find the function in the schema cache": the facets
# migration has not reached this database yet. The one facet failure that
# degrades to "unavailable"; anything else is a real error.
_FUNCTION_NOT_FOUND = "PGRST202"

# How long a tournament read that carries scores or match counts stays cached.
# The ingest worker cannot clear this cache: it runs without CACHE_ENABLED or
# REDIS_URL, in a different cluster from the API's Redis, so @invalidates_cache
# is a no-op there. These reads are bounded by this TTL instead, and a scraped
# score or a newly created match shows within about a minute (SB-1756).
TOURNAMENT_SCORE_CACHE_TTL = 60

# The match pages and their facets are score-bearing too. Short also keeps the
# keys of a big event expiring on their own instead of piling up for a day.
TOURNAMENT_PAGE_CACHE_TTL = TOURNAMENT_SCORE_CACHE_TTL

# PostgREST's row cap per response; lookups that can exceed it are read in
# pages of this size.
_READ_PAGE = 1000

# The match columns the day, conference, league and stage facets are computed from.
_SIDE_SELECT = (
    "id, match_date, age_group_id, home_team_id, away_team_id, home_age_group_id, away_age_group_id,"
    " tournament_round, tournament_group"
)

# The match columns the conference standings are computed from (SB-1971):
# both sides, the result (with any shootout, SB-2122) and what competition
# the match belongs to.
_RESULT_SELECT = (
    "id, match_date, age_group_id, home_team_id, away_team_id, home_age_group_id, away_age_group_id,"
    " home_score, away_score, home_penalty_score, away_penalty_score, match_status, tournament_group"
)

# The match columns a league page is cut from: the page order and both sides.
_PAGE_ORDER_SELECT = (
    "id, match_date, scheduled_kickoff, age_group_id, home_team_id, away_team_id, home_age_group_id, away_age_group_id"
)

# The match columns the team search is built from: both sides' teams, with clubs.
_TEAM_SIDE_SELECT = (
    "id, age_group_id, home_age_group_id, away_age_group_id,"
    " home_team:teams!matches_home_team_id_fkey(id, name, club:clubs(id, name, logo_url)),"
    " away_team:teams!matches_away_team_id_fkey(id, name, club:clubs(id, name, logo_url))"
)


def tournament_visible(tournament: dict | None, include_test: bool, is_admin: bool = False) -> bool:
    """Whether a viewer may open one tournament (SB-1768).

    Mirrors the index (get_active_tournaments): an inactive or is_test
    tournament is not listed for a real user, so it must not be reachable by
    id either. include_test (admins and test users) waives only the is_test
    check; only an admin may open an inactive tournament, as the admin panel
    edits drafts by id.
    """
    if not tournament:
        return False
    if is_admin:
        return True
    if not tournament.get("is_active"):
        return False
    return include_test or not tournament.get("is_test")


# Fields an admin may empty on a tournament match (SB-2273): a score not
# known after all, a group or round set by mistake, a kick-off time removed.
CLEARABLE_MATCH_FIELDS = frozenset(
    {
        "home_score",
        "away_score",
        "home_penalty_score",
        "away_penalty_score",
        "tournament_group",
        "tournament_round",
        "tournament_round_order",
        "scheduled_kickoff",
    }
)


def fields_to_clear(sent: set[str], values: dict) -> frozenset[str]:
    """Which clearable fields the request sent as null, so are to be emptied.

    A field the request left out is not touched; one sent as null is. Clients
    that send only what they set (the mt CLI and API client) clear nothing.
    """
    return frozenset(f for f in sent & CLEARABLE_MATCH_FIELDS if values.get(f) is None)


class TournamentDAO(BaseDAO):
    """Data access object for tournament operations."""

    # =========================================================================
    # Public read
    # =========================================================================

    def _attach_age_groups(self, tournaments: list[dict]) -> list[dict]:
        """Fetch age groups from the junction table and attach to each tournament."""
        if not tournaments:
            return tournaments
        ids = [t["id"] for t in tournaments]
        try:
            rows = (
                self.client.table("tournament_age_groups")
                .select("tournament_id, age_group:age_groups(id, name)")
                .in_("tournament_id", ids)
                .execute()
            ).data or []
        except Exception:
            logger.exception("Error fetching tournament age groups")
            rows = []

        by_tid: dict[int, list] = {t["id"]: [] for t in tournaments}
        for row in rows:
            tid = row["tournament_id"]
            if tid in by_tid:
                by_tid[tid].append(row["age_group"])

        for t in tournaments:
            t["age_groups"] = by_tid[t["id"]]
        return tournaments

    def _attach_match_counts(self, tournaments: list[dict], include_test: bool = False) -> list[dict]:
        """Fetch match counts from the matches table and attach to each tournament.

        include_test gates the SB-591 test partition, so a test fixture entered
        into a real tournament does not inflate its published match count.
        """
        if not tournaments:
            return tournaments
        for t in tournaments:
            # An exact count per tournament, asked of the database. Counting the
            # rows of one .in_() select is capped at PostgREST's 1,000-row
            # response limit, so a big tournament under-reported (SB-1752).
            try:
                count_query = (
                    self.client.table(MATCHES_READ_RELATION)
                    .select("id", count="exact", head=True)
                    .eq("tournament_id", t["id"])
                )
                if not include_test:
                    count_query = count_query.eq("is_test", False)
                # No count in the response is unknown, not zero: None, so a
                # client renders no number (SB-1767). A real 0 stays 0.
                t["match_count"] = count_query.execute().count
            except Exception:
                logger.exception("Error fetching tournament match count", tournament_id=t["id"])
                t["match_count"] = None
        return tournaments

    def _sync_age_groups(self, tournament_id: int, age_group_ids: list[int]) -> None:
        """Replace all age group links for a tournament."""
        self.client.table("tournament_age_groups").delete().eq("tournament_id", tournament_id).execute()
        if age_group_ids:
            rows = [{"tournament_id": tournament_id, "age_group_id": ag_id} for ag_id in age_group_ids]
            self.client.table("tournament_age_groups").insert(rows).execute()

    @dao_cache("tournaments:active:{include_test}:{season_id}", ttl=TOURNAMENT_SCORE_CACHE_TTL)
    def get_active_tournaments(self, include_test: bool = False, season_id: int | None = None) -> list[dict]:
        """Return all active tournaments ordered by start date descending.

        include_test gates the SB-85 test partition: real/anonymous viewers pass
        False (test tournaments hidden); admins + test users pass True.
        season_id, when provided, restricts results to that season.
        """
        try:
            query = self.client.table("tournaments").select(TOURNAMENT_SELECT).eq("is_active", True)
            if not include_test:
                query = query.eq("is_test", False)
            if season_id is not None:
                query = query.eq("season_id", season_id)
            response = query.order("start_date", desc=True).execute()
            data = self._attach_age_groups(response.data or [])
            return self._attach_match_counts(data, include_test=include_test)
        except Exception:
            logger.exception("Error fetching active tournaments")
            return []

    @dao_cache("tournaments:all", ttl=TOURNAMENT_SCORE_CACHE_TTL)
    def get_all_tournaments(self) -> list[dict]:
        """Return all tournaments (admin use).

        Admin-only, so match counts deliberately include test fixtures — this is
        the view an admin uses to confirm the TSC test world exists (SB-591).
        """
        try:
            response = (
                self.client.table("tournaments").select(TOURNAMENT_SELECT).order("start_date", desc=True).execute()
            )
            data = self._attach_age_groups(response.data or [])
            return self._attach_match_counts(data, include_test=True)
        except Exception:
            logger.exception("Error fetching all tournaments")
            return []

    @dao_cache("tournaments:by_id:{tournament_id}:test{include_test}", ttl=TOURNAMENT_SCORE_CACHE_TTL)
    def get_tournament_by_id(self, tournament_id: int, include_test: bool = False) -> dict | None:
        """Return tournament with all matches for tracked teams.

        Matches are enriched with home/away team names so the frontend
        can display them without additional lookups.

        include_test gates the SB-591 test partition on the match list; it is
        part of the cache key so the two audiences never share a response.

        None means no such tournament. A database error is raised, not turned
        into None: "the lookup failed" must not read as "not found".
        """
        rows = (
            self.client.table("tournaments").select(TOURNAMENT_SELECT).eq("id", tournament_id).limit(1).execute().data
            or []
        )
        if not rows:
            return None

        tournament = self._attach_age_groups([rows[0]])[0]

        # Fetch matches linked to this tournament
        def m_query(select: str):
            query = self.client.table(MATCHES_READ_RELATION).select(select).eq("tournament_id", tournament_id)
            if not include_test:
                query = query.eq("is_test", False)
            return query.order("match_date", desc=False)

        m_response = self._execute_match_select(m_query)

        tournament["matches"] = self._flatten_clubs(m_response.data or [])
        return tournament

    @staticmethod
    def _execute_match_select(build):
        """Run a tournament match query, once more without `location` if the column is missing.

        ``build(select)`` returns the query for a select string. The match
        list selects matches.location (SB-1874); on a database the migration
        has not reached, the page still loads and every row's location is None.
        """
        try:
            return build(TOURNAMENT_MATCH_SELECT).execute()
        except APIError as exc:
            if not _location_not_migrated(exc):
                raise
            logger.warning("matches.location is not migrated here; reading tournament matches without it")
            response = build(TOURNAMENT_MATCH_SELECT_WITHOUT_LOCATION).execute()
            for row in response.data or []:
                row.setdefault("location", None)
            return response

    @staticmethod
    def _flatten_clubs(matches: list[dict]) -> list[dict]:
        """Lift each team's nested club to `home_team_club` / `away_team_club`,
        and add `stage_key` / `stage_label` (``match_stage``).

        Matches the shape used by `/api/matches` and consumed by
        MatchDetailView / MatchesView, so the frontend club-logo code paths
        stay consistent across endpoints.

        The joined tournament becomes `tournament_shootout_points`, its flag
        (SB-2122), so a card drawn from these rows alone knows a level match
        with a shootout is a PK win or loss, as get_match_by_id's row does.
        """
        for m in matches:
            tournament = m.pop("tournament", None) or {}
            m["tournament_shootout_points"] = tournament.get("shootout_points") is True
            home = m.get("home_team") or {}
            away = m.get("away_team") or {}
            m["home_team_club"] = home.pop("club", None)
            m["away_team_club"] = away.pop("club", None)
            # The stage the Stage chips call this match (SB-1873), so the page
            # heads its sections by the same key.
            m.update(match_stage(m))
        return matches

    # -------------------------------------------------------------------------
    # Paged matches and filter facets (SB-1749)
    # -------------------------------------------------------------------------

    # The index this mirrors (get_active_tournaments) is cached for the same
    # TTL, so a tournament is openable by id exactly when it is listed. is_test
    # is only ever set by SQL (scripts/mark_tsc_test_data.sql), which never
    # clears Redis, so the default day-long TTL would let the two disagree.
    @dao_cache("tournaments:visibility:{tournament_id}", ttl=TOURNAMENT_SCORE_CACHE_TTL)
    def get_tournament_visibility(self, tournament_id: int) -> dict | None:
        """`{id, is_active, is_test}` of one tournament, or None when there is no such tournament.

        A database error is raised, not turned into None: "the lookup failed"
        must not read as "not found".
        """
        rows = (
            self.client.table("tournaments")
            .select("id, is_active, is_test")
            .eq("id", tournament_id)
            .limit(1)
            .execute()
            .data
            or []
        )
        return rows[0] if rows else None

    @dao_cache("tournaments:shootout_points:{tournament_id}", ttl=TOURNAMENT_SCORE_CACHE_TTL)
    def tournament_shootout_points(self, tournament_id: int) -> bool:
        """Whether this tournament scores a level match's shootout, winner 2 / loser 1 (SB-2122).

        No such tournament is off.
        """
        rows = (
            self.client.table("tournaments").select("shootout_points").eq("id", tournament_id).limit(1).execute().data
            or []
        )
        return bool(rows) and rows[0].get("shootout_points") is True

    # Default TTL: a tournament's age groups do not depend on its matches.
    @dao_cache("tournaments:age_groups:{tournament_id}")
    def get_tournament_age_groups(self, tournament_id: int) -> list[dict] | None:
        """The tournament's own age groups, or None when there is no such tournament.

        A database error is raised, not turned into None: "the lookup failed"
        must not read as "not found".
        """
        rows = self.client.table("tournaments").select("id").eq("id", tournament_id).limit(1).execute().data or []
        if not rows:
            return None
        return self._attach_age_groups(rows)[0]["age_groups"]

    def get_tournament_matches(
        self,
        tournament_id: int,
        *,
        age_group_id: int | None = None,
        group: str | None = None,
        round: str | None = None,
        limit: int = DEFAULT_LIMIT,
        offset: int = 0,
        include_test: bool = False,
        on_date: str | None = None,
        conference_id: int | None = None,
        league: str | None = None,
        team_id: int | None = None,
        stage: str | None = None,
        club_id: int | None = None,
    ) -> dict:
        """One page of a tournament's matches: ``{matches, total, limit, offset}``.

        Rows have the same shape as ``get_tournament_by_id``'s ``matches``.
        ``total`` is the exact number of matches the filters select, however
        many that is — it comes from the database's count, not from the page.
        Ordered by day, then kickoff, then id, so pages neither overlap nor
        skip. ``on_date`` keeps one ``match_date``; ``conference_id`` keeps
        the matches where either team is placed in that conference at its age
        group (SB-1753) — a division that is not a conference, or one with no
        teams, is an empty page.

        SB-1870: ``league`` keeps the matches where either team is placed in
        any of that league's conferences; with a ``conference_id`` of the other
        league it is an empty page. ``team_id`` keeps that team's matches, home
        or away. ``stage`` keeps one stage (``match_stage_of``: the competition
        a match's group names — on the group stage a namespace, on any other
        round the stored competition — else its round, SB-1873, SB-1875),
        ``STAGE_NONE`` the matches with no round. Raises on a database error.
        """
        if conference_id is not None:
            if not self._conference_team_ages_or_none(conference_id):
                return empty_page(limit, offset)
            if league is not None:
                if conference_id not in league_conference_ids(self._conferences(), league):
                    return empty_page(limit, offset)
                # The conference is one of the league's: its filter is the narrower.
                league = None
        # Worked out once per request, and cached per scope so a cached page
        # does not cost a read of the scope's groups (SB-1873, SB-1875).
        stage_filter = None
        if stage is not None:
            stage_filter = self._stage_filter(tournament_id, age_group_id, include_test, stage)
        filters = {
            "tournament_id": tournament_id,
            "age_group_id": age_group_id,
            "group": group,
            "round": round,
            "include_test": include_test,
            "on_date": on_date,
            "conference_id": conference_id,
            "team_id": team_id,
            "stage_filter": stage_filter,
        }
        if club_id is not None:
            ids = self._club_match_ids(club_id, league=league, **filters)
            return self._with_side_leagues(self._league_page(ids, limit, offset, tournament_id))
        # A team's schedule says which side it plays for (SB-2054): a club
        # can bring a Homegrown and two Academy teams of one name to Fest.
        # A conference's matches say which sides play in it (SB-2102).
        sided = self._with_side_leagues if team_id is not None or conference_id is not None else (lambda page: page)
        if league is not None:
            ids = self._league_match_ids(league=league, stage=stage, **filters)
            return sided(self._league_page(ids, limit, offset, tournament_id))
        # Only the pages the site itself asks for are cached: the default page
        # size at a multiple of it. Any other limit or offset is served
        # uncached, so sweeping them cannot fill the cache with keys.
        if limit == DEFAULT_LIMIT and offset % DEFAULT_LIMIT == 0:
            page = self._tournament_matches_page(limit=limit, offset=offset, stage=stage, **filters)
        else:
            page = self._fetch_tournament_matches_page(limit=limit, offset=offset, **filters)
        if page is not None:
            return sided(page)
        if offset == 0:
            return empty_page(limit, offset)
        # Past the last row: nothing to show, but the total is still true.
        head = self._filter_tournament_matches(
            self.client.table(MATCHES_READ_RELATION).select("id", count="exact", head=True), **filters
        )
        return {**empty_page(limit, offset), "total": head.execute().count or 0}

    # The filter's or= string per scope and stage, so every page of it, cached
    # or not, reuses it. Short like the pages it filters.
    @dao_cache(
        "tournaments:stage_filter:{tournament_id}:age{age_group_id}:test{include_test}:stage{stage}",
        ttl=TOURNAMENT_PAGE_CACHE_TTL,
    )
    def _stage_filter(self, tournament_id: int, age_group_id: int | None, include_test: bool, stage: str) -> str:
        """The ``stage=`` filter (``stage_query_filter``) over the scope's stored groups."""
        rows = (
            self._tournament_side_rows(tournament_id, age_group_id, include_test) if stage_needs_groups(stage) else []
        )
        return stage_query_filter(stage, rows).either

    def _filter_tournament_matches(
        self,
        query,
        *,
        tournament_id: int,
        age_group_id: int | None,
        group: str | None,
        round: str | None,
        include_test: bool,
        on_date: str | None = None,
        conference_id: int | None = None,
        team_id: int | None = None,
        stage_filter: str | None = None,
    ):
        """Apply the paged endpoint's filters, all but ``league``, to a matches query.

        ``league`` is applied by ``_league_match_ids``: as an ``or`` filter it
        would name every team of the league that plays, which for a whole
        event is past the URL length PostgREST accepts.
        """
        query = query.eq("tournament_id", tournament_id)
        if not include_test:
            query = query.eq("is_test", False)
        if age_group_id is not None:
            query = query.eq("age_group_id", age_group_id)
        if group is not None:
            query = query.eq("tournament_group", group)
        if round is not None:
            query = query.eq("tournament_round", round)
        if on_date is not None:
            query = query.eq("match_date", on_date)
        if conference_id is not None:
            # get_tournament_matches has already answered an empty conference
            # with an empty page; an empty filter here would select everything.
            either_team = conference_match_filter(self._conference_team_ages_or_none(conference_id) or [])
            if either_team is None:
                raise ValueError("conference filter has no teams")
            query = query.or_(either_team)
        if team_id is not None:
            # A second or= is ANDed with the first by PostgREST.
            query = query.or_(f"home_team_id.eq.{team_id},away_team_id.eq.{team_id}")
        if stage_filter is not None:
            # Built by get_tournament_matches from the same rows and rule the
            # Stage facet counts with (SB-1873, SB-1875); ANDed with any
            # conference or team or= above, as those are with each other.
            query = query.or_(stage_filter)
        return query

    def _league_team_ages(
        self,
        tournament_id: int,
        age_group_id: int | None,
        include_test: bool,
        on_date: str | None,
        league: str,
    ) -> list[dict]:
        """The sides of this scope's matches placed in ``league``: ``[{team_id, age_group_id}]``.

        Built from the cached side rows, conferences and placements, so it is
        bounded by the teams that play rather than by the whole league.
        """
        sides = match_sides(self._tournament_side_rows(tournament_id, age_group_id, include_test), on_date=on_date)
        placements = [p for age in sorted({a for _, a in sides}) for p in self._conference_placements(age)]
        return league_team_ages(self._conferences(), sides, placements, league)

    # One ordered id list per filter set, so "load more" slices it instead of
    # re-reading the event. Short like the pages it is cut into.
    @dao_cache(
        "tournaments:league_ids:{tournament_id}:{league}:age{age_group_id}:round{round}"
        ":test{include_test}:group{group}:on{on_date}:conf{conference_id}:team{team_id}:stage{stage}",
        ttl=TOURNAMENT_PAGE_CACHE_TTL,
    )
    def _league_match_ids(
        self,
        league: str,
        tournament_id: int,
        age_group_id: int | None,
        group: str | None,
        round: str | None,
        include_test: bool,
        on_date: str | None,
        conference_id: int | None,
        team_id: int | None,
        stage: str | None,
        stage_filter: str | None = None,
    ) -> list[int]:
        """Ids of the matches the filters select with either side in ``league``, in page order.

        ``stage`` is the cache key's; ``stage_filter`` is what the query uses.
        The league's placed sides are worked out once here. When none play in
        this scope the answer is ``[]`` without reading the matches.
        """
        placed = {
            (r["team_id"], r["age_group_id"])
            for r in self._league_team_ages(tournament_id, age_group_id, include_test, on_date, league)
        }
        if not placed:
            return []
        filters = {
            "tournament_id": tournament_id,
            "age_group_id": age_group_id,
            "group": group,
            "round": round,
            "include_test": include_test,
            "on_date": on_date,
            "conference_id": conference_id,
            "team_id": team_id,
            "stage_filter": stage_filter,
        }
        rows = self._read_all(
            lambda: self._filter_tournament_matches(
                self.client.table(MATCHES_READ_RELATION).select(_PAGE_ORDER_SELECT), **filters
            )
        )
        return league_match_ids(rows, placed)

    def _club_team_ids(self, club_id: int) -> list[int]:
        """Ids of the club's teams; [] for a club with none (or no such club)."""
        rows = self.client.table("teams").select("id").eq("club_id", club_id).execute().data or []
        return [r["id"] for r in rows]

    def _club_match_ids(self, club_id: int, *, league: str | None, **filters) -> list[int]:
        """Ids of the matches the filters select with either side one of the club's teams (SB-1953).

        Uncached: a club's matches are a few dozen across a whole event, and
        the Club Day view asks for one day of them. With ``league`` too, only
        the sides placed in that league count, as on the league path.
        """
        either = club_match_filter(self._club_team_ids(club_id))
        if either is None:
            return []
        rows = self._read_all(
            lambda: self._filter_tournament_matches(
                self.client.table(MATCHES_READ_RELATION).select(_PAGE_ORDER_SELECT), **filters
            ).or_(either)
        )
        if league is None:
            return page_order_ids(rows)
        placed = {
            (r["team_id"], r["age_group_id"])
            for r in self._league_team_ages(
                filters["tournament_id"], filters["age_group_id"], filters["include_test"], filters["on_date"], league
            )
        }
        return league_match_ids(rows, placed) if placed else []

    def _with_side_leagues(self, page: dict) -> dict:
        """Add each side's league to a club day's or a team's matches (SB-1968, SB-2054).

        A lookup failure leaves both None and is logged: the day still
        shows, its rows just cannot say which showcase.
        """
        matches = page.get("matches") or []
        try:
            conferences = self._conferences()
            ages = sorted({(m.get("age_group") or {}).get("id") for m in matches} - {None})
            placements = [p for age in ages for p in self._conference_placements(age)]
        except Exception:
            logger.exception("Error fetching team placements for a club day")
            conferences, placements = [], []
        for m in matches:
            m.update(side_leagues(m, conferences, placements))
        return page

    def _league_page(self, ids: list[int], limit: int, offset: int, tournament_id: int) -> dict:
        """One page cut from a league's ordered ids; only that page's rows are fetched.

        ``total`` is every id, so a page past the end still reports it.
        """
        page_ids = ids[offset : offset + limit]
        if not page_ids:
            return {**empty_page(limit, offset), "total": len(ids)}
        try:
            rows = (
                self._execute_match_select(
                    lambda select: (
                        self.client.table(MATCHES_READ_RELATION)
                        .select(select)
                        .in_("id", page_ids)
                        .order("match_date", desc=False)
                        .order("scheduled_kickoff", desc=False)
                        .order("id", desc=False)
                    )
                ).data
                or []
            )
        except APIError:
            logger.exception("Error fetching tournament matches page", tournament_id=tournament_id)
            raise
        return {"matches": self._flatten_clubs(rows), "total": len(ids), "limit": limit, "offset": offset}

    @dao_cache(
        "tournaments:matches:{tournament_id}:age{age_group_id}:round{round}"
        ":l{limit}:o{offset}:test{include_test}:group{group}:on{on_date}:conf{conference_id}"
        ":team{team_id}:stage{stage}",
        ttl=TOURNAMENT_PAGE_CACHE_TTL,
    )
    def _tournament_matches_page(
        self,
        tournament_id: int,
        age_group_id: int | None,
        group: str | None,
        round: str | None,
        limit: int,
        offset: int,
        include_test: bool,
        on_date: str | None,
        conference_id: int | None,
        team_id: int | None = None,
        stage: str | None = None,
        stage_filter: str | None = None,
    ) -> dict | None:
        """The cached page, for canonical requests only. None when it has no rows.

        ``stage`` is the cache key's; ``stage_filter`` is what the query uses.
        """
        return self._fetch_tournament_matches_page(
            tournament_id=tournament_id,
            age_group_id=age_group_id,
            group=group,
            round=round,
            limit=limit,
            offset=offset,
            include_test=include_test,
            on_date=on_date,
            conference_id=conference_id,
            team_id=team_id,
            stage_filter=stage_filter,
        )

    def _fetch_tournament_matches_page(
        self,
        tournament_id: int,
        age_group_id: int | None,
        group: str | None,
        round: str | None,
        limit: int,
        offset: int,
        include_test: bool,
        on_date: str | None = None,
        conference_id: int | None = None,
        team_id: int | None = None,
        stage_filter: str | None = None,
    ) -> dict | None:
        """One page from the database. None when there are no rows on it.

        None is deliberate: ``dao_cache`` does not store it, so a caller
        guessing at group names or offsets cannot fill the cache with empty
        answers. Any other database error is raised.
        """
        try:
            response = self._execute_match_select(
                lambda select: (
                    self._filter_tournament_matches(
                        self.client.table(MATCHES_READ_RELATION).select(select, count="exact"),
                        tournament_id=tournament_id,
                        age_group_id=age_group_id,
                        group=group,
                        round=round,
                        include_test=include_test,
                        on_date=on_date,
                        conference_id=conference_id,
                        team_id=team_id,
                        stage_filter=stage_filter,
                    )
                    .order("match_date", desc=False)
                    .order("scheduled_kickoff", desc=False)
                    .order("id", desc=False)
                    .range(offset, offset + limit - 1)
                )
            )
        except APIError as exc:
            if exc.code == _RANGE_NOT_SATISFIABLE:
                return None
            logger.exception("Error fetching tournament matches page", tournament_id=tournament_id)
            raise

        rows = response.data or []
        if not rows:
            return None
        return {
            "matches": self._flatten_clubs(rows),
            "total": response.count or 0,
            "limit": limit,
            "offset": offset,
        }

    def get_tournament_filters(
        self,
        tournament_id: int,
        *,
        age_group_id: int | None = None,
        include_test: bool = False,
        on_date: str | None = None,
    ) -> dict:
        """Age groups and groups a tournament can be filtered by, with match counts.

        ``groups`` are the groups, pools and brackets inside each stage of
        ``age_group_id`` (of every age group when it is None), on every round
        (SB-1875, ``build_stage_group_options``, from the same match rows as
        ``stages``); when those rows could not be read, the SQL function's
        group-stage groups stand. ``[]`` means there are none. ``on_date``
        adds each age group's count for that day.

        ``days``, ``conferences``, ``unplaced``, ``leagues``, ``stages``,
        ``unstaged_count`` and ``today`` (SB-1753, SB-1865, SB-1870) are added
        in every case; see ``_schedule_facets``.

        The counts come from the ``tournament_filter_facets`` SQL function,
        which reaches production separately from this code. Until it exists
        the facets are reported unavailable — ``groups`` None and every
        ``matches`` None — rather than as empty lists and zeros, and the age
        groups fall back to the tournament's own. Any other database error is
        raised.
        """
        rows = self._tournament_facet_rows(
            tournament_id=tournament_id,
            age_group_id=age_group_id,
            include_test=include_test,
            on_date=on_date,
        )
        if rows is None:
            payload = unavailable_filters_payload(self.get_tournament_age_groups(tournament_id))
        else:
            payload = build_filters_payload(rows, on_date=on_date)
        out = {
            **payload,
            **self._schedule_facets(
                tournament_id, age_group_id=age_group_id, include_test=include_test, on_date=on_date
            ),
        }
        if not payload["facets_available"]:
            # Unavailable means no counts: the groups stay unknown with them.
            out["groups"] = None
        return out

    def _schedule_facets(
        self,
        tournament_id: int,
        *,
        age_group_id: int | None,
        include_test: bool,
        on_date: str | None,
    ) -> dict:
        """Days, conferences, unplaced teams, leagues and stages of ``age_group_id``'s matches.

        Each lookup degrades on its own: one that fails is logged and its
        fields are None — unknown, never zero — while the others still answer.
        """
        rows = conferences = placements = None
        try:
            rows = self._tournament_side_rows(tournament_id, age_group_id, include_test)
        except Exception:
            logger.exception("Error fetching tournament days", tournament_id=tournament_id)
        try:
            conferences = self._conferences()
        except Exception:
            logger.exception("Error fetching conferences", tournament_id=tournament_id)
        if rows is not None and conferences is not None:
            try:
                ages = sorted({age for _, age in match_sides(rows, on_date=on_date)})
                placements = [p for age in ages for p in self._conference_placements(age)]
            except Exception:
                logger.exception("Error fetching conference placements", tournament_id=tournament_id)
        return build_schedule_facets(rows, conferences, placements, on_date=on_date)

    def _read_all(self, make_query) -> list[dict]:
        """Every row of ``make_query()``, read past the row cap in id order."""
        rows: list[dict] = []
        while True:
            page = make_query().order("id", desc=False).range(len(rows), len(rows) + _READ_PAGE - 1).execute()
            batch = page.data or []
            rows.extend(batch)
            if len(batch) < _READ_PAGE:
                return rows

    @dao_cache(
        "tournaments:facets:sides:{tournament_id}:age{age_group_id}:test{include_test}",
        ttl=TOURNAMENT_PAGE_CACHE_TTL,
    )
    def _tournament_side_rows(self, tournament_id: int, age_group_id: int | None, include_test: bool) -> list[dict]:
        """Date, age group and both teams of each match, with the endpoint's filters."""

        def query():
            q = self.client.table(MATCHES_READ_RELATION).select(_SIDE_SELECT).eq("tournament_id", tournament_id)
            if not include_test:
                q = q.eq("is_test", False)
            if age_group_id is not None:
                q = q.eq("age_group_id", age_group_id)
            return q

        return self._read_all(query)

    def get_tournament_match_rows(
        self, tournament_id: int, *, age_group_id: int | None = None, include_test: bool = False
    ) -> list[dict]:
        """Every match of a tournament (or of one age group in it), past the row cap (SB-2182).

        The paged list's row shape (``TOURNAMENT_MATCH_SELECT`` with
        ``_flatten_clubs``: stage fields, clubs, the shootout flag), plus each
        side's league (``side_leagues``): at MLS NEXT Fest a club's Homegrown
        and Academy teams play in different showcase groups, and the league is
        how a group says which. A failed placement read leaves the leagues
        None, never a guess. For mt-mcp's tournament tools, which work on a
        whole age group at once; a database error is raised.
        """
        rows = self._tournament_all_rows(tournament_id, age_group_id, include_test)
        rows = [dict(r) for r in rows]  # the cached rows are shared
        return self._with_side_leagues({"matches": rows})["matches"]

    @dao_cache(
        "tournaments:all_rows:{tournament_id}:age{age_group_id}:test{include_test}",
        ttl=TOURNAMENT_PAGE_CACHE_TTL,
    )
    def _tournament_all_rows(self, tournament_id: int, age_group_id: int | None, include_test: bool) -> list[dict]:
        def build(select: str):
            def query():
                q = self.client.table(MATCHES_READ_RELATION).select(select).eq("tournament_id", tournament_id)
                if not include_test:
                    q = q.eq("is_test", False)
                if age_group_id is not None:
                    q = q.eq("age_group_id", age_group_id)
                return q

            return query

        try:
            rows = self._read_all(build(TOURNAMENT_MATCH_SELECT))
        except APIError as exc:
            if not _location_not_migrated(exc):
                raise
            rows = self._read_all(build(TOURNAMENT_MATCH_SELECT_WITHOUT_LOCATION))
            for row in rows:
                row.setdefault("location", None)
        return self._flatten_clubs(rows)

    def get_tournament_brackets(
        self, tournament_id: int, *, age_group_id: int | None = None, include_test: bool = False
    ) -> list[dict]:
        """The tournament's knockout brackets, one per age group and group (SB-1986).

        See ``build_bracket_options``. Read from the cached side rows the
        filters use, so listing them costs no extra query.
        """
        return build_bracket_options(self._tournament_side_rows(tournament_id, age_group_id, include_test))

    def get_conference_standings(
        self,
        tournament_id: int,
        *,
        league: str,
        age_group_id: int | None = None,
        include_test: bool = False,
        team_id: int | None = None,
        through: str | None = None,
    ) -> dict:
        """Conference-vs-conference standings of one league (SB-1971).

        See ``build_conference_standings``. ``age_group_id`` None takes every
        age group, each side at its own. With ``team_id`` the payload names
        the conference that team plays for at ``age_group_id``
        (``team_conference_id``), so the page can highlight it; None when it
        plays for none or no age group was given.

        ``through`` (``YYYY-MM-DD``, SB-2112) counts only matches on or
        before that day: the table as it stood after it, and ``through_day``
        is its number for the age group (Day 1 = its first main-event day,
        SB-2115; None for every age group at once, whose days differ). The payload lists
        ``result_days``, every day with a result as ``{date, day}``, whatever
        ``through`` is.
        """
        all_rows = self._tournament_result_rows(tournament_id, age_group_id, include_test)
        rows = rows_through(all_rows, through)
        conferences = self._conferences()
        ages = sorted({age for _, age in match_sides(rows)} | ({age_group_id} if age_group_id is not None else set()))
        placements = [p for age in ages for p in self._conference_placements(age)]
        payload = build_conference_standings(
            rows,
            conferences,
            placements,
            league,
            ppp_placements=self._ppp_placements(),
            shootout_points=self.tournament_shootout_points(tournament_id),
        )
        start = main_event_start(all_rows) if age_group_id is not None else None
        payload["through"] = through
        payload["through_day"] = tournament_day(start, through) if through else None
        payload["result_days"] = result_days(all_rows, start)
        payload["team_conference_id"] = (
            team_conference_id(conferences, placements, team_id, age_group_id) if team_id is not None else None
        )
        return payload

    @dao_cache(
        "tournaments:results:v3:{tournament_id}:age{age_group_id}:test{include_test}",
        ttl=TOURNAMENT_SCORE_CACHE_TTL,
    )
    def _tournament_result_rows(self, tournament_id: int, age_group_id: int | None, include_test: bool) -> list[dict]:
        """Both sides, the score and shootout, status and group of each match (SB-1971, SB-2122)."""

        def query():
            q = self.client.table(MATCHES_READ_RELATION).select(_RESULT_SELECT).eq("tournament_id", tournament_id)
            if not include_test:
                q = q.eq("is_test", False)
            if age_group_id is not None:
                q = q.eq("age_group_id", age_group_id)
            return q

        return self._read_all(query)

    def search_tournament_teams(
        self,
        tournament_id: int,
        q: str | None,
        *,
        limit: int = TEAM_SEARCH_DEFAULT_LIMIT,
        include_test: bool = False,
    ) -> list[dict]:
        """Teams playing in this tournament whose team or club name contains ``q`` (SB-1870).

        ``[]`` for a query shorter than two characters. Each entry is
        ``{team_id, name, club_id, club_name, logo_url, age_groups, league,
        league_known}``; ``league`` is the one league the team is placed in at
        the ages it plays here, None when it is in none or in both.
        ``league_known`` is False when the placements could not be looked up
        (logged): ``league`` None then means unknown, not "no conference".
        Raises when the teams themselves cannot be read.
        """
        query = normalize_team_query(q)
        if query is None:
            return []
        hits = search_team_index(self._tournament_teams(tournament_id, include_test), query, limit)
        try:
            conferences = self._conferences()
            ages = sorted({a["id"] for t in hits for a in t["age_groups"]})
            placements = [p for age in ages for p in self._conference_placements(age)]
        except Exception:
            logger.exception("Error fetching team placements", tournament_id=tournament_id)
            return [{**t, "league": None, "league_known": False} for t in hits]
        return [
            {
                **t,
                "league": team_league(conferences, placements, t["team_id"], {a["id"] for a in t["age_groups"]}),
                "league_known": True,
            }
            for t in hits
        ]

    @dao_cache("tournaments:teams:{tournament_id}:test{include_test}", ttl=TOURNAMENT_PAGE_CACHE_TTL)
    def _tournament_teams(self, tournament_id: int, include_test: bool) -> list[dict]:
        """Every team in the tournament's matches, with its club and ages, by name.

        One entry per tournament rather than per query, so typing cannot fill
        the cache with keys.
        """

        def query():
            q = self.client.table(MATCHES_READ_RELATION).select(_TEAM_SIDE_SELECT).eq("tournament_id", tournament_id)
            if not include_test:
                q = q.eq("is_test", False)
            return q

        rows = self._read_all(query)
        age_names = {
            r["id"]: r.get("name") for r in self.client.table("age_groups").select("id, name").execute().data or []
        }
        return build_team_index(rows, age_names)

    # Short like the pages: a division moved between leagues, or a team
    # placed by the conference backfill (SB-1748), shows within a minute.
    @dao_cache("tournaments:conferences", ttl=TOURNAMENT_PAGE_CACHE_TTL)
    def _conferences(self) -> list[dict]:
        """Every Homegrown and Academy conference, league then name."""
        rows = self.client.table("divisions").select("id, name, league:leagues(name, is_test)").execute().data or []
        return conference_divisions(rows)

    @dao_cache("tournaments:conference_placements:age{age_group_id}", ttl=TOURNAMENT_PAGE_CACHE_TTL)
    def _conference_placements(self, age_group_id: int) -> list[dict]:
        """``team_mappings`` rows placing a team in a conference at this age group."""
        conference_ids = [c["id"] for c in self._conferences()]
        if not conference_ids:
            return []
        return self._read_all(
            lambda: self.client.table("team_mappings")
            .select("id, team_id, age_group_id, division_id")
            .eq("age_group_id", age_group_id)
            .in_("division_id", conference_ids)
        )

    @dao_cache("tournaments:ppp_placements", ttl=TOURNAMENT_PAGE_CACHE_TTL)
    def _ppp_placements(self) -> list[dict]:
        """``team_mappings`` rows placing a team in a Pro Player Pathway conference, at any age (SB-1988)."""
        ppp_ids = [c["id"] for c in self._conferences() if is_ppp_conference(c)]
        if not ppp_ids:
            return []
        return self._read_all(
            lambda: self.client.table("team_mappings")
            .select("id, team_id, age_group_id, division_id")
            .in_("division_id", ppp_ids)
        )

    def conference(self, division_id: int) -> dict | None:
        """One Homegrown or Academy conference, ``{id, name, league}``, or None."""
        return next((c for c in self._conferences() if c["id"] == division_id), None)

    def conference_team_ages(self, division_id: int) -> list[dict]:
        """Every ``{team_id, age_group_id}`` placed in this conference; [] when it is not one."""
        return self._conference_team_ages_or_none(division_id) or []

    def _conference_team_ages_or_none(self, division_id: int) -> list[dict] | None:
        """The conference's ``[{team_id, age_group_id}]``; None when it is not a conference.

        Checked against the conference list first, so a caller sweeping
        division ids creates no cache keys.
        """
        if division_id not in {c["id"] for c in self._conferences()}:
            return None
        return self._conference_team_ages(division_id)

    @dao_cache("tournaments:conference_teams:{division_id}", ttl=TOURNAMENT_PAGE_CACHE_TTL)
    def _conference_team_ages(self, division_id: int) -> list[dict]:
        """Every team placed in this conference, with the age group it is placed at."""
        rows = self._read_all(
            lambda: self.client.table("team_mappings")
            .select("id, team_id, age_group_id")
            .eq("division_id", division_id)
        )
        return [{"team_id": r["team_id"], "age_group_id": r["age_group_id"]} for r in rows]

    # Short-lived for the same reason as the match pages: on_date and
    # age_group_id are caller-supplied, so a day-long TTL would let a visitor
    # pile up keys that every score write then has to scan.
    @dao_cache(
        "tournaments:facets:{tournament_id}:age{age_group_id}:test{include_test}:on{on_date}",
        ttl=TOURNAMENT_PAGE_CACHE_TTL,
    )
    def _tournament_facet_rows(
        self,
        tournament_id: int,
        age_group_id: int | None,
        include_test: bool,
        on_date: str | None,
    ) -> list[dict] | None:
        """Raw facet rows, or None when the SQL function does not exist yet.

        None is not cached, so the first request after the migration is applied
        gets real counts instead of a day-old "unavailable". Only the missing
        function degrades: a timeout, a revoked grant or a changed signature is
        raised, so it is seen instead of passing for "not migrated".
        """
        try:
            response = self.client.rpc(
                "tournament_filter_facets",
                {
                    "p_tournament_id": tournament_id,
                    "p_age_group_id": age_group_id,
                    "p_include_test": include_test,
                    "p_on_date": on_date,
                },
            ).execute()
            return response.data or []
        except APIError as exc:
            if exc.code == _FUNCTION_NOT_FOUND:
                logger.warning(
                    "tournament_filter_facets not found; serving filters without counts",
                    tournament_id=tournament_id,
                )
                return None
            logger.exception("Error fetching tournament filter facets", tournament_id=tournament_id)
            raise

    # =========================================================================
    # Admin write
    # =========================================================================

    @invalidates_cache(TOURNAMENTS_CACHE_PATTERN)
    def create_tournament(
        self,
        name: str,
        season_id: int,
        start_date: str,
        end_date: str | None = None,
        location: str | None = None,
        description: str | None = None,
        age_group_ids: list[int] | None = None,
        is_active: bool = True,
        announcement: str | None = None,
    ) -> dict:
        """Create a new tournament.

        Args:
            name: Tournament name (e.g. '2026 Generation adidas Cup')
            season_id: Season the tournament belongs to
            start_date: ISO date string
            end_date: ISO date string (optional)
            location: Venue/city (optional)
            description: Free text notes (optional)
            age_group_ids: Age groups for the tournament (optional)
            is_active: Controls public visibility (default True)
            announcement: Announcement lines, one message each (optional; blank = none)

        Returns:
            Created tournament record with age_groups list
        """
        data = {
            "name": name,
            "season_id": season_id,
            "start_date": start_date,
            "is_active": is_active,
        }
        if end_date:
            data["end_date"] = end_date
        if location:
            data["location"] = location
        if description:
            data["description"] = description
        if normalize_announcement(announcement):
            data["announcement"] = normalize_announcement(announcement)

        try:
            response = self.client.table("tournaments").insert(data).execute()
            tournament = response.data[0]
            if age_group_ids:
                self._sync_age_groups(tournament["id"], age_group_ids)
            return self._attach_age_groups([tournament])[0]
        except Exception:
            logger.exception("Error creating tournament", name=name)
            raise

    @invalidates_cache(TOURNAMENTS_CACHE_PATTERN)
    def update_tournament(
        self,
        tournament_id: int,
        name: str | None = None,
        season_id: int | None = None,
        start_date: str | None = None,
        end_date: str | None = None,
        location: str | None = None,
        description: str | None = None,
        age_group_ids: list[int] | None = None,
        is_active: bool | None = None,
        logo_url: str | None = None,
        announcement: str | None = None,
    ) -> dict | None:
        """Update tournament fields. Only provided (non-None) fields are changed.

        age_group_ids replaces all existing age group links when provided.
        announcement is normalized (stripped lines, blanks dropped, SB-1973); a
        blank string clears it to NULL (SB-1797),
        since None already means "leave unchanged".
        """
        updates: dict = {}
        if name is not None:
            updates["name"] = name
        if season_id is not None:
            updates["season_id"] = season_id
        if start_date is not None:
            updates["start_date"] = start_date
        if end_date is not None:
            updates["end_date"] = end_date
        if location is not None:
            updates["location"] = location
        if description is not None:
            updates["description"] = description
        if is_active is not None:
            updates["is_active"] = is_active
        if logo_url is not None:
            updates["logo_url"] = logo_url
        if announcement is not None:
            updates["announcement"] = normalize_announcement(announcement)

        try:
            if updates:
                self.client.table("tournaments").update(updates).eq("id", tournament_id).execute()
            if age_group_ids is not None:
                self._sync_age_groups(tournament_id, age_group_ids)
            return self.get_tournament_by_id(tournament_id)
        except Exception:
            logger.exception("Error updating tournament", tournament_id=tournament_id)
            raise

    @invalidates_cache(TOURNAMENTS_CACHE_PATTERN)
    def delete_tournament(self, tournament_id: int) -> bool:
        """Delete a tournament and cascade-nullify match links (via FK ON DELETE SET NULL)."""
        try:
            self.client.table("tournaments").delete().eq("id", tournament_id).execute()
            return True
        except Exception:
            logger.exception("Error deleting tournament", tournament_id=tournament_id)
            return False

    # =========================================================================
    # Tournament match management
    # =========================================================================

    @staticmethod
    def _normalize_team_name(name: str) -> str:
        """Normalize a team name for comparison (trim, collapse whitespace)."""
        return " ".join(name.strip().split())

    def lookup_teams_by_name(self, name: str) -> dict:
        """Look up teams by name without creating anything.

        Returns a dict with:
          - exact: team dict if an exact (case-insensitive) match exists, else None
          - similar: list of team dicts whose names contain any word from the query
        """
        normalized = self._normalize_team_name(name)

        # Exact case-insensitive match
        exact_response = (
            self.client.table("teams")
            .select("id, name, league_id, division_id, club_id")
            .ilike("name", normalized)
            .limit(1)
            .execute()
        )
        exact = exact_response.data[0] if exact_response.data else None

        # Fall back to aliases so the combobox finds a team by any string a
        # feed uses for it — typing the long official name should surface the
        # team, not report it as new (SB-822).
        if not exact:
            alias_response = (
                self.client.table("team_aliases")
                .select("team_id")
                .ilike("external_name", normalized)
                .limit(1)
                .execute()
            )
            if alias_response.data:
                aliased = (
                    self.client.table("teams")
                    .select("id, name, league_id, division_id, club_id")
                    .eq("id", alias_response.data[0]["team_id"])
                    .limit(1)
                    .execute()
                )
                exact = aliased.data[0] if aliased.data else None

        # Similar: name contains any significant word (>= 4 chars) from query
        similar: list[dict] = []
        if not exact:
            _skip = {"city", "club", "team", "boys", "girls", "academy", "united", "soccer", "football"}
            words = [w for w in normalized.split() if len(w) >= 4 and w.lower() not in _skip]
            seen_ids: set[int] = set()
            for word in words:
                rows = (
                    self.client.table("teams")
                    .select("id, name, league_id, division_id, club_id")
                    .ilike("name", f"%{word}%")
                    .limit(5)
                    .execute()
                ).data or []
                for row in rows:
                    if row["id"] not in seen_ids:
                        seen_ids.add(row["id"])
                        similar.append(row)

        return {"exact": exact, "similar": similar}

    @invalidates_cache(TEAMS_CACHE_PATTERN)
    def get_or_create_opponent_team(self, name: str, age_group_id: int) -> int:
        """Find an existing team by name or create a lightweight tournament-only team.

        Tournament opponents are created with no league, division, or club so
        they don't pollute league standings or admin team lists.

        Args:
            name: Opponent team name (e.g. 'Cedar Stars Academy')
            age_group_id: Age group for the team

        Returns:
            Team ID (existing or newly created)
        """
        normalized = self._normalize_team_name(name)

        # Exact case-insensitive match
        response = self.client.table("teams").select("id, name").ilike("name", normalized).limit(1).execute()
        if response.data:
            team_id = response.data[0]["id"]
            logger.info("Found existing team for tournament opponent", name=normalized, team_id=team_id)
            return team_id

        # Then aliases (SB-822). This check is the reason the table exists: a
        # miss here does not fail, it CREATES a team. That is how
        # 'Intercontinental Football Academy of New England' became a duplicate
        # IFA, and how a post-rename feed carrying 'Long Island Soccer Club'
        # would split that club's history.
        alias_response = (
            self.client.table("team_aliases").select("team_id").ilike("external_name", normalized).limit(1).execute()
        )
        if alias_response.data:
            team_id = alias_response.data[0]["team_id"]
            logger.info(
                "Resolved tournament opponent via alias — no team created",
                alias=normalized,
                team_id=team_id,
            )
            return team_id

        # Create lightweight team: no league, division, or club
        team_response = (
            self.client.table("teams")
            .insert(
                {
                    "name": name,
                    "city": "",
                    "academy_team": False,
                    "club_id": None,
                    "league_id": None,
                    "division_id": None,
                }
            )
            .execute()
        )
        if not team_response.data:
            raise RuntimeError(f"Failed to create opponent team: {name}")

        team_id = team_response.data[0]["id"]

        # Add age group mapping so the team can appear in age-group-filtered queries
        self.client.table("team_mappings").insert(
            {
                "team_id": team_id,
                "age_group_id": age_group_id,
                "division_id": None,
            }
        ).execute()

        logger.info("Created tournament opponent team", name=name, team_id=team_id, age_group_id=age_group_id)
        return team_id

    def _resolve_side(
        self,
        side: str,
        team_id: int | None,
        team_name: str | None,
        age_group_id: int,
    ) -> int:
        """Resolve one side of a fixture to a team id.

        A picked id wins over a name: the name may be stale text left in the
        form after the pick (SB-817).
        """
        if team_id is not None:
            return team_id
        if team_name and team_name.strip():
            return self.get_or_create_opponent_team(team_name.strip(), age_group_id)
        raise ValueError(f"Either {side}_team_id or {side}_team_name is required")

    @invalidates_cache(TOURNAMENTS_CACHE_PATTERN, MATCHES_CACHE_PATTERN)
    def create_tournament_match(
        self,
        tournament_id: int,
        match_date: str,
        age_group_id: int,
        season_id: int,
        home_team_id: int | None = None,
        home_team_name: str | None = None,
        away_team_id: int | None = None,
        away_team_name: str | None = None,
        our_team_id: int | None = None,
        opponent_name: str | None = None,
        is_home: bool = True,
        home_score: int | None = None,
        away_score: int | None = None,
        home_penalty_score: int | None = None,
        away_penalty_score: int | None = None,
        match_status: str = "scheduled",
        tournament_group: str | None = None,
        tournament_round: str | None = None,
        tournament_round_order: int | None = None,
        scheduled_kickoff: str | None = None,
        opponent_team_id: int | None = None,
    ) -> dict:
        """Create a match linked to a tournament.

        Each side is either picked by id or resolved by name, and an unknown
        name creates a lightweight tournament-only team. Picking is preferred:
        name resolution matches exactly, so a typo mints a duplicate (SB-817).

        Sides are named home/away because a tournament often has no "our team"
        at all — an admin loading a bracket may track neither side (SB-819).
        The older `our_team_id` + `is_home` + `opponent_*` form still works and
        is mapped onto home/away here.

        Args:
            tournament_id: Tournament this match belongs to
            match_date: ISO date string (YYYY-MM-DD)
            age_group_id: Age group for both teams
            season_id: Season this match falls within
            home_team_id / away_team_id: existing teams chosen by the caller
            home_team_name / away_team_name: team names, created if unknown.
                Per side, give exactly one of id / name.
            our_team_id, opponent_name, opponent_team_id, is_home: deprecated
                pre-SB-819 form, mapped onto the home/away pair
            home_score / away_score: Scores (None = not yet played)
            match_status: 'scheduled', 'completed', etc.
            tournament_group: e.g. 'Group A'
            tournament_round: e.g. 'group_stage', 'quarterfinal'
            scheduled_kickoff: ISO datetime string (optional)

        Returns:
            Created match record dict
        """
        if tournament_round and tournament_round not in VALID_ROUNDS:
            raise ValueError(f"Invalid tournament_round '{tournament_round}'. Must be one of {VALID_ROUNDS}")

        # Deprecated form: map "our team + opponent" onto the home/away pair.
        if home_team_id is None and home_team_name is None and our_team_id is not None:
            if is_home:
                home_team_id = our_team_id
                away_team_id, away_team_name = opponent_team_id, opponent_name
            else:
                away_team_id = our_team_id
                home_team_id, home_team_name = opponent_team_id, opponent_name

        home_id = self._resolve_side("home", home_team_id, home_team_name, age_group_id)
        away_id = self._resolve_side("away", away_team_id, away_team_name, age_group_id)

        if home_id == away_id:
            raise ValueError("A team cannot play itself")

        home_team_id, away_team_id = home_id, away_id

        data: dict = {
            "home_team_id": home_team_id,
            "away_team_id": away_team_id,
            "match_date": match_date,
            "season_id": season_id,
            "age_group_id": age_group_id,
            "match_type_id": TOURNAMENT_MATCH_TYPE_ID,
            "division_id": None,
            "match_status": match_status,
            "source": "manual",
            "tournament_id": tournament_id,
        }

        if home_score is not None:
            data["home_score"] = home_score
        if away_score is not None:
            data["away_score"] = away_score
        if home_penalty_score is not None:
            data["home_penalty_score"] = home_penalty_score
        if away_penalty_score is not None:
            data["away_penalty_score"] = away_penalty_score
        if tournament_group:
            data["tournament_group"] = tournament_group
        if tournament_round:
            data["tournament_round"] = tournament_round
        if tournament_round_order is not None:
            data["tournament_round_order"] = tournament_round_order
        if scheduled_kickoff:
            data["scheduled_kickoff"] = scheduled_kickoff

        try:
            response = self.client.table("matches").insert(data).execute()
            if not response.data:
                raise RuntimeError("Match insert returned no data")
            match = response.data[0]
            logger.info(
                "Created tournament match",
                tournament_id=tournament_id,
                match_id=match["id"],
                home_team_id=home_team_id,
                away_team_id=away_team_id,
            )
            return match
        except Exception:
            logger.exception("Error creating tournament match", tournament_id=tournament_id)
            raise

    @invalidates_cache(TOURNAMENTS_CACHE_PATTERN, MATCHES_CACHE_PATTERN)
    def update_tournament_match(
        self,
        match_id: int,
        home_score: int | None = None,
        away_score: int | None = None,
        home_penalty_score: int | None = None,
        away_penalty_score: int | None = None,
        match_status: str | None = None,
        tournament_group: str | None = None,
        tournament_round: str | None = None,
        tournament_round_order: int | None = None,
        scheduled_kickoff: str | None = None,
        match_date: str | None = None,
        swap_home_away: bool = False,
        home_team_id: int | None = None,
        away_team_id: int | None = None,
        clear: frozenset[str] = frozenset(),
    ) -> dict | None:
        """Update score, status, or context fields on a tournament match.

        A field left at None is not touched. One named in `clear` is set to
        NULL: an admin emptied it (SB-2273). Only CLEARABLE_MATCH_FIELDS can
        be; a match always keeps its date, status and teams.

        home_team_id / away_team_id are the resolution path for TBD
        placeholder matches: when the actual team is announced, callers
        pass the new team's id and the placeholder reference is replaced.
        Postgres enforces home_team_id <> away_team_id, so an accidental
        self-pairing aborts the write instead of silently corrupting data.
        """
        if tournament_round and tournament_round not in VALID_ROUNDS:
            raise ValueError(f"Invalid tournament_round '{tournament_round}'. Must be one of {VALID_ROUNDS}")
        if swap_home_away and (home_team_id is not None or away_team_id is not None):
            raise ValueError("swap_home_away is mutually exclusive with home_team_id / away_team_id")

        unclearable = set(clear) - CLEARABLE_MATCH_FIELDS
        if unclearable:
            raise ValueError(f"Cannot clear {', '.join(sorted(unclearable))}")

        updates: dict = dict.fromkeys(clear)
        if home_score is not None:
            updates["home_score"] = home_score
        if away_score is not None:
            updates["away_score"] = away_score
        if home_penalty_score is not None:
            updates["home_penalty_score"] = home_penalty_score
        if away_penalty_score is not None:
            updates["away_penalty_score"] = away_penalty_score
        if match_status is not None:
            updates["match_status"] = match_status
        if tournament_group is not None:
            updates["tournament_group"] = tournament_group
        if tournament_round is not None:
            updates["tournament_round"] = tournament_round
        if tournament_round_order is not None:
            updates["tournament_round_order"] = tournament_round_order
        if scheduled_kickoff is not None:
            updates["scheduled_kickoff"] = scheduled_kickoff
        if match_date is not None:
            updates["match_date"] = match_date
        if home_team_id is not None:
            updates["home_team_id"] = home_team_id
        if away_team_id is not None:
            updates["away_team_id"] = away_team_id

        if swap_home_away:
            # Fetch current team IDs to swap them
            current = (
                self.client.table("matches").select("home_team_id, away_team_id").eq("id", match_id).single().execute()
            ).data
            if current:
                updates["home_team_id"] = current["away_team_id"]
                updates["away_team_id"] = current["home_team_id"]

        if not updates:
            return None

        try:
            response = self.client.table("matches").update(updates).eq("id", match_id).execute()
            return response.data[0] if response.data else None
        except Exception:
            logger.exception("Error updating tournament match", match_id=match_id)
            raise

    @invalidates_cache(TOURNAMENTS_CACHE_PATTERN, MATCHES_CACHE_PATTERN)
    def delete_tournament_match(self, match_id: int) -> bool:
        """Remove a match from a tournament (deletes the match record entirely)."""
        try:
            self.client.table("matches").delete().eq("id", match_id).execute()
            return True
        except Exception:
            logger.exception("Error deleting tournament match", match_id=match_id)
            return False
