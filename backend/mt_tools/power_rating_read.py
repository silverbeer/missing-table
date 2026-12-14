"""The MT Power Rating as served: one stored run, read for people (SB-1808).

`GET /api/rankings`, `GET /api/rankings/teams/{id}`, the mt-mcp tools
`get_power_rating` / `get_power_rating_team` and `mt rankings` all call the two
gathering functions here, so the web, the CLI and MT AI can never disagree. The
engine (`mt_tools.power_rating`) computed the numbers and the nightly job stored
them; nothing here rates anything.

Two layers, so the reading is testable without a database:

- **Gathering** (`get_power_rating`, `get_power_rating_team`) resolves the league,
  age group and season the way the leaderboards do, then reads the latest run
  through `ToolDeps.power_rating`.
- **Building** (`build_rankings`, `build_team`, `coverage_note`, `weekly_history`,
  `biggest_movers`) are pure functions over the stored rows.

## Views (design "Publication")

- **national**: only when the run is national. Ranked teams by national rank,
  tiers on; a ranked team outside the main island has no rank and is marked
  `comparable_nationally: false`.
- **conference**: ranked teams grouped by conference, each by its conference
  rank. No tiers. The view of every non-national run, whatever was asked for:
  a national request on such a run gets this view, with `publication.reason`.

## Absent is never zero

- `rank_change_7d` / `rating_change_7d` are null when there is no run 7 days
  before the latest one, or the team was not in it. Movement is measured
  against the run users saw a week before the latest run was computed, so it is
  fixed for a run, and the payload can be cached by run id.
- Teams under `MIN_MATCHES` are `unranked`, with the `needed` count, never placed.
- No run yet is an answer (`teams: []` and a `reason`), not an error.

## Pro academies: their own list (SB-2137, SB-2139)

MLS club academies (club `pro_academy`) are rated with everyone, so results
against them count, but the run stores no place for them and they are left out
of the Homegrown list (`coverage.not_listed` counts them). At U16, U17 and U19
they have their own list, `listing="pro_academy"`: the same ratings, ranked
among themselves when served (`pro_academy_rows`): national when the run is
national and they are in its main island, otherwise per conference. Same scale
on both lists. At U15 (only a handful of pro academies in a Homegrown
conference) there is no such list, and a pro academy's own read says so with
`listed: false` and a `reason`. Weekly history carries no places for them: the
run stored none.
"""

from collections import Counter
from collections.abc import Iterable, Mapping
from datetime import UTC, date, datetime, timedelta
from typing import Any, Literal, NamedTuple

import structlog
from pydantic import BaseModel

from mt_ai.tools.deps import ToolDeps
from mt_ai.tools.schemas import ToolError, Viewer
from mt_ai.tools.visibility import DataUnavailableError, TeamIndex, load_team_index
from mt_tools.leaderboards import _age_group, _InvalidArgsError, _leagues, _season
from mt_tools.power_rating import MIN_MATCHES, TIERS, K, tier_for

logger = structlog.get_logger()

MOVEMENT_DAYS = 7
MOVERS = 3
UNAVAILABLE = "The Power Rating is unavailable right now."
CONFERENCES_MEET = "Conferences meet only at Flex and national events."
NOT_LISTED = "Pro academies are rated, so results against them count; their own list is at U16, U17 and U19."

Listing = Literal["homegrown", "pro_academy"]
LISTINGS: tuple[Listing, ...] = ("homegrown", "pro_academy")
# Age groups with a pro academy list (owner, 2026-12-14, SB-2139).
PRO_LIST_AGE_GROUPS = ("U16", "U17", "U19")

View = Literal["national", "conference"]
VIEWS: tuple[View, ...] = ("national", "conference")


# --- result models -----------------------------------------------------------


class RunRef(BaseModel):
    id: int
    computed_at: datetime
    through_date: date | None = None  # the latest rated match; null when nothing was rated
    matches_counted: int
    params_version: str


class MovementRef(BaseModel):
    """The run movement is measured from: the one users saw 7 days before `run`."""

    run_id: int
    computed_at: datetime


class PublicationState(BaseModel):
    national: bool
    reason: str | None = None  # why there is no national list; null when there is


class TierRef(BaseModel):
    key: str
    label: str
    min: int


class RankingsCoverage(BaseModel):
    teams_in_pool: int  # teams with at least one rated match in the run
    ranked: int
    unranked_count: int
    matches_counted: int
    matches_excluded: dict[str, int]
    min_matches: int = MIN_MATCHES
    not_listed: int = 0  # pro academy teams in the run: rated, left out of both lists
    note: str


class RankedTeam(BaseModel):
    rank: int | None  # national rank; null in the conference view and outside the main island
    team_id: int
    team: str
    club_id: int | None = None
    club_logo_url: str | None = None
    rating: int
    # Places moved in this view's rank (national, or conference), up is positive.
    # Null when there was no run a week earlier or the team had no such rank in it.
    rank_change_7d: int | None = None
    rating_change_7d: int | None = None
    w: int
    d: int
    l: int
    mp: int
    conference: str | None = None
    # No League match yet: the division it is registered in, never a place (SB-2148).
    registered_division: str | None = None
    conference_rank: int | None = None
    tier: str | None = None  # national view only
    badges: list[str]
    xconf_mp: int
    pro_academy: bool = False
    comparable_nationally: bool = False


