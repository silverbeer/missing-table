"""Tournaments over mt-mcp: list, structure, matches, standings (SB-2182).

How MT stores a tournament, and so how these tools answer: there is no table
per sub-tournament. A ``tournaments`` row has age groups
(``tournament_age_groups``); everything below that lives on each match:

- ``tournament_round`` — group_stage, round_of_16, final, showcase,
  consolation, … (``VALID_ROUNDS``);
- ``tournament_group`` — free text that names the competition and the group or
  bracket inside it: "Showcase · Group 17", "GA Cup Qualifier · Group A",
  "GA Cup Qualifier Bracket C", "AD · Cup Bracket A", "Pro Player Pathway".

``dao.tournament_filters.match_stage_of`` reads those two into a *stage*
(``stage_key`` / ``stage_label``: the competition, "Showcase", "AD Cup",
"GA Cup Qualifier") and a ``stage_group`` (the group or bracket inside it,
"Group 17", "Bracket A"). These tools reuse that reading rather than parse the
strings again, so they name things exactly as the Tournaments page does. The
hierarchy every answer keeps is:

    tournament → age group → competition → group or bracket → round → match

A league (Homegrown, Academy) is not stored on a match either: it is each
side's conference placement at the match's age group. At MLS NEXT Fest a
club's Homegrown and Academy teams play in different showcase groups, so a
group carries the league its sides share.

Rules from CLAUDE.md that shape the results:

- Goal scorers are user data (a manager live-scored the match); most matches
  have none. ``goals`` null means not recorded, never "no goals"; a recorded
  goal whose scorer was not entered (an opponent's goal, typed as "X") has a
  null scorer, and ``goals_unattributed`` counts those plus any goals the score
  has that no event records.
- Players are minors: a scorer is "#7 Tom D." at most (``player_label``).
- A table states its denominator: played of scheduled, per group.
- A match not played has no score: null, never 0-0.
"""

import re
from datetime import date, datetime
from typing import Any, Literal

import structlog
from pydantic import BaseModel, Field

from dao.standings import calculate_standings
from dao.tournament_filters import ROUND_SEQUENCE, humanize_round
from mt_ai.tools.deps import ToolDeps
from mt_ai.tools.live import player_label
from mt_ai.tools.schemas import ToolError, ToolMeta, Viewer

logger = structlog.get_logger()

DEFAULT_MATCH_LIMIT = 50
MAX_MATCH_LIMIT = 200
MAX_TABLES = 24  # a Fest age group's Showcase has ~100 groups: narrow with group or team_id

GROUP_STAGE = "group_stage"
# Rounds that are fixtures, not a bracket: the Fest showcase and consolation games.
FIXTURE_ROUNDS = frozenset({"showcase", "consolation"})
SCORED_STATUSES = frozenset({"completed", "forfeit", "live"})
PLAYED_STATUSES = frozenset({"completed", "forfeit"})
# What a scorer typed for "someone on the other side" (IFA's U15 log uses "X").
_PLACEHOLDER_SCORERS = frozenset({"x", "?", "-", "--", "unknown", "n/a", "na", "opp", "opponent", "og"})

UNAVAILABLE = "Tournament data is unavailable right now."
NO_SCORERS = (
    "Goal scorers are recorded live in the MT app by a team manager; most tournament "
    "matches were not live-scored, so only their scores are known. goals null = not "
    "recorded, never no goals."
)

Format = Literal["groups", "knockout", "groups_and_knockout", "fixtures"]
GroupKind = Literal["group", "bracket"]
Side = Literal["home", "away"]


# ── results ─────────────────────────────────────────────────────────────────


class AgeGroupRef(BaseModel):
    id: int
    name: str


class TournamentSummary(BaseModel):
    id: int
    name: str
    season: str | None = None
    start_date: date | None = None
    end_date: date | None = None
    location: str | None = None
    age_groups: list[AgeGroupRef] = Field(default_factory=list)
    match_count: int | None = None  # null = MT could not count, not 0


class TournamentsResult(BaseModel):
    season: str | None = None
    # null = could not check (see "error"); [] = none in this season.
    tournaments: list[TournamentSummary] | None = None
    error: ToolError | None = None
    meta: ToolMeta = Field(default_factory=ToolMeta)


