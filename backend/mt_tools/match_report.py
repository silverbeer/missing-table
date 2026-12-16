"""One match over mt-mcp: the post-match result and the pre-match preview (SB-2185).

``get_match_result`` is the match screen after the final whistle: the score,
who scored and assisted, and a penalty shootout kick by kick.
``get_match_preview`` is the match screen before kick-off: kick-off, venue,
competition, and its four blocks — recent form, common opponents,
head-to-head, lineups.

Rules from CLAUDE.md that shape the results:

- Goals, kicks and lineups are user data: a manager live-scored the match or
  set a lineup, and most matches have none. ``goals`` null means not recorded,
  never no goals. ``shootout`` null means no kick was logged; it is never
  rebuilt from the penalty totals, which stay as their own fields.
- Players are minors: a player is "#7 Tom D." at most (``player_label``).
- A match not played has no score: null, never 0-0.
- Absent is not empty: a list that is null could not be read; [] was read and
  has nothing in it. A side with no lineup is null, never an empty formation.
"""

from typing import Any, Literal

import structlog
from pydantic import BaseModel, Field

from mt_ai.tools.deps import ToolDeps
from mt_ai.tools.live import player_label
from mt_ai.tools.schemas import ToolError, ToolMeta, Viewer
from mt_tools.tournaments import (
    PLAYED_STATUSES,
    SCORED_STATUSES,
    Goal,
    Side,
    _entered_name,
    _goals,
)

logger = structlog.get_logger()

UNAVAILABLE = "This match is unavailable right now."
NO_GOALS = (
    "Goal scorers are recorded live in the MT app by a team manager; most matches were "
    "not live-scored, so only their scores are known. goals null = not recorded, never no goals."
)
NO_KICKS = (
    "shootout null = no kick was logged in the MT app. The penalty totals still stand; "
    "never invent the kicks from them."
)
RECENT_COUNT = 5


class TeamSide(BaseModel):
    id: int | None = None
    name: str
    club: str | None = None


class MatchHeader(BaseModel):
    match_id: int
    match_date: str | None = None
    kickoff: str | None = None
    status: str | None = None
    competition: str | None = None  # League, Flex, Tournament, Friendly…
    age_group: str | None = None
    division: str | None = None
    tournament: str | None = None
    tournament_round: str | None = None
    tournament_group: str | None = None
    location: str | None = None  # venue and pitch, when the feed has one
    home: TeamSide
    away: TeamSide


# ── get_match_result ───────────────────────────────────────────────────────


class ShootoutKick(BaseModel):
    order: int  # 1 = first kick taken
    side: Side | None = None
    team: str | None = None
    taker: str | None = None  # "#7 Tom D." at most; null = not entered
    outcome: Literal["scored", "missed"]
    # The keeper who saved a missed kick, when one was recorded: a miss with a
    # keeper is a save; a miss without one may be a save nobody logged.
    saved_by: str | None = None


class MatchResult(BaseModel):
    match: MatchHeader | None = None
    # null until played: a fixture has no score, not 0-0.
    home_score: int | None = None
    away_score: int | None = None
    home_penalties: int | None = None
    away_penalties: int | None = None
    decided_by: Literal["regulation", "shootout", "draw"] | None = None
    winner: Side | None = None
    # Goals, oldest first. null = not recorded (the match was not live-scored).
    goals: list[Goal] | None = None
    goals_unattributed: int | None = None
    # Kicks in the order taken. null = none logged (or could not be read: see error).
    shootout: list[ShootoutKick] | None = None
    error: ToolError | None = None
    meta: ToolMeta = Field(default_factory=ToolMeta)


# ── get_match_preview ──────────────────────────────────────────────────────


class PastMatch(BaseModel):
    match_id: int
    match_date: str | None = None
    season: str | None = None
    age_group: str | None = None
    competition: str | None = None
    home_team: str
    away_team: str
    home_score: int | None = None
    away_score: int | None = None
    home_penalties: int | None = None
    away_penalties: int | None = None
    # W/D/L for the team the list is about; null for head-to-head (two subjects).
    result: Literal["W", "D", "L"] | None = None


class RecentForm(BaseModel):
    home: list[PastMatch]
    away: list[PastMatch]


class CommonOpponent(BaseModel):
    opponent_id: int
    opponent: str
    home_team_matches: list[PastMatch]  # the home side's results against this opponent
    away_team_matches: list[PastMatch]


class LineupPlayer(BaseModel):
    position: str | None = None
    player: str | None = None  # "#7 Tom D." at most


class Lineup(BaseModel):
    formation: str | None = None
    players: list[LineupPlayer]


class Lineups(BaseModel):
    home: Lineup | None = None  # null = no lineup set
    away: Lineup | None = None


class MatchPreviewResult(BaseModel):
    match: MatchHeader | None = None
    recent_form: RecentForm | None = None
    common_opponents: list[CommonOpponent] | None = None
    head_to_head: list[PastMatch] | None = None
    lineups: Lineups | None = None
    error: ToolError | None = None
    meta: ToolMeta = Field(default_factory=ToolMeta)