class UnrankedTeam(BaseModel):
    team_id: int
    team: str
    club_id: int | None = None
    club_logo_url: str | None = None
    conference: str | None = None
    registered_division: str | None = None  # SB-2148, as on RankedTeam
    mp: int
    needed: int = MIN_MATCHES


class PowerRatingResult(BaseModel):
    """One age group's Power Rating, from its latest run.

    `teams` [] with `reason` when there is no run or nothing was rated; null with
    `error` when MT could not check.
    """

    league: str
    age_group: str | None = None
    season: str | None = None
    listing: Listing = "homegrown"  # which list: Homegrown teams, or pro academies (SB-2139)
    view: View | None = None  # the view served, which may not be the one asked for
    conference: str | None = None  # the conference filter applied
    conferences: list[str] = []  # every conference in the run: the tabs, and what `conference` accepts
    run: RunRef | None = None
    movement_since: MovementRef | None = None
    publication: PublicationState | None = None
    coverage: RankingsCoverage | None = None
    tiers: list[TierRef] = []
    teams: list[RankedTeam] | None = None
    unranked: list[UnrankedTeam] | None = None
    reason: str | None = None
    error: ToolError | None = None


class HistoryPoint(BaseModel):
    run_id: int
    computed_at: datetime
    through_date: date | None = None
    rating: int
    rank: int | None = None
    conference_rank: int | None = None


class MatchMove(BaseModel):
    """One rated match, from the team's side."""

    match_id: int
    match_date: date | None = None  # null if the match row is gone
    opponent_id: int
    opponent: str
    result: Literal["W", "D", "L"]  # a shoot-out is a draw
    goals_for: int | None = None
    goals_against: int | None = None
    penalties_for: int | None = None
    penalties_against: int | None = None
    expected: float  # the share of the points the team was expected to take
    delta: float
    # SB-2145: where the number comes from.
    competition: str | None = None  # "League", "Flex" or the tournament's name
    rating_before: int | None = None
    rating_after: int | None = None
    opponent_rating: int | None = None  # the opponent's rating going into the match
    doubled: bool = False  # one of the team's first rated matches, worth double


# Why a team's own match moved nothing (SB-2145). Keys are stable; texts are what a reader sees.
UNRATED_REASONS: dict[str, str] = {
    "forfeit": "Forfeit: never rated",
    "no_score": "No score recorded",
    "tournament_not_rated": "Not a rated tournament",
    "match_type_not_rated": "This kind of match is not rated",
    "other_age_group": "Opponent played at another age group",
    "after_update": "Played after the last update",
    "opponent_unrated": "Opponent has no rating in this list",
    "not_rated": "Not rated",
}


class UnratedMatch(BaseModel):
    """One of the team's own matches that moved nothing, and why. Never a 0 change."""

    match_id: int
    match_date: date | None = None
    opponent_id: int
    opponent: str
    result: Literal["W", "D", "L"] | None = None  # null with no score
    goals_for: int | None = None
    goals_against: int | None = None
    penalties_for: int | None = None
    penalties_against: int | None = None
    competition: str | None = None
    reason: str  # a key of UNRATED_REASONS
    reason_text: str


class ScheduleStrength(BaseModel):
    rating: int  # mean opponent rating before each rated match
    rank: int | None = None  # toughest first; null when the team is unranked
    of: int | None = None
    scope: Literal["national", "conference"] | None = None


class PowerRatingTeamResult(BaseModel):
    """One team in the latest run: where it stands and why it moved.

    `in_run` false with `reason` when the team has no rated match in it (or there
    is no run): an answer, not an error.
    """

    league: str
    age_group: str | None = None
    season: str | None = None
    team_id: int
    team: str | None = None
    club_id: int | None = None
    club_logo_url: str | None = None
    pro_academy: bool = False
    listed: bool = True  # false for a pro academy where it has no list (U15): rated, no place
    listing: Listing = "homegrown"  # the list its places are in
    run: RunRef | None = None
    in_run: bool = False
    rating: int | None = None
    rank: int | None = None
    conference: str | None = None
    registered_division: str | None = None  # no League match yet (SB-2148); never a place
    conference_rank: int | None = None
    tier: str | None = None
    badges: list[str] = []
    ranked: bool = False
    needed: int | None = None  # matches still needed to be ranked; null once ranked
    mp: int | None = None
    w: int | None = None
    d: int | None = None
    l: int | None = None
    xconf_mp: int | None = None
    sos: ScheduleStrength | None = None
    biggest_movers: list[MatchMove] | None = None  # largest |delta| first, at most 3
    deltas: list[MatchMove] | None = None  # every rated match, oldest first
    start_rating: int | None = None  # the season's starting rating; start + every delta = rating
    # The team's own matches at this age group that moved nothing (SB-2145); null when unknown.
    unrated: list[UnratedMatch] | None = None
    history: list[HistoryPoint] | None = None  # one point per week: the week's last run
    reason: str | None = None
    error: ToolError | None = None