class RoundSummary(BaseModel):
    key: str  # what get_tournament_matches' round takes
    label: str
    matches: int


class GroupSummary(BaseModel):
    key: str  # the stored tournament_group, e.g. "Showcase · Group 17"
    label: str  # inside its competition, e.g. "Group 17", "Bracket A"
    kind: GroupKind  # "group" plays a table; "bracket" is knockout
    league: str | None = None  # the league its sides share; "mixed"; null = unknown
    teams: int
    matches: int
    played: int
    rounds: list[str]


class CompetitionSummary(BaseModel):
    key: str  # what the other tools' competition takes, e.g. "showcase", "ad_cup"
    label: str
    format: Format
    has_table: bool  # get_tournament_standings answers for it
    matches: int
    played: int
    first_date: date | None = None
    last_date: date | None = None
    rounds: list[RoundSummary]
    # Matches by the league both sides share: {"Homegrown": 40, "Academy": 38, "mixed": 2, "unknown": 1}.
    leagues: dict[str, int]
    group_count: int
    # Its groups and brackets; null when not listed (no age_group asked, see the tool).
    groups: list[GroupSummary] | None = None


class AgeGroupStructure(BaseModel):
    age_group: AgeGroupRef
    matches: int
    played: int
    competitions: list[CompetitionSummary]


class TournamentStructureResult(BaseModel):
    tournament: TournamentSummary | None = None
    # null = could not check; [] = the tournament has no matches (yet).
    age_groups: list[AgeGroupStructure] | None = None
    error: ToolError | None = None
    meta: ToolMeta = Field(default_factory=ToolMeta)


class SideRef(BaseModel):
    id: int | None = None
    name: str
    club: str | None = None
    league: str | None = None  # this side's league at the match's age; null = unplaced


class Goal(BaseModel):
    minute: int | None = None
    extra_time: int | None = None  # minute 45, extra_time 2 is 45+2
    side: Side | None = None
    team: str | None = None
    scorer: str | None = None  # "#7 Tom D." at most; null = not entered
    assist: str | None = None


class TournamentMatch(BaseModel):
    match_id: int
    match_date: date | None = None
    kickoff: datetime | None = None
    status: str | None = None
    round: str | None = None
    round_label: str | None = None
    home: SideRef
    away: SideRef
    # null until played: a fixture has no score, not 0-0.
    home_score: int | None = None
    away_score: int | None = None
    home_penalties: int | None = None
    away_penalties: int | None = None
    # regulation / shootout / draw; null while unplayed.
    decided_by: Literal["regulation", "shootout", "draw"] | None = None
    winner: Side | None = None
    location: str | None = None
    # Goals, oldest first. null = not recorded (the match was not live-scored).
    goals: list[Goal] | None = None
    # Goals the score has whose scorer is unknown: entered without a name, or never entered.
    goals_unattributed: int | None = None


class MatchGroup(BaseModel):
    key: str | None = None  # null for a competition's fixtures outside any group
    label: str | None = None
    kind: GroupKind | None = None
    league: str | None = None
    matches: list[TournamentMatch]


class CompetitionMatches(BaseModel):
    key: str
    label: str
    groups: list[MatchGroup]


class TournamentMatchesResult(BaseModel):
    tournament: TournamentSummary | None = None
    age_group: AgeGroupRef | None = None
    total: int | None = None  # matches the filters select, every page
    offset: int = 0
    next_offset: int | None = None  # pass as offset for more; null = this was the last page
    # null = could not check; [] = nothing matches the filters.
    competitions: list[CompetitionMatches] | None = None
    error: ToolError | None = None
    meta: ToolMeta = Field(default_factory=ToolMeta)


class StandingRow(BaseModel):
    position: int
    team: SideRef
    played: int
    won: int
    drawn: int
    lost: int
    shootout_wins: int
    shootout_losses: int
    goals_for: int
    goals_against: int
    goal_difference: int
    points: int


class GroupTable(BaseModel):
    key: str
    label: str
    league: str | None = None
    played: int  # matches with a result
    scheduled: int  # every match of the group
    rows: list[StandingRow]