# ── shared ─────────────────────────────────────────────────────────────────


def _header(row: dict) -> MatchHeader:
    def club(side: str) -> str | None:
        c = row.get(f"{side}_team_club")
        return c.get("name") if isinstance(c, dict) else None

    return MatchHeader(
        match_id=row["id"],
        match_date=_str(row.get("match_date")),
        kickoff=_str(row.get("scheduled_kickoff")),
        status=row.get("match_status"),
        competition=row.get("match_type_name"),
        age_group=row.get("age_group_name"),
        division=row.get("division_name") if row.get("division_name") != "Unknown" else None,
        tournament=row.get("tournament_name"),
        tournament_round=row.get("tournament_round"),
        tournament_group=row.get("tournament_group"),
        location=row.get("location") or row.get("tournament_location"),
        home=TeamSide(id=row.get("home_team_id"), name=row.get("home_team_name") or "Unknown", club=club("home")),
        away=TeamSide(id=row.get("away_team_id"), name=row.get("away_team_name") or "Unknown", club=club("away")),
    )


def _str(value: Any) -> str | None:
    return None if value is None else str(value)


def _load(deps: ToolDeps, match_id: int, viewer: Viewer) -> tuple[dict | None, ToolError | None]:
    try:
        row = deps.matches.get_match_by_id(match_id, include_test=viewer.include_test, raise_on_error=True)
    except Exception:
        logger.warning("match_report: match read failed", match_id=match_id)
        return None, ToolError(kind="unavailable", message=UNAVAILABLE)
    if not row:
        return None, ToolError(kind="not_found", message=f"No match {match_id}.")
    return row, None


def _lookup(deps: ToolDeps, players: dict[int, dict | None]):
    def lookup(player_id: Any) -> dict | None:
        if not isinstance(player_id, int) or deps.roster is None:
            return None
        if player_id not in players:
            try:
                players[player_id] = deps.roster.get_player_by_id(player_id)
            except Exception:
                logger.warning("match_report: roster lookup failed", player_id=player_id)
                players[player_id] = None
        return players[player_id]

    return lookup


# ── get_match_result ───────────────────────────────────────────────────────


def _tournament_row(row: dict) -> dict:
    """The nested team shape ``tournaments._goals`` reads."""
    return {
        **row,
        "home_team": {"id": row.get("home_team_id"), "name": row.get("home_team_name")},
        "away_team": {"id": row.get("away_team_id"), "name": row.get("away_team_name")},
    }


def shootout_kicks(row: dict, kicks: list[dict], deps: ToolDeps, players: dict[int, dict | None]) -> list[ShootoutKick]:
    """The logged kicks, in the order taken (the DAO orders them)."""
    sides = {row.get("home_team_id"): "home", row.get("away_team_id"): "away"}
    names = {"home": row.get("home_team_name"), "away": row.get("away_team_name")}
    lookup = _lookup(deps, players)
    out = []
    for i, k in enumerate(kicks, start=1):
        side = sides.get(k.get("team_id"))
        scored = bool(k.get("penalty_scored"))
        out.append(
            ShootoutKick(
                order=i,
                side=side,  # type: ignore[arg-type]
                team=names.get(side) if side else None,
                taker=player_label(lookup(k.get("player_id")), _entered_name(k.get("player_name"))),
                outcome="scored" if scored else "missed",
                saved_by=None
                if scored
                else player_label(lookup(k.get("saved_by_player_id")), _entered_name(k.get("saved_by_player_name"))),
            )
        )
    return out


def get_match_result(deps: ToolDeps, match_id: int, *, viewer: Viewer) -> MatchResult:
    """The score, the goals and the shootout kick by kick for one match."""
    row, error = _load(deps, match_id, viewer)
    if error:
        return MatchResult(error=error)
    assert row is not None

    status = row.get("match_status")
    scored = status in SCORED_STATUSES
    home, away = (row.get("home_score"), row.get("away_score")) if scored else (None, None)
    hp, ap = (row.get("home_penalty_score"), row.get("away_penalty_score")) if scored else (None, None)
    decided_by = winner = None
    if status in PLAYED_STATUSES and home is not None and away is not None:
        if home != away:
            decided_by, winner = "regulation", ("home" if home > away else "away")
        elif hp is not None and ap is not None and hp != ap:
            decided_by, winner = "shootout", ("home" if hp > ap else "away")
        else:
            decided_by = "draw"

    players: dict[int, dict | None] = {}
    failed: list[str] = []
    notes: list[str] = []

    goals = unattributed = None
    events = deps.events.get_key_events(match_id) if deps.events is not None else None
    if events is None:
        failed.append("goal scorers")
    goal_events = [e for e in events or [] if e.get("event_type") == "goal"]
    if goal_events:
        goals = _goals(_tournament_row(row), goal_events, deps, players)
        total = (home or 0) + (away or 0)
        unattributed = sum(g.scorer is None for g in goals) + max(0, total - len(goals))
    elif scored:
        notes.append(NO_GOALS)

    shootout = None
    getter = getattr(deps.events, "get_shootout_kicks", None)
    kicks = getter(match_id) if getter is not None else None
    if kicks is None:
        failed.append("the shootout")
    elif kicks:
        shootout = shootout_kicks(row, kicks, deps, players)
    elif hp is not None or ap is not None:
        notes.append(NO_KICKS)

    return MatchResult(
        match=_header(row),
        home_score=home,
        away_score=away,
        home_penalties=hp,
        away_penalties=ap,
        decided_by=decided_by,
        winner=winner,
        goals=goals,
        goals_unattributed=unattributed,
        shootout=shootout,
        error=ToolError(kind="unavailable", message=f"Could not read {' or '.join(failed)} right now.")
        if failed
        else None,
        meta=ToolMeta(source="mixed", coverage=" ".join(notes) or None),
    )