# --- pure building -------------------------------------------------------------


class TeamInfo(NamedTuple):
    name: str
    club_id: int | None = None
    logo_url: str | None = None
    pro_academy: bool = False
    # (age_group_id, league_id, division name), one per team_mappings row (SB-2148).
    registrations: tuple[tuple[int, int | None, str], ...] = ()


def registered_division(info: TeamInfo | None, age_group_id: int | None, league_id: int | None) -> str | None:
    """The division the team is registered in at this age group and league (SB-2148).

    Shown only when the run gives the team no conference (no League match yet), and
    never as a conference place. Several registrations: the first by name.
    """
    if info is None or age_group_id is None:
        return None
    names = sorted(name for age, league, name in info.registrations if age == age_group_id and league == league_id)
    return names[0] if names else None


def _moment(value: Any) -> datetime:
    moment = value if isinstance(value, datetime) else datetime.fromisoformat(str(value))
    return moment if moment.tzinfo else moment.replace(tzinfo=UTC)


def _plural(n: int, word: str) -> str:
    return f"{n} {word}{'' if n == 1 else 'es' if word.endswith('ch') else 's'}"


def tier_refs() -> list[TierRef]:
    return [TierRef(key=key, label=label, min=int(minimum)) for key, label, minimum in TIERS]


def run_ref(run: Mapping[str, Any]) -> RunRef:
    return RunRef(
        id=run["id"],
        computed_at=run["computed_at"],
        through_date=run.get("through_date"),
        matches_counted=run.get("matches_counted") or 0,
        params_version=run.get("params_version") or "",
    )


def coverage_note(
    teams_in_pool: int,
    ranked: int,
    matches_counted: int,
    league: str,
    age_group: str,
    *,
    national_view: bool,
    not_listed: int = 0,
    listing: Listing = "homegrown",
) -> str:
    """The denominator, in words (root CLAUDE.md rule 3). Counts are of listed teams."""
    who = f"{age_group} pro academy team" if listing == "pro_academy" else f"{league} {age_group} team"
    text = (
        f"MT Power Rating from {_plural(teams_in_pool, who)} in MT, "
        f"rated on {_plural(matches_counted, 'match')}; {ranked} with {MIN_MATCHES} or more matches "
        f"{'is' if ranked == 1 else 'are'} ranked. {CONFERENCES_MEET}"
    )
    if not_listed:
        text += f" {_plural(not_listed, 'pro academy team')} rated but not listed."
    if not national_view:
        text += " Shown as conference lists: not yet comparable nationally."
    return text


def _conference_names(payload: Mapping[str, Any]) -> dict[int, str]:
    names = {str(k): v for k, v in (payload.get("conferences") or {}).items()}
    return {
        r["team_id"]: names[str(r["conference_division_id"])]
        for r in payload.get("ratings") or []
        if r.get("conference_division_id") is not None and str(r["conference_division_id"]) in names
    }


def _pick_conference(wanted: str | None, available: Iterable[str]) -> str | None:
    if wanted is None:
        return None
    options = sorted(set(available))
    found = next((c for c in options if c.casefold() == wanted.strip().casefold()), None)
    if found is None:
        raise _InvalidArgsError(f"conference must be one of {', '.join(options) or '(none in this run)'}.")
    return found


def pro_academy_rows(
    ratings: Iterable[Mapping[str, Any]], pro: set[int] | frozenset[int], *, national: bool
) -> list[dict[str, Any]]:
    """Pro academy rows of a run, with places among pro academies only (SB-2139).

    The run stores no place for them (SB-2137); these are the places they would
    hold in a list of their own, by the engine's rules: a national rank and tier
    when the run is national and the team is in the main island (the island of
    the Homegrown teams the run ranked nationally), a conference rank among ranked
    pro academies of its conference, nothing for one under MIN_MATCHES.
    """
    rows = list(ratings)
    islands = Counter(r.get("island") for r in rows if r.get("rank") is not None and r["team_id"] not in pro)
    main = islands.most_common(1)[0][0] if national and islands else None
    mine = sorted((r for r in rows if r["team_id"] in pro), key=lambda r: (-r["rating"], r["team_id"]))
    ranked = [r for r in mine if r["mp"] >= MIN_MATCHES]
    national_rank = {
        r["team_id"]: i
        for i, r in enumerate((r for r in ranked if main is not None and r.get("island") == main), start=1)
    }
    per_conference: Counter = Counter()
    conference_rank: dict[int, int] = {}
    for r in ranked:
        division = r.get("conference_division_id")
        if division is not None:
            per_conference[division] += 1
            conference_rank[r["team_id"]] = per_conference[division]
    return [
        {
            **r,
            "rank": national_rank.get(r["team_id"]),
            "conference_rank": conference_rank.get(r["team_id"]),
            "tier": tier_for(r["rating"]) if r["team_id"] in national_rank else None,
        }
        for r in mine
    ]