class TournamentStandingsResult(BaseModel):
    tournament: TournamentSummary | None = None
    age_group: AgeGroupRef | None = None
    competition: str | None = None
    competition_label: str | None = None
    # false: this competition plays no table (a knockout, or fixtures); see "reason".
    applicable: bool | None = None
    reason: str | None = None
    points_rule: str | None = None
    # null = could not check, or not applicable; [] = no group matched.
    tables: list[GroupTable] | None = None
    table_count: int | None = None  # every table the filters select; more than "tables" when truncated
    error: ToolError | None = None
    meta: ToolMeta = Field(default_factory=ToolMeta)


class _Fail(Exception):
    def __init__(self, kind: str, message: str):
        super().__init__(message)
        self.error = ToolError(kind=kind, message=message)  # type: ignore[arg-type]


# ── helpers ─────────────────────────────────────────────────────────────────


def _date(value: Any) -> date | None:
    if isinstance(value, date):
        return value
    try:
        return date.fromisoformat(str(value)[:10]) if value else None
    except ValueError:
        return None


def _datetime(value: Any) -> datetime | None:
    if not value:
        return None
    try:
        return datetime.fromisoformat(str(value).replace("Z", "+00:00"))
    except ValueError:
        return None


def natural_key(text: str | None) -> tuple:
    """ "Group 2" before "Group 10"; None last."""
    if text is None:
        return (1, ())
    return (0, tuple(int(p) if p.isdigit() else p.lower() for p in re.split(r"(\d+)", text)))


def round_index(key: str | None) -> int:
    return ROUND_SEQUENCE.index(key) if key in ROUND_SEQUENCE else len(ROUND_SEQUENCE)


def _name(obj: Any) -> str | None:
    return obj.get("name") if isinstance(obj, dict) else None


def _side(row: dict, side: Side) -> SideRef:
    team = row.get(f"{side}_team") or {}
    return SideRef(
        id=team.get("id"),
        name=team.get("name") or "Unknown",
        club=_name(row.get(f"{side}_team_club")),
        league=row.get(f"{side}_team_league"),
    )


def match_league(row: dict) -> str:
    """The league both sides share; "mixed" when they differ; "unknown" when either is unplaced."""
    home, away = row.get("home_team_league"), row.get("away_team_league")
    if not home or not away:
        return "unknown"
    return home if home == away else "mixed"


def group_league(rows: list[dict]) -> str | None:
    """The one league every placed side of a group plays in; "mixed"; None when none is placed."""
    leagues = {row.get(f"{s}_team_league") for row in rows for s in ("home", "away")} - {None}
    if not leagues:
        return None
    return leagues.pop() if len(leagues) == 1 else "mixed"


def is_played(row: dict) -> bool:
    return (
        row.get("match_status") in PLAYED_STATUSES
        and row.get("home_score") is not None
        and row.get("away_score") is not None
    )


def group_kind(rows: list[dict]) -> GroupKind:
    return "group" if all(r.get("tournament_round") == GROUP_STAGE for r in rows) else "bracket"


def competition_format(rows: list[dict]) -> Format:
    rounds = {r.get("tournament_round") for r in rows}
    has_table = any(r.get("tournament_round") == GROUP_STAGE and r.get("stage_group") for r in rows)
    has_knockout = bool(rounds - FIXTURE_ROUNDS - {GROUP_STAGE, None})
    if has_table and has_knockout:
        return "groups_and_knockout"
    if has_table:
        return "groups"
    if has_knockout:
        return "knockout"
    return "fixtures"


def _competitions(rows: list[dict]) -> dict[str, list[dict]]:
    """Rows by competition (stage_key), in tournament order: earliest round first, then label."""
    by: dict[str, list[dict]] = {}
    for row in rows:
        by.setdefault(row.get("stage_key") or "none", []).append(row)
    return dict(
        sorted(
            by.items(),
            key=lambda kv: (
                min(round_index(r.get("tournament_round")) for r in kv[1]),
                (kv[1][0].get("stage_label") or kv[0]).lower(),
            ),
        )
    )


def _groups(rows: list[dict]) -> dict[str | None, list[dict]]:
    """A competition's rows by stored tournament_group, naturally ordered; rows outside any group last."""
    by: dict[str | None, list[dict]] = {}
    for row in rows:
        by.setdefault(row.get("tournament_group") if row.get("stage_group") else None, []).append(row)
    return dict(sorted(by.items(), key=lambda kv: natural_key(kv[1][0].get("stage_group") if kv[0] else None)))


