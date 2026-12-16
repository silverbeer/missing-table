"""What the MT AI tools need from the data layer, and nothing more.

The tools depend on these Protocols rather than on the DAO classes, so tests
pass small hand-written fakes and the real DAOs satisfy them unchanged.
"""

from collections.abc import Iterable
from dataclasses import dataclass
from datetime import datetime
from typing import Protocol


class TeamSource(Protocol):
    def get_all_teams(self) -> list[dict]: ...

    def resolve_team_by_name(self, name: str, league_id: int | None = None) -> dict | None: ...


class ClubSource(Protocol):
    def get_all_clubs(self, include_team_counts: bool = True) -> list[dict]: ...


class LeagueSource(Protocol):
    def get_all_leagues(self, include_test: bool = False) -> list[dict]: ...


class MatchSource(Protocol):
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
    ) -> list[dict]: ...

    def get_season_results(
        self,
        season_id: int,
        age_group_id: int,
        league_ids: list[int] | tuple[int, ...],
        match_type_ids: list[int] | tuple[int, ...],
        statuses: tuple[str, ...] = ("completed", "forfeit"),
        include_test: bool = False,
    ) -> list[dict]: ...

    def team_has_matches_in_season(self, team_id: int, season_id: int, include_test: bool = False) -> bool: ...

    # get_team_dossier's for_match_id (SB-1780). None for an unknown match; with
    # raise_on_error a failed read raises instead of looking like an unknown match.
    def get_match_by_id(
        self, match_id: int, include_test: bool = False, *, raise_on_error: bool = False
    ) -> dict | None: ...

    def get_standings(
        self,
        season_id: int | None = None,
        age_group_id: int | None = None,
        division_id: int | None = None,
        match_type: str = "League",
        include_test: bool = False,
        *,
        raise_on_error: bool = False,
    ) -> dict: ...


class LiveMatchSource(Protocol):
    def get_live_match_state(self, match_id: int, include_test: bool = False) -> dict | None: ...


class MatchEventSource(Protocol):
    def get_key_events(self, match_id: int) -> list[dict] | None: ...

    # The tournament tools (SB-2182): one read for a page of matches. None = read failed.
    def get_goal_events_for_matches(self, match_ids: list[int]) -> dict[int, list[dict]] | None: ...

    # get_match_result (SB-2185): penalty_kick events in the order taken. None = read failed.
    def get_shootout_kicks(self, match_id: int) -> list[dict] | None: ...


class RosterSource(Protocol):
    def get_player_by_id(self, player_id: int) -> dict | None: ...


class MatchPreviewSource(Protocol):
    """The match screen's preview blocks (`MatchDAO.get_match_preview`, SB-2185)."""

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
    ) -> dict: ...


class LineupSource(Protocol):
    """One side's lineup for a match (`LineupDAO.get_lineup`, SB-2185). None = none set."""

    def get_lineup(self, match_id: int, team_id: int, *, raise_on_error: bool = False) -> dict | None: ...


class MotwSource(Protocol):
    def list_for_week(self, week_start: str, *, include_test: bool = False) -> list[dict]: ...


class PowerRatingSource(Protocol):
    """The stored MT Power Rating runs (`dao.power_rating_dao.PowerRatingDAO`, SB-1808)."""

    def latest_run(self, season_id: int, age_group_id: int, league_id: int) -> dict | None: ...

    def run_as_of(self, season_id: int, age_group_id: int, league_id: int, at: datetime) -> dict | None: ...

    def run_payload(self, run_id: int) -> dict | None: ...

    def runs(self, season_id: int, age_group_id: int, league_id: int) -> list[dict]: ...

    def team_ratings(self, team_id: int, run_ids: Iterable[int]) -> list[dict]: ...

    def team_deltas(self, run_id: int, team_id: int) -> list[dict]: ...

    def matches_by_ids(self, match_ids: Iterable[int]) -> list[dict]: ...

    def massey_ranks(self, run_id: int) -> dict[int, int]: ...


class TournamentSource(Protocol):
    """Tournaments and their matches (`dao.tournament_dao.TournamentDAO`, SB-2182)."""

    def get_active_tournaments(self, include_test: bool = False, season_id: int | None = None) -> list[dict]: ...

    def get_tournament_match_rows(
        self, tournament_id: int, *, age_group_id: int | None = None, include_test: bool = False
    ) -> list[dict]: ...


class SeasonSource(Protocol):
    def get_current_season(self) -> dict | None: ...

    def get_all_seasons(self) -> list[dict]: ...


@dataclass(frozen=True)
class ToolDeps:
    teams: TeamSource
    clubs: ClubSource
    leagues: LeagueSource
    matches: MatchSource
    seasons: SeasonSource
    # get_live_match only (SB-1584). Optional so callers that never ask about a live
    # match don't need them; the tool reports "unavailable" without them.
    live: LiveMatchSource | None = None
    events: MatchEventSource | None = None
    roster: RosterSource | None = None
    # suggest_motw_candidates only (SB-1551): the week's pick and the recent ones.
    motw: MotwSource | None = None
    # get_power_rating / get_power_rating_team only (SB-1808): the stored runs.
    power_rating: PowerRatingSource | None = None
    # the tournament tools only (SB-2182).
    tournaments: TournamentSource | None = None
    # get_match_preview only (SB-2185).
    preview: MatchPreviewSource | None = None
    lineups: LineupSource | None = None


def dao_tool_deps() -> ToolDeps:
    """The production data sources: one shared Supabase connection, real DAOs."""
    # Imported here: the DAOs pull in Supabase and Redis, which the tool tests never need.
    from dao.club_dao import ClubDAO
    from dao.league_dao import LeagueDAO
    from dao.lineup_dao import LineupDAO
    from dao.match_dao import MatchDAO, SupabaseConnection
    from dao.match_event_dao import MatchEventDAO
    from dao.motw_dao import MotwDAO
    from dao.power_rating_dao import PowerRatingDAO
    from dao.roster_dao import RosterDAO
    from dao.season_dao import SeasonDAO
    from dao.team_dao import TeamDAO
    from dao.tournament_dao import TournamentDAO

    conn = SupabaseConnection()
    matches = MatchDAO(conn)
    return ToolDeps(
        teams=TeamDAO(conn),
        clubs=ClubDAO(conn),
        leagues=LeagueDAO(conn),
        matches=matches,
        seasons=SeasonDAO(conn),
        live=matches,
        events=MatchEventDAO(conn),
        roster=RosterDAO(conn),
        motw=MotwDAO(conn),
        power_rating=PowerRatingDAO(conn),
        tournaments=TournamentDAO(conn),
        preview=matches,
        lineups=LineupDAO(conn),
    )