def build_rankings(
    payload: Mapping[str, Any],
    previous: Mapping[str, Any] | None,
    teams: Mapping[int, TeamInfo],
    *,
    league: str,
    age_group: str,
    season: str,
    view: View | None = None,
    conference: str | None = None,
    listing: Listing = "homegrown",
) -> PowerRatingResult:
    """The served lists from a run payload (`PowerRatingDAO.run_payload`) and the run a week before it.

    Teams missing from `teams` (test content, or since deleted) are left out.
    `listing` "pro_academy" serves the pro academies ranked among themselves.
    Raises `_InvalidArgsError` for a conference the run does not have.
    """
    run = payload["run"]
    national_run = bool(run.get("national"))
    pro = {team_id for team_id, info in teams.items() if info.pro_academy}
    if listing == "pro_academy":
        known = [r for r in payload.get("ratings") or [] if r["team_id"] in teams]
        payload = {**payload, "ratings": pro_academy_rows(known, pro, national=national_run)}
        if previous:
            before = previous.get("ratings") or []
            national_before = bool((previous.get("run") or {}).get("national"))
            previous = {**previous, "ratings": pro_academy_rows(before, pro, national=national_before)}
    conferences = _conference_names(payload)
    in_run = [r for r in payload.get("ratings") or [] if r["team_id"] in teams]
    ratings = in_run if listing == "pro_academy" else [r for r in in_run if r["team_id"] not in pro]
    not_listed = len(in_run) - len(ratings)
    # A list is national when its run is, and (pro academies) when any of them is in the main island.
    national_list = national_run and (listing == "homegrown" or any(r.get("rank") is not None for r in ratings))
    served: View = "national" if national_list and view in (None, "national") else "conference"
    # Only conferences with a listed team: a Pathway conference has no Homegrown list of its own.
    listed_conferences = {conferences[r["team_id"]] for r in ratings if r["team_id"] in conferences}
    chosen = _pick_conference(conference, listed_conferences)

    prev_rows = {r["team_id"]: r for r in (previous or {}).get("ratings") or []}
    prev_conferences = _conference_names(previous) if previous else {}

    def change(r: Mapping[str, Any]) -> tuple[int | None, int | None]:
        before = prev_rows.get(r["team_id"])
        if before is None:
            return None, None
        rating_change = round(r["rating"]) - round(before["rating"])
        if served == "national":
            now_rank, then_rank = r.get("rank"), before.get("rank")
        elif conferences.get(r["team_id"]) == prev_conferences.get(r["team_id"]):
            now_rank, then_rank = r.get("conference_rank"), before.get("conference_rank")
        else:
            now_rank = then_rank = None
        rank_change = then_rank - now_rank if now_rank is not None and then_rank is not None else None
        return rank_change, rating_change

    ranked_rows, unranked_rows = [], []
    for r in ratings:
        info = teams[r["team_id"]]
        conf = conferences.get(r["team_id"])
        if chosen is not None and conf != chosen:
            continue
        registered = None if conf else registered_division(info, run.get("age_group_id"), run.get("league_id"))
        if r["mp"] < MIN_MATCHES:
            unranked_rows.append(
                UnrankedTeam(
                    team_id=r["team_id"],
                    team=info.name,
                    club_id=info.club_id,
                    club_logo_url=info.logo_url,
                    conference=conf,
                    registered_division=registered,
                    mp=r["mp"],
                )
            )
            continue
        rank_change, rating_change = change(r)
        ranked_rows.append(
            RankedTeam(
                rank=r.get("rank") if served == "national" else None,
                team_id=r["team_id"],
                team=info.name,
                club_id=info.club_id,
                club_logo_url=info.logo_url,
                rating=round(r["rating"]),
                rank_change_7d=rank_change,
                rating_change_7d=rating_change,
                w=r["w"],
                d=r["d"],
                l=r["l"],
                mp=r["mp"],
                conference=conf,
                registered_division=registered,
                conference_rank=r.get("conference_rank"),
                tier=r.get("tier") if served == "national" else None,
                badges=list(r.get("badges") or []),
                xconf_mp=r.get("xconf_mp") or 0,
                pro_academy=info.pro_academy,
                comparable_nationally=national_list and r.get("rank") is not None,
            )
        )

    if served == "national":
        ranked_rows.sort(key=lambda t: (t.rank is None, t.rank or 0, -t.rating, t.team_id))
    else:
        ranked_rows.sort(
            key=lambda t: (
                t.conference is None,
                (t.conference or "").casefold(),
                t.conference_rank is None,
                t.conference_rank or 0,
                -t.rating,
                t.team_id,
            )
        )
    unranked_rows.sort(key=lambda t: (-t.mp, t.team.casefold(), t.team_id))

    in_pool = len(ratings)
    ranked_count = sum(1 for r in ratings if r["mp"] >= MIN_MATCHES)
    matches_counted = run.get("matches_counted") or 0
    previous_run = (previous or {}).get("run")
    return PowerRatingResult(
        league=league,
        age_group=age_group,
        season=season,
        listing=listing,
        view=served,
        conference=chosen,
        conferences=sorted(listed_conferences, key=str.casefold),
        run=run_ref(run),
        movement_since=MovementRef(run_id=previous_run["id"], computed_at=previous_run["computed_at"])
        if previous_run
        else None,
        publication=PublicationState(
            national=national_list,
            reason=run.get("publication_reason")
            or (None if national_list else "No pro academy is in the connected group of a national list."),
        ),
        coverage=RankingsCoverage(
            teams_in_pool=in_pool,
            ranked=ranked_count,
            unranked_count=in_pool - ranked_count,
            matches_counted=matches_counted,
            matches_excluded=dict(run.get("matches_excluded") or {}),
            not_listed=not_listed,
            note=coverage_note(
                in_pool,
                ranked_count,
                matches_counted,
                league,
                age_group,
                national_view=served == "national",
                not_listed=not_listed,
                listing=listing,
            ),
        ),
        tiers=tier_refs() if served == "national" else [],
        teams=ranked_rows,
        unranked=unranked_rows,
        reason=None
        if ratings or (in_run and listing == "homegrown")
        else _no_rated(league, age_group, season, listing),
    )