def _match_order(row: dict) -> tuple:
    return (
        round_index(row.get("tournament_round")),
        str(row.get("match_date") or "9999"),
        str(row.get("scheduled_kickoff") or "9999"),
        row.get("tournament_round_order") if row.get("tournament_round_order") is not None else 1 << 30,
        row.get("id") or 0,
    )


# ── shared lookups ──────────────────────────────────────────────────────────


def _season_names(deps: ToolDeps) -> dict[int, str]:
    try:
        return {s["id"]: s["name"] for s in deps.seasons.get_all_seasons() if s.get("id") and s.get("name")}
    except Exception:
        logger.warning("tournaments: seasons unavailable")
        return {}


def _summary(t: dict, seasons: dict[int, str]) -> TournamentSummary:
    ages = sorted(
        (AgeGroupRef(id=a["id"], name=a["name"]) for a in (t.get("age_groups") or []) if a and a.get("id")),
        key=lambda a: natural_key(a.name),
    )
    return TournamentSummary(
        id=t["id"],
        name=t.get("name") or f"Tournament {t['id']}",
        season=seasons.get(t.get("season_id")),
        start_date=_date(t.get("start_date")),
        end_date=_date(t.get("end_date")),
        location=t.get("location"),
        age_groups=ages,
        match_count=t.get("match_count"),
    )


def _tournament(deps: ToolDeps, tournament_id: int, viewer: Viewer) -> TournamentSummary:
    if deps.tournaments is None:
        raise _Fail("unavailable", UNAVAILABLE)
    try:
        listed = deps.tournaments.get_active_tournaments(include_test=viewer.include_test)
    except Exception:
        logger.exception("tournaments: list failed")
        raise _Fail("unavailable", UNAVAILABLE) from None
    for t in listed or []:
        if t.get("id") == tournament_id:
            return _summary(t, _season_names(deps))
    raise _Fail("not_found", f"No tournament with id {tournament_id}. list_tournaments gives the ids.")


def _age_group(tournament: TournamentSummary, name: str) -> AgeGroupRef:
    wanted = name.strip().upper()
    for age in tournament.age_groups:
        if age.name.upper() == wanted:
            return age
    names = ", ".join(a.name for a in tournament.age_groups) or "none"
    raise _Fail("invalid_args", f"{tournament.name} has no {name} age group; it has: {names}.")


def _rows(deps: ToolDeps, tournament_id: int, age_id: int | None, viewer: Viewer) -> list[dict]:
    try:
        return deps.tournaments.get_tournament_match_rows(  # type: ignore[union-attr]
            tournament_id, age_group_id=age_id, include_test=viewer.include_test
        )
    except Exception:
        logger.exception("tournaments: match rows failed", tournament_id=tournament_id, age_group_id=age_id)
        raise _Fail("unavailable", UNAVAILABLE) from None


def _competition_rows(rows: list[dict], competition: str) -> tuple[str, list[dict]]:
    """``(label, rows)`` of one competition, by key or label; invalid_args lists the others."""
    comps = _competitions(rows)
    wanted = competition.strip().lower()
    for key, comp_rows in comps.items():
        if wanted in (key.lower(), (comp_rows[0].get("stage_label") or "").lower()):
            return key, comp_rows
    names = ", ".join(f"{k} ({v[0].get('stage_label')})" for k, v in comps.items()) or "none"
    raise _Fail("invalid_args", f"No competition {competition!r} here. Competitions: {names}.")


def _group_matches(group: str, key: str | None, rows: list[dict]) -> bool:
    wanted = group.strip().lower()
    return key is not None and wanted in (key.lower(), (rows[0].get("stage_group") or "").lower())


# ── list_tournaments ────────────────────────────────────────────────────────