# ── get_match_preview ──────────────────────────────────────────────────────


def _outcome(m: dict, team_id: int | None) -> Literal["W", "D", "L"] | None:
    hs, as_ = m.get("home_score"), m.get("away_score")
    if hs is None or as_ is None or team_id is None:
        return None
    mine, theirs = (hs, as_) if m.get("home_team_id") == team_id else (as_, hs)
    return "W" if mine > theirs else "L" if mine < theirs else "D"


def _past(m: dict, team_id: int | None = None) -> PastMatch:
    def known(v: Any) -> str | None:
        return None if v in (None, "Unknown") else v

    return PastMatch(
        match_id=m["id"],
        match_date=_str(m.get("match_date")),
        season=known(m.get("season_name")),
        age_group=known(m.get("age_group_name")),
        competition=known(m.get("match_type_name")),
        home_team=m.get("home_team_name") or "Unknown",
        away_team=m.get("away_team_name") or "Unknown",
        home_score=m.get("home_score"),
        away_score=m.get("away_score"),
        home_penalties=m.get("home_penalty_score"),
        away_penalties=m.get("away_penalty_score"),
        result=_outcome(m, team_id),
    )


def _lineup(raw: dict | None) -> Lineup | None:
    if not raw:
        return None
    players = [
        LineupPlayer(position=p.get("position"), player=player_label(p))
        for p in raw.get("positions") or []
        if p.get("player_id")
    ]
    if not players:
        return None  # a formation with nobody in it is not a lineup
    return Lineup(formation=raw.get("formation_name") or raw.get("formation"), players=players)


def get_match_preview(deps: ToolDeps, match_id: int, *, viewer: Viewer) -> MatchPreviewResult:
    """Kick-off, venue, competition and the match screen's four preview blocks."""
    row, error = _load(deps, match_id, viewer)
    if error:
        return MatchPreviewResult(error=error)
    assert row is not None
    home_id, away_id = row.get("home_team_id"), row.get("away_team_id")
    failed: list[str] = []

    recent_form = common = h2h = None
    if deps.preview is None:
        failed.append("recent form, common opponents and head-to-head")
    else:
        try:
            raw = deps.preview.get_match_preview(
                home_team_id=home_id,
                away_team_id=away_id,
                season_id=row.get("season_id"),
                age_group_id=row.get("age_group_id"),
                recent_count=RECENT_COUNT,
                include_test=viewer.include_test,
                match_type_id=row.get("match_type_id"),
                home_age_group_id=row.get("home_age_group_id"),
                away_age_group_id=row.get("away_age_group_id"),
                raise_on_error=True,
            )
        except Exception:
            logger.warning("match_report: preview read failed", match_id=match_id)
            failed.append("recent form, common opponents and head-to-head")
        else:

            def others(rows: list[dict]) -> list[dict]:
                return [m for m in rows or [] if m.get("id") != match_id]  # never the match itself

            recent_form = RecentForm(
                home=[_past(m, home_id) for m in others(raw.get("home_team_recent"))],
                away=[_past(m, away_id) for m in others(raw.get("away_team_recent"))],
            )
            common = [
                CommonOpponent(
                    opponent_id=o["opponent_id"],
                    opponent=o.get("opponent_name") or "Unknown",
                    home_team_matches=[_past(m, home_id) for m in others(o.get("home_team_matches"))],
                    away_team_matches=[_past(m, away_id) for m in others(o.get("away_team_matches"))],
                )
                for o in raw.get("common_opponents") or []
            ]
            h2h = [_past(m) for m in others(raw.get("head_to_head"))]

    lineups = None
    if deps.lineups is None:
        failed.append("lineups")
    else:
        try:
            lineups = Lineups(
                home=_lineup(deps.lineups.get_lineup(match_id, home_id, raise_on_error=True)),
                away=_lineup(deps.lineups.get_lineup(match_id, away_id, raise_on_error=True)),
            )
        except Exception:
            logger.warning("match_report: lineup read failed", match_id=match_id)
            failed.append("lineups")

    return MatchPreviewResult(
        match=_header(row),
        recent_form=recent_form,
        common_opponents=common,
        head_to_head=h2h,
        lineups=lineups,
        error=ToolError(kind="unavailable", message=f"Could not read {' or '.join(failed)} right now.")
        if failed
        else None,
        meta=ToolMeta(source="mixed"),
    )