def _no_rated(league: str, age_group: str, season: str, listing: Listing) -> str:
    who = f"{age_group} pro academy" if listing == "pro_academy" else f"{age_group} {league}"
    return f"No rated matches at {who} in {season} yet."


def no_run(league: str, age_group: str, season: str) -> PowerRatingResult:
    reason = f"No Power Rating has been computed for {league} {age_group} in {season} yet."
    return PowerRatingResult(
        league=league,
        age_group=age_group,
        season=season,
        publication=PublicationState(national=False, reason=reason),
        teams=[],
        unranked=[],
        reason=reason,
    )


def weekly_history(runs: Iterable[Mapping[str, Any]], ratings: Iterable[Mapping[str, Any]]) -> list[HistoryPoint]:
    """One point per ISO week, the week's last run, oldest first. A run without the team adds no point."""
    by_run = {r["run_id"]: r for r in ratings}
    last_of_week: dict[tuple[int, int], Mapping[str, Any]] = {}
    for run in sorted(runs, key=lambda r: (_moment(r["computed_at"]), r["id"])):
        if run["id"] in by_run:
            year, week, _ = _moment(run["computed_at"]).isocalendar()
            last_of_week[(year, week)] = run
    points = []
    for _, run in sorted(last_of_week.items()):
        r = by_run[run["id"]]
        points.append(
            HistoryPoint(
                run_id=run["id"],
                computed_at=run["computed_at"],
                through_date=run.get("through_date"),
                rating=round(r["rating"]),
                rank=r.get("rank"),
                conference_rank=r.get("conference_rank"),
            )
        )
    return points


def match_moves(
    deltas: Iterable[Mapping[str, Any]], matches: Mapping[int, Mapping[str, Any]], teams: Mapping[int, TeamInfo]
) -> list[MatchMove]:
    """Every rated match from the team's side, oldest first."""
    out = []
    for d in deltas:
        m = matches.get(d["match_id"]) or {}
        home = m.get("home_team_id") == d["team_id"]
        own, other = ("home", "away") if home else ("away", "home")
        result = d["result"]
        opponent = teams.get(d["opponent_id"])
        before = d.get("rating_before")
        out.append(
            MatchMove(
                match_id=d["match_id"],
                match_date=m.get("match_date"),
                opponent_id=d["opponent_id"],
                opponent=opponent.name if opponent else str(d["opponent_id"]),
                result="W" if result == 1 else "D" if result == 0.5 else "L",
                goals_for=m.get(f"{own}_score") if m else None,
                goals_against=m.get(f"{other}_score") if m else None,
                penalties_for=m.get(f"{own}_penalty_score") if m else None,
                penalties_against=m.get(f"{other}_penalty_score") if m else None,
                expected=round(d["expected"], 3),
                delta=round(d["delta"], 1),
                competition=competition_label(m),
                rating_before=round(before) if before is not None else None,
                rating_after=round(before + d["delta"]) if before is not None else None,
                opponent_rating=round(d["opponent_before"]) if d.get("opponent_before") is not None else None,
                doubled=(d.get("k") or 0) > K,
            )
        )
    out.sort(key=lambda x: (x.match_date is None, x.match_date or date.min, x.match_id))
    return out


def competition_label(match: Mapping[str, Any]) -> str | None:
    """ "League", "Flex" or the tournament's name, from a match row with its joins."""
    if not match:
        return None
    tournament = match.get("tournament") or {}
    if match.get("tournament_id") and tournament.get("name"):
        return tournament["name"]
    return (match.get("match_type") or {}).get("name")


def _side_age(row: Mapping[str, Any], side: str) -> Any:
    return row.get(f"{side}_age_group_id") or row.get("age_group_id")