def list_tournaments(deps: ToolDeps, season: str | None = None, *, viewer: Viewer) -> TournamentsResult:
    """Tournaments the viewer can see, newest first, optionally of one season."""
    if deps.tournaments is None:
        return TournamentsResult(season=season, error=ToolError(kind="unavailable", message=UNAVAILABLE))
    seasons = _season_names(deps)
    season_id = None
    if season:
        season_id = next((i for i, n in seasons.items() if n.lower() == season.strip().lower()), None)
        if season_id is None:
            known = ", ".join(sorted(seasons.values(), reverse=True)) or "none"
            return TournamentsResult(
                season=season,
                error=ToolError(kind="invalid_args", message=f"No season {season!r}. Seasons: {known}."),
            )
    try:
        listed = deps.tournaments.get_active_tournaments(include_test=viewer.include_test, season_id=season_id)
    except Exception:
        logger.exception("tournaments: list failed")
        return TournamentsResult(season=season, error=ToolError(kind="unavailable", message=UNAVAILABLE))
    return TournamentsResult(season=season, tournaments=[_summary(t, seasons) for t in listed or []])


# ── get_tournament ──────────────────────────────────────────────────────────


def _group_summaries(rows: list[dict]) -> list[GroupSummary]:
    out = []
    for key, g_rows in _groups(rows).items():
        if key is None:
            continue
        teams = {r.get(f"{s}_team", {}).get("id") for r in g_rows for s in ("home", "away")} - {None}
        out.append(
            GroupSummary(
                key=key,
                label=g_rows[0].get("stage_group") or key,
                kind=group_kind(g_rows),
                league=group_league(g_rows),
                teams=len(teams),
                matches=len(g_rows),
                played=sum(is_played(r) for r in g_rows),
                rounds=sorted({r.get("tournament_round") for r in g_rows} - {None}, key=round_index),
            )
        )
    return out


def _competition_summary(key: str, rows: list[dict], with_groups: bool) -> CompetitionSummary:
    rounds: dict[str, int] = {}
    for r in rows:
        if r.get("tournament_round"):
            rounds[r["tournament_round"]] = rounds.get(r["tournament_round"], 0) + 1
    leagues: dict[str, int] = {}
    for r in rows:
        league = match_league(r)
        leagues[league] = leagues.get(league, 0) + 1
    dates = sorted(d for d in (_date(r.get("match_date")) for r in rows) if d)
    groups = _group_summaries(rows)
    fmt = competition_format(rows)
    return CompetitionSummary(
        key=key,
        label=rows[0].get("stage_label") or key,
        format=fmt,
        has_table=fmt in ("groups", "groups_and_knockout"),
        matches=len(rows),
        played=sum(is_played(r) for r in rows),
        first_date=dates[0] if dates else None,
        last_date=dates[-1] if dates else None,
        rounds=[
            RoundSummary(key=k, label=humanize_round(k), matches=n)
            for k, n in sorted(rounds.items(), key=lambda kv: round_index(kv[0]))
        ],
        leagues=dict(sorted(leagues.items())),
        group_count=len(groups),
        groups=groups if with_groups else None,
    )


def build_structure(rows: list[dict], ages: list[AgeGroupRef], with_groups: bool) -> list[AgeGroupStructure]:
    """Rows → age group → competition (→ groups and brackets). Pure."""
    by_age: dict[int, list[dict]] = {}
    for r in rows:
        age_id = (r.get("age_group") or {}).get("id")
        if age_id is not None:
            by_age.setdefault(age_id, []).append(r)
    known = {a.id: a for a in ages}
    for age_id, age_rows in by_age.items():  # an age with matches the tournament does not list
        if age_id not in known:
            known[age_id] = AgeGroupRef(id=age_id, name=(age_rows[0].get("age_group") or {}).get("name") or "?")
    out = []
    for age in sorted(known.values(), key=lambda a: natural_key(a.name)):
        age_rows = by_age.get(age.id)
        if not age_rows:
            continue
        out.append(
            AgeGroupStructure(
                age_group=age,
                matches=len(age_rows),
                played=sum(is_played(r) for r in age_rows),
                competitions=[
                    _competition_summary(k, c_rows, with_groups) for k, c_rows in _competitions(age_rows).items()
                ],
            )
        )
    return out