def unrated_matches(
    rows: Iterable[Mapping[str, Any]],
    *,
    team_id: int,
    age_group_id: int,
    rated_match_ids: Iterable[int],
    rated_team_ids: Iterable[int],
    rated_tournament_ids: Iterable[int],
    through_date: str | None,
    teams: Mapping[int, TeamInfo],
) -> list[UnratedMatch]:
    """The team's own played matches at this age group that the run did not rate, each with why.

    `rows`: the team's completed and forfeit matches in the season (any age
    group, any competition). A row at another age group belongs to that age
    group's list and is left out here.
    """
    rated = set(rated_match_ids)
    in_list = set(rated_team_ids)
    tournaments = set(rated_tournament_ids)
    out = []
    for row in rows:
        if row["id"] in rated:
            continue
        home = row.get("home_team_id") == team_id
        own, other = ("home", "away") if home else ("away", "home")
        if _side_age(row, own) != age_group_id:
            continue
        gf, ga = row.get(f"{own}_score"), row.get(f"{other}_score")
        opponent_id = row.get(f"{other}_team_id")
        day = str(row.get("match_date") or "")[:10] or None
        mtype = (row.get("match_type") or {}).get("name")
        if row.get("match_status") == "forfeit":
            reason = "forfeit"
        elif gf is None or ga is None:
            reason = "no_score"
        elif row.get("tournament_id") and row["tournament_id"] not in tournaments:
            reason = "tournament_not_rated"
        elif not row.get("tournament_id") and mtype not in ("League", "Flex"):
            reason = "match_type_not_rated"
        elif _side_age(row, other) != age_group_id:
            reason = "other_age_group"
        elif through_date and day and day > str(through_date)[:10]:
            reason = "after_update"
        elif opponent_id not in in_list:
            reason = "opponent_unrated"
        else:
            reason = "not_rated"
        pf, pa = row.get(f"{own}_penalty_score"), row.get(f"{other}_penalty_score")
        result = None
        if gf is not None and ga is not None:
            result = "D" if gf == ga else "W" if gf > ga else "L"
        opponent = teams.get(opponent_id)
        text = UNRATED_REASONS[reason]
        if reason == "match_type_not_rated" and mtype:
            text = f"{mtype} matches are not rated"
        out.append(
            UnratedMatch(
                match_id=row["id"],
                match_date=day,
                opponent_id=opponent_id,
                opponent=opponent.name if opponent else str(opponent_id),
                result=result,
                goals_for=gf,
                goals_against=ga,
                penalties_for=pf,
                penalties_against=pa,
                competition=competition_label(row),
                reason=reason,
                reason_text=text,
            )
        )
    out.sort(key=lambda x: (x.match_date is None, x.match_date or date.min, x.match_id))
    return out


def biggest_movers(moves: Iterable[MatchMove], n: int = MOVERS) -> list[MatchMove]:
    return sorted(moves, key=lambda x: (-abs(x.delta), x.match_id))[:n]


def schedule_strength(row: Mapping[str, Any], payload: Mapping[str, Any]) -> ScheduleStrength | None:
    """The team's SOS, ranked toughest first among the teams it can be compared with.

    National run and nationally ranked: among nationally ranked teams. Otherwise
    among ranked teams of its conference: islands are not on one scale.
    """
    if row.get("sos") is None:
        return None
    rating = round(row["sos"])
    if row["mp"] < MIN_MATCHES:
        return ScheduleStrength(rating=rating)
    ratings = [r for r in payload.get("ratings") or [] if r["mp"] >= MIN_MATCHES and r.get("sos") is not None]
    if payload["run"].get("national") and row.get("rank") is not None:
        scope: Literal["national", "conference"] = "national"
        peers = [r for r in ratings if r.get("rank") is not None]
    else:
        division = row.get("conference_division_id")
        if division is None:
            return ScheduleStrength(rating=rating)
        scope = "conference"
        peers = [r for r in ratings if r.get("conference_division_id") == division]
    toughest = sorted(peers, key=lambda r: (-r["sos"], r["team_id"]))
    rank = next(i for i, r in enumerate(toughest, start=1) if r["team_id"] == row["team_id"])
    return ScheduleStrength(rating=rating, rank=rank, of=len(peers), scope=scope)