def get_tournament(
    deps: ToolDeps,
    tournament_id: int,
    age_group: str | None = None,
    competition: str | None = None,
    *,
    viewer: Viewer,
) -> TournamentStructureResult:
    """One tournament's structure. Groups and brackets are listed only for one age group."""
    tournament = None
    try:
        tournament = _tournament(deps, tournament_id, viewer)
        age = _age_group(tournament, age_group) if age_group else None
        rows = _rows(deps, tournament_id, age.id if age else None, viewer)
        if competition:
            _, rows = _competition_rows(rows, competition)
        structure = build_structure(rows, [age] if age else tournament.age_groups, with_groups=age is not None)
    except _Fail as f:
        return TournamentStructureResult(tournament=tournament, error=f.error)
    return TournamentStructureResult(tournament=tournament, age_groups=structure)


# ── get_tournament_matches ──────────────────────────────────────────────────


def _entered_name(name: str | None) -> str | None:
    """The name a scorer typed, or None when it stands for "someone" ("X", "?")."""
    if not name or len(name.strip()) < 2 or name.strip().lower() in _PLACEHOLDER_SCORERS:
        return None
    return name


def _goals(row: dict, events: list[dict], deps: ToolDeps, players: dict[int, dict | None]) -> list[Goal]:
    sides = {(row.get("home_team") or {}).get("id"): "home", (row.get("away_team") or {}).get("id"): "away"}
    names = {"home": (row.get("home_team") or {}).get("name"), "away": (row.get("away_team") or {}).get("name")}

    def lookup(player_id: Any) -> dict | None:
        if not isinstance(player_id, int) or deps.roster is None:
            return None
        if player_id not in players:
            try:
                players[player_id] = deps.roster.get_player_by_id(player_id)
            except Exception:
                logger.warning("tournaments: roster lookup failed", player_id=player_id)
                players[player_id] = None
        return players[player_id]

    out = []
    for e in sorted(events, key=lambda e: ((e.get("match_minute") or 0), (e.get("extra_time") or 0))):
        side = sides.get(e.get("team_id"))
        # player_label(None, None) is None: a goal entered without a name keeps a null scorer.
        scorer = player_label(lookup(e.get("player_id")), _entered_name(e.get("player_name")))
        assist = player_label(lookup(e.get("assist_player_id")), _entered_name(e.get("assist_player_name")))
        out.append(
            Goal(
                minute=e.get("match_minute"),
                extra_time=e.get("extra_time") or None,
                side=side,  # type: ignore[arg-type]
                team=names.get(side) if side else None,
                scorer=scorer,
                assist=assist,
            )
        )
    return out


def to_match(row: dict, events: list[dict] | None, deps: ToolDeps, players: dict[int, dict | None]) -> TournamentMatch:
    """One stored match row (and its goal events: None = not checked) as a result."""
    scored = row.get("match_status") in SCORED_STATUSES
    home, away = (row.get("home_score"), row.get("away_score")) if scored else (None, None)
    hp, ap = row.get("home_penalty_score"), row.get("away_penalty_score")
    decided_by = winner = None
    if is_played(row):
        if home != away:
            decided_by, winner = "regulation", ("home" if home > away else "away")
        elif hp is not None and ap is not None and hp != ap:
            decided_by, winner = "shootout", ("home" if hp > ap else "away")
        else:
            decided_by = "draw"
    goals = unattributed = None
    if events:
        goals = _goals(row, events, deps, players)
        total = (home or 0) + (away or 0)
        unattributed = sum(g.scorer is None for g in goals) + max(0, total - len(goals))
    return TournamentMatch(
        match_id=row["id"],
        match_date=_date(row.get("match_date")),
        kickoff=_datetime(row.get("scheduled_kickoff")),
        status=row.get("match_status"),
        round=row.get("tournament_round"),
        round_label=humanize_round(row["tournament_round"]) if row.get("tournament_round") else None,
        home=_side(row, "home"),
        away=_side(row, "away"),
        home_score=home,
        away_score=away,
        home_penalties=hp if scored else None,
        away_penalties=ap if scored else None,
        decided_by=decided_by,
        winner=winner,
        location=row.get("location"),
        goals=goals,
        goals_unattributed=unattributed,
    )