def build_team(
    team_id: int,
    payload: Mapping[str, Any],
    runs: Iterable[Mapping[str, Any]],
    history_ratings: Iterable[Mapping[str, Any]],
    deltas: Iterable[Mapping[str, Any]],
    matches: Iterable[Mapping[str, Any]],
    teams: Mapping[int, TeamInfo],
    *,
    league: str,
    age_group: str,
    season: str,
    unrated: list[UnratedMatch] | None = None,
) -> PowerRatingTeamResult:
    info = teams.get(team_id) or TeamInfo(name=str(team_id))
    base = {
        "league": league,
        "age_group": age_group,
        "season": season,
        "team_id": team_id,
        "team": info.name,
        "club_id": info.club_id,
        "club_logo_url": info.logo_url,
        "pro_academy": info.pro_academy,
        "listed": not info.pro_academy or age_group in PRO_LIST_AGE_GROUPS,
        "listing": "pro_academy" if info.pro_academy else "homegrown",
        "run": run_ref(payload["run"]),
    }
    row = next((r for r in payload.get("ratings") or [] if r["team_id"] == team_id), None)
    if row is None:
        return PowerRatingTeamResult(
            **base,
            in_run=False,
            reason=f"{info.name} has no rated match at {age_group} {league} in {season}.",
        )
    moves = match_moves(deltas, {m["id"]: m for m in matches}, teams)
    conference = _conference_names(payload).get(team_id)
    ranked = row["mp"] >= MIN_MATCHES
    listed = base["listed"]
    if info.pro_academy and listed:
        # Its places among pro academies (SB-2139), and its schedule ranked among them too.
        pro = {t for t, i in teams.items() if i.pro_academy}
        payload = {
            **payload,
            "ratings": pro_academy_rows(
                payload.get("ratings") or [], pro, national=bool(payload["run"].get("national"))
            ),
        }
        row = next(r for r in payload["ratings"] if r["team_id"] == team_id)
    return PowerRatingTeamResult(
        **base,
        in_run=True,
        rating=round(row["rating"]),
        # A run stored before SB-2137 may hold a Homegrown place for a pro academy: never serve it.
        rank=row.get("rank") if listed else None,
        conference=conference,
        registered_division=None
        if conference
        else registered_division(info, payload["run"].get("age_group_id"), payload["run"].get("league_id")),
        conference_rank=row.get("conference_rank") if listed else None,
        tier=row.get("tier") if listed else None,
        reason=None if listed else NOT_LISTED,
        badges=list(row.get("badges") or []),
        ranked=ranked,
        needed=None if ranked else MIN_MATCHES - row["mp"],
        mp=row["mp"],
        w=row["w"],
        d=row["d"],
        l=row["l"],
        xconf_mp=row.get("xconf_mp") or 0,
        sos=schedule_strength(row, payload),
        biggest_movers=biggest_movers(moves),
        deltas=moves,
        start_rating=moves[0].rating_before if moves else None,
        unrated=unrated,
        history=weekly_history(runs, history_ratings),
    )


# --- gathering -----------------------------------------------------------------


def _registrations(team: Mapping[str, Any]) -> tuple[tuple[int, int | None, str], ...]:
    out = []
    for mapping in team.get("team_mappings") or []:
        age = (mapping.get("age_groups") or {}).get("id") or mapping.get("age_group_id")
        division = mapping.get("divisions") or {}
        if age is not None and division.get("name"):
            out.append((age, division.get("league_id"), division["name"]))
    return tuple(out)


def _team_info(index: TeamIndex) -> dict[int, TeamInfo]:
    out = {}
    for team_id, team in index.teams.items():
        club = index.clubs.get(team.get("club_id") or 0) or {}
        out[team_id] = TeamInfo(
            name=str(team.get("name") or team_id),
            club_id=team.get("club_id"),
            logo_url=club.get("logo_url") or None,
            pro_academy=bool(club.get("pro_academy")),
            registrations=_registrations(team),
        )
    return out


class _Scope(NamedTuple):
    league_id: int
    league: str
    age_group_id: int
    age_group: str
    season_id: int
    season: str
    index: TeamIndex


def _scope(deps: ToolDeps, league: str, age_group: str, season: str | None, today: date) -> _Scope:
    season_ref = _season(deps, season, today)
    index = load_team_index(deps, Viewer(include_test=False))
    league_row, _, _ = _leagues(index, league)
    age = _age_group(index, age_group)
    name = str(league_row.get("name"))
    return _Scope(league_row["id"], name, age.id, age.name, season_ref.id, season_ref.name, index)


def _payload(store, run_id: int) -> dict:
    payload = store.run_payload(run_id)
    if payload is None:
        raise DataUnavailableError(f"run {run_id} vanished")
    return payload