def select_rows(
    rows: list[dict],
    *,
    competition: str | None = None,
    group: str | None = None,
    round: str | None = None,
    team_id: int | None = None,
    on_date: date | None = None,
) -> list[tuple[str, str | None, dict]]:
    """``(competition key, group key, row)`` the filters keep, in answer order. Pure."""
    comps = _competitions(rows)
    if competition:
        key, _ = _competition_rows(rows, competition)
        comps = {key: comps[key]}
    out = []
    for c_key, c_rows in comps.items():
        groups = _groups(c_rows)
        if group:
            groups = {k: v for k, v in groups.items() if _group_matches(group, k, v)}
        for g_key, g_rows in groups.items():
            for r in sorted(g_rows, key=_match_order):
                if round and r.get("tournament_round") != round:
                    continue
                if team_id is not None and team_id not in (
                    (r.get("home_team") or {}).get("id"),
                    (r.get("away_team") or {}).get("id"),
                ):
                    continue
                if on_date and _date(r.get("match_date")) != on_date:
                    continue
                out.append((c_key, g_key, r))
    return out


def get_tournament_matches(
    deps: ToolDeps,
    tournament_id: int,
    age_group: str,
    competition: str | None = None,
    group: str | None = None,
    round: str | None = None,
    team_id: int | None = None,
    on_date: str | None = None,
    limit: int = DEFAULT_MATCH_LIMIT,
    offset: int = 0,
    *,
    viewer: Viewer,
) -> TournamentMatchesResult:
    tournament = age = None
    limit = max(1, min(limit, MAX_MATCH_LIMIT))
    offset = max(0, offset)
    try:
        tournament = _tournament(deps, tournament_id, viewer)
        age = _age_group(tournament, age_group)
        day = None
        if on_date:
            day = _date(on_date)
            if day is None:
                raise _Fail("invalid_args", f"on_date {on_date!r} is not a YYYY-MM-DD day.")
        rows = _rows(deps, tournament_id, age.id, viewer)
        selected = select_rows(rows, competition=competition, group=group, round=round, team_id=team_id, on_date=day)
    except _Fail as f:
        return TournamentMatchesResult(tournament=tournament, age_group=age, error=f.error)

    page = selected[offset : offset + limit]
    events: dict[int, list[dict]] | None = {}
    if page:
        if deps.events is None:
            events = None
        else:
            try:
                events = deps.events.get_goal_events_for_matches([r["id"] for _, _, r in page])
            except Exception:
                logger.exception("tournaments: goal events failed")
                events = None
    players: dict[int, dict | None] = {}
    competitions: list[CompetitionMatches] = []
    labels = {k: v[0].get("stage_label") or k for k, v in _competitions(rows).items()}
    group_rows = {(c, g): [r for cc, gg, r in selected if (cc, gg) == (c, g)] for c, g, _ in page}
    for c_key, g_key, row in page:
        if not competitions or competitions[-1].key != c_key:
            competitions.append(CompetitionMatches(key=c_key, label=labels.get(c_key, c_key), groups=[]))
        groups = competitions[-1].groups
        if not groups or groups[-1].key != g_key:
            g_rows = group_rows[(c_key, g_key)]
            groups.append(
                MatchGroup(
                    key=g_key,
                    label=row.get("stage_group") if g_key else None,
                    kind=group_kind(g_rows) if g_key else None,
                    league=group_league(g_rows) if g_key else None,
                    matches=[],
                )
            )
        groups[-1].matches.append(to_match(row, None if events is None else events.get(row["id"]), deps, players))

    end = offset + len(page)
    error = ToolError(kind="unavailable", message="Goal scorers are unavailable right now.") if events is None else None
    return TournamentMatchesResult(
        tournament=tournament,
        age_group=age,
        total=len(selected),
        offset=offset,
        next_offset=end if end < len(selected) else None,
        competitions=competitions,
        error=error,
        meta=ToolMeta(source="mixed", coverage=NO_SCORERS, truncated=end < len(selected)),
    )


# ── get_tournament_standings ────────────────────────────────────────────────


def _standings_input(row: dict, shootout_points: bool) -> dict:
    """A stored row in calculate_standings' shape: teams with their clubs, the shootout rule."""
    return {
        **row,
        "home_team": {**(row.get("home_team") or {}), "club": row.get("home_team_club")},
        "away_team": {**(row.get("away_team") or {}), "club": row.get("away_team_club")},
        "tournament": {"shootout_points": shootout_points},
    }


def group_table(key: str, rows: list[dict]) -> GroupTable:
    """One group's table: MLS NEXT order (points per match, then the tiebreaks). Pure.

    A team scheduled in the group that has not played yet has a row with
    played 0: a measurement (it has played nothing), at the bottom.
    """
    shootout_points = any(r.get("tournament_shootout_points") for r in rows)
    played = [_standings_input(r, shootout_points) for r in rows if is_played(r)]
    table = calculate_standings(played)
    teams: dict[int | None, dict] = {}
    for r in rows:
        for s in ("home", "away"):
            team = r.get(f"{s}_team") or {}
            teams.setdefault(team.get("id"), {"side": _side(r, s)})
    seen = set()
    out = []
    for row in table:
        side = teams.get(row.get("team_id"), {}).get("side") or SideRef(id=row.get("team_id"), name=row["team"])
        seen.add(row.get("team_id"))
        out.append((side, row))
    for team_id, info in sorted(teams.items(), key=lambda kv: kv[1]["side"].name):
        if team_id not in seen:
            out.append((info["side"], None))
    return GroupTable(
        key=key,
        label=rows[0].get("stage_group") or key,
        league=group_league(rows),
        played=len(played),
        scheduled=len(rows),
        rows=[
            StandingRow(
                position=i,
                team=side,
                played=r["played"] if r else 0,
                won=r["wins"] if r else 0,
                drawn=r["draws"] if r else 0,
                lost=r["losses"] if r else 0,
                shootout_wins=r["shootout_wins"] if r else 0,
                shootout_losses=r["shootout_losses"] if r else 0,
                goals_for=r["goals_for"] if r else 0,
                goals_against=r["goals_against"] if r else 0,
                goal_difference=r["goal_difference"] if r else 0,
                points=r["points"] if r else 0,
            )
            for i, (side, r) in enumerate(out, start=1)
        ],
    )


def get_tournament_standings(
    deps: ToolDeps,
    tournament_id: int,
    age_group: str,
    competition: str,
    group: str | None = None,
    team_id: int | None = None,
    *,
    viewer: Viewer,
) -> TournamentStandingsResult:
    tournament = age = None
    try:
        tournament = _tournament(deps, tournament_id, viewer)
        age = _age_group(tournament, age_group)
        rows = _rows(deps, tournament_id, age.id, viewer)
        key, c_rows = _competition_rows(rows, competition)
    except _Fail as f:
        return TournamentStandingsResult(tournament=tournament, age_group=age, competition=competition, error=f.error)

    label = c_rows[0].get("stage_label") or key
    base = TournamentStandingsResult(tournament=tournament, age_group=age, competition=key, competition_label=label)
    groups = {
        k: [r for r in v if r.get("tournament_round") == GROUP_STAGE]
        for k, v in _groups(c_rows).items()
        if k is not None
    }
    groups = {k: v for k, v in groups.items() if v}
    if not groups:
        fmt = competition_format(c_rows)
        what = "a knockout" if fmt == "knockout" else "played as fixtures"
        base.applicable = False
        base.reason = f"{label} at {age.name} is {what}, with no group table. get_tournament_matches has its results."
        return base

    if group:
        groups = {k: v for k, v in groups.items() if _group_matches(group, k, v)}
    if team_id is not None:
        groups = {
            k: v
            for k, v in groups.items()
            if any(team_id in ((r.get("home_team") or {}).get("id"), (r.get("away_team") or {}).get("id")) for r in v)
        }
    shootout = any(r.get("tournament_shootout_points") for r in c_rows)
    tables = [group_table(k, v) for k, v in list(groups.items())[:MAX_TABLES]]
    base.applicable = True
    base.points_rule = (
        "Win 3, draw 1; a level match decided on penalties is 2 to the shootout winner and 1 to the loser."
        if shootout
        else "Win 3, draw 1, loss 0. A shootout decides nothing in the table."
    )
    base.tables = tables
    base.table_count = len(groups)
    base.meta = ToolMeta(
        source="scraper",
        truncated=len(groups) > len(tables),
        coverage=(
            f"{len(groups)} groups match; the first {len(tables)} are shown. Pass group or team_id for one."
            if len(groups) > len(tables)
            else None
        ),
    )
    return base