def get_power_rating(
    deps: ToolDeps,
    age_group: str,
    league: str = "Homegrown",
    season: str | None = None,
    *,
    view: str | None = None,
    conference: str | None = None,
    listing: str = "homegrown",
    today: date | None = None,
) -> PowerRatingResult:
    """The latest Power Rating run for `league` at `age_group`, as national or conference lists.

    `season` is a season name ("2026-2027"); default the current season. `view`
    "national" is served only when the run is national. `listing` "pro_academy"
    is the pro academies' own list, at U16, U17 and U19 only.
    """

    def fail(kind: Literal["unavailable", "invalid_args"], message: str) -> PowerRatingResult:
        return PowerRatingResult(league=league, error=ToolError(kind=kind, message=message))

    if view is not None and view not in VIEWS:
        return fail("invalid_args", f"view must be one of {', '.join(VIEWS)}.")
    if listing not in LISTINGS:
        return fail("invalid_args", f"listing must be one of {', '.join(LISTINGS)}.")
    store = deps.power_rating
    try:
        if store is None:
            raise DataUnavailableError("no power rating source")
        s = _scope(deps, league, age_group, season, today or date.today())
        if listing == "pro_academy" and s.age_group not in PRO_LIST_AGE_GROUPS:
            reason = f"The pro academy list is at {', '.join(PRO_LIST_AGE_GROUPS)}; {s.age_group} has none."
            return PowerRatingResult(
                league=s.league, age_group=s.age_group, season=s.season, listing="pro_academy",
                teams=[], unranked=[], reason=reason,
            )  # fmt: skip
        latest = store.latest_run(s.season_id, s.age_group_id, s.league_id)
        if latest is None:
            return no_run(s.league, s.age_group, s.season).model_copy(update={"listing": listing})
        payload = _payload(store, latest["id"])
        since = _moment(latest["computed_at"]) - timedelta(days=MOVEMENT_DAYS)
        previous_run = store.run_as_of(s.season_id, s.age_group_id, s.league_id, since)
        previous = _payload(store, previous_run["id"]) if previous_run else None
        result = build_rankings(
            payload,
            previous,
            _team_info(s.index),
            league=s.league,
            age_group=s.age_group,
            season=s.season,
            view=view,  # type: ignore[arg-type]
            conference=conference,
            listing=listing,  # type: ignore[arg-type]
        )
    except _InvalidArgsError as exc:
        return fail("invalid_args", str(exc))
    except DataUnavailableError as exc:
        logger.warning("power_rating_unavailable", error=str(exc))
        return fail("unavailable", UNAVAILABLE)
    except Exception:
        logger.exception("get_power_rating failed")
        return fail("unavailable", UNAVAILABLE)
    logger.info(
        "power_rating_served",
        league=result.league,
        age_group=result.age_group,
        run_id=result.run.id if result.run else None,
        listing=result.listing,
        view=result.view,
        teams=len(result.teams or []),
    )
    return result


def _unrated(store, s: _Scope, team_id: int, latest, payload, deltas, teams) -> list[UnratedMatch] | None:
    """The team's unrated matches, or None when they could not be read: unknown, never "none"."""
    try:
        rows = store.team_season_matches(s.season_id, team_id)
        tournaments = store.rated_tournament_ids()
    except Exception as exc:
        logger.warning("power_rating_unrated_unavailable", team_id=team_id, error=str(exc))
        return None
    return unrated_matches(
        rows,
        team_id=team_id,
        age_group_id=s.age_group_id,
        rated_match_ids=[d["match_id"] for d in deltas],
        rated_team_ids=[r["team_id"] for r in payload.get("ratings") or []],
        rated_tournament_ids=tournaments,
        through_date=latest.get("through_date"),
        teams=teams,
    )


def get_power_rating_team(
    deps: ToolDeps,
    team_id: int,
    age_group: str,
    league: str = "Homegrown",
    season: str | None = None,
    *,
    today: date | None = None,
) -> PowerRatingTeamResult:
    """One team in the latest run: rating, ranks, SOS, its biggest movers and its weekly history."""

    def fail(kind: Literal["unavailable", "invalid_args"], message: str) -> PowerRatingTeamResult:
        return PowerRatingTeamResult(league=league, team_id=team_id, error=ToolError(kind=kind, message=message))

    store = deps.power_rating
    try:
        if store is None:
            raise DataUnavailableError("no power rating source")
        s = _scope(deps, league, age_group, season, today or date.today())
        teams = _team_info(s.index)
        if team_id not in teams:
            raise _InvalidArgsError(f"No team with id {team_id}.")
        latest = store.latest_run(s.season_id, s.age_group_id, s.league_id)
        if latest is None:
            info = teams[team_id]
            return PowerRatingTeamResult(
                league=s.league,
                age_group=s.age_group,
                season=s.season,
                team_id=team_id,
                team=info.name,
                club_id=info.club_id,
                club_logo_url=info.logo_url,
                pro_academy=info.pro_academy,
                reason=no_run(s.league, s.age_group, s.season).reason,
            )
        payload = _payload(store, latest["id"])
        in_run = any(r["team_id"] == team_id for r in payload.get("ratings") or [])
        runs = history = deltas = matches = []
        unrated = None
        if in_run:
            runs = store.runs(s.season_id, s.age_group_id, s.league_id)
            history = store.team_ratings(team_id, [r["id"] for r in runs])
            deltas = store.team_deltas(latest["id"], team_id)
            matches = store.matches_by_ids(d["match_id"] for d in deltas)
            unrated = _unrated(store, s, team_id, latest, payload, deltas, teams)
        return build_team(
            team_id,
            payload,
            runs,
            history,
            deltas,
            matches,
            teams,
            league=s.league,
            age_group=s.age_group,
            season=s.season,
            unrated=unrated,
        )
    except _InvalidArgsError as exc:
        return fail("invalid_args", str(exc))
    except DataUnavailableError as exc:
        logger.warning("power_rating_team_unavailable", error=str(exc))
        return fail("unavailable", UNAVAILABLE)
    except Exception:
        logger.exception("get_power_rating_team failed")
        return fail("unavailable", UNAVAILABLE)
