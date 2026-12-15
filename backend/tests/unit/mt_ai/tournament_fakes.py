"""A small MLS NEXT Fest for the tournament tools (SB-2181).

Rows are built the way TournamentDAO.get_tournament_match_rows returns them:
the stored round and group, then ``match_stage`` (the same reading the page
uses) and each side's league. The default world has scores and no goal
events, as almost every Fest match does: scorers are the exception.

U15 at "Fest" (id 9, shootouts score 2-1):
- Showcase · Group 1 (Homegrown): IFA, Achilles, AC River, Albion; 6 matches,
  one not played yet. IFA 2-2 Achilles went to penalties, IFA won 4-3.
- Showcase · Group 2 (Academy): IFA Academy v Rush Academy.
- AD Cup Bracket A: a semi-final and the final.
- Showcase Consolation: one fixture outside any group.
- GA Cup Qualifier: Group A at group stage, then Bracket A's final.
U16 has one Showcase match. Tournament 10 is test content.
"""

from dataclasses import replace
from typing import Any

from mt_ai_fakes import CLUBS, LEAGUES, TEAMS, FakeClubs, FakeLeagues, FakeMatches, FakeSeasons, FakeTeams

from dao.tournament_filters import match_stage
from mt_ai.tools import ToolDeps

U15 = {"id": 3, "name": "U15"}
U16 = {"id": 4, "name": "U16"}

FEST = {
    "id": 9,
    "name": "2026 MLS NEXT Fest",
    "season_id": 7,
    "start_date": "2026-12-02",
    "end_date": "2026-12-13",
    "location": "Phoenix, AZ",
    "age_groups": [U16, U15],
    "match_count": 14,
}
GA_CUP = {
    "id": 1,
    "name": "2026 Generation adidas Cup",
    "season_id": 6,
    "start_date": "2026-03-27",
    "end_date": "2026-04-04",
    "age_groups": [U15],
    "match_count": 0,
}
TEST_CUP = {"id": 10, "name": "TSC Test Cup", "season_id": 7, "start_date": "2026-06-07", "age_groups": [U15]}

HG, AD = "Homegrown", "Academy"
IFA, ACHILLES, RIVER, ALBION = 19, 907, 568, 407
IFA_AD, RUSH_AD = 20, 30
NAMES = {
    IFA: "IFA",
    ACHILLES: "Achilles FC",
    RIVER: "AC River",
    ALBION: "ALBION SC Los Angeles",
    IFA_AD: "IFA Academy",
    RUSH_AD: "Washington Rush Academy",
    40: "Galaxy SC",
    41: "Elmbrook United",
    50: "Sporting AC",
    51: "Cedar Stars Bergen",
}
LEAGUE_OF = {IFA: HG, ACHILLES: HG, RIVER: HG, ALBION: HG, IFA_AD: AD, RUSH_AD: AD, 40: AD, 41: AD, 50: HG}


def row(
    match_id: int,
    day: str,
    home: int,
    away: int,
    hs: int | None,
    as_: int | None,
    *,
    round: str,
    group: str | None,
    age: dict = U15,
    status: str = "completed",
    hp: int | None = None,
    ap: int | None = None,
    kickoff: str | None = None,
) -> dict:
    r: dict[str, Any] = {
        "id": match_id,
        "match_date": day,
        "scheduled_kickoff": kickoff,
        "match_status": status,
        "home_score": hs,
        "away_score": as_,
        "home_penalty_score": hp,
        "away_penalty_score": ap,
        "tournament_group": group,
        "tournament_round": round,
        "tournament_round_order": None,
        "location": "Field 7",
        "age_group": age,
        "home_team": {"id": home, "name": NAMES[home]},
        "away_team": {"id": away, "name": NAMES[away]},
        "home_team_club": {"id": home, "name": NAMES[home].replace(" Academy", "")},
        "away_team_club": {"id": away, "name": NAMES[away].replace(" Academy", "")},
        "tournament_shootout_points": True,
        "home_team_league": LEAGUE_OF.get(home),
        "away_team_league": LEAGUE_OF.get(away),
    }
    r.update(match_stage(r))
    return r


G1 = "Showcase · Group 1"
G2 = "Showcase · Group 2"


def fest_rows() -> list[dict]:
    return [
        row(101, "2026-12-10", IFA, RIVER, 1, 0, round="group_stage", group=G1, kickoff="2026-12-10T15:00:00+00:00"),
        row(102, "2026-12-10", ACHILLES, ALBION, 3, 1, round="group_stage", group=G1),
        row(103, "2026-12-11", ALBION, IFA, 1, 0, round="group_stage", group=G1),
        row(104, "2026-12-11", RIVER, ACHILLES, 2, 2, round="group_stage", group=G1),
        row(105, "2026-12-12", ACHILLES, IFA, 2, 2, round="group_stage", group=G1, hp=3, ap=4),
        row(106, "2026-12-12", RIVER, ALBION, None, None, round="group_stage", group=G1, status="scheduled"),
        row(110, "2026-12-10", IFA_AD, RUSH_AD, 3, 1, round="group_stage", group=G2),
        row(120, "2026-12-10", IFA_AD, 41, 1, 1, round="semifinal", group="AD · Cup Bracket A", hp=5, ap=4),
        row(121, "2026-12-11", IFA_AD, 40, 0, 1, round="final", group="AD · Cup Bracket A"),
        row(130, "2026-12-13", IFA, ALBION, 4, 2, round="consolation", group="Showcase Consolation"),
        row(140, "2026-12-08", 50, 51, 2, 0, round="group_stage", group="GA Cup Qualifier · Group A"),
        row(141, "2026-12-11", 51, 50, 0, 0, round="final", group="GA Cup Qualifier Bracket A"),
        row(150, "2026-12-09", IFA, ACHILLES, 1, 0, round="group_stage", group="Showcase · Group 9", age=U16),
    ]


class FakeTournaments:
    def __init__(self, rows: list[dict] | None = None, fail: bool = False) -> None:
        self.rows = fest_rows() if rows is None else rows
        self.fail = fail
        self.calls: list[tuple] = []

    def get_active_tournaments(self, include_test: bool = False, season_id: int | None = None) -> list[dict]:
        if self.fail:
            raise RuntimeError("db down")
        listed = [FEST, GA_CUP] + ([TEST_CUP] if include_test else [])
        return [dict(t) for t in listed if season_id is None or t["season_id"] == season_id]

    def get_tournament_match_rows(
        self, tournament_id: int, *, age_group_id: int | None = None, include_test: bool = False
    ) -> list[dict]:
        self.calls.append((tournament_id, age_group_id, include_test))
        if tournament_id != FEST["id"]:
            return []
        return [
            dict(r) for r in self.rows if age_group_id is None or (r.get("age_group") or {}).get("id") == age_group_id
        ]


class FakeEvents:
    """Goal events by match. Default: none recorded anywhere, the usual state."""

    def __init__(self, goals: dict[int, list[dict]] | None = None, fail: bool = False) -> None:
        self.goals = goals or {}
        self.fail = fail
        self.asked: list[list[int]] = []

    def get_key_events(self, match_id: int) -> list[dict] | None:
        return self.goals.get(match_id, [])

    def get_goal_events_for_matches(self, match_ids: list[int]) -> dict[int, list[dict]] | None:
        self.asked.append(list(match_ids))
        if self.fail:
            return None
        return {m: self.goals[m] for m in match_ids if m in self.goals}


class FakeRoster:
    def __init__(self, players: dict[int, dict] | None = None) -> None:
        self.players = players or {}

    def get_player_by_id(self, player_id: int) -> dict | None:
        return self.players.get(player_id)


def goal(team_id: int, minute: int, player_id: int | None = None, name: str | None = None, **extra: Any) -> dict:
    return {"team_id": team_id, "match_minute": minute, "player_id": player_id, "player_name": name, **extra}


# IFA 2-2 Achilles (105), live-scored by IFA's manager: IFA's goals named, Achilles' typed as "X".
LIVE_SCORED = {
    105: [
        goal(ACHILLES, 24, name="X"),
        goal(IFA, 6, player_id=604, name="Tomoya Matsuda"),
        goal(IFA, 42, player_id=367, name="Ethan Gold", assist_player_id=604, assist_player_name="Tomoya Matsuda"),
        goal(ACHILLES, 59, name="X"),
    ],
    # One goal of IFA's 4 entered: the rest of the score has no scorer.
    130: [goal(IFA, 21, name="Eddie Lopez", extra_time=0)],
}
ROSTER = {
    604: {"jersey_number": 10, "first_name": "Tomoya", "last_name": "Matsuda"},
    367: {"jersey_number": 7, "first_name": "Ethan", "last_name": "Gold"},
}


def deps(
    tournaments: FakeTournaments | None = None,
    events: FakeEvents | None = None,
    roster: FakeRoster | None = None,
    **kwargs: Any,
) -> ToolDeps:
    base = ToolDeps(
        teams=FakeTeams(TEAMS, {}),
        clubs=FakeClubs(CLUBS),
        leagues=FakeLeagues(LEAGUES),
        matches=FakeMatches(),
        seasons=FakeSeasons(),
    )
    return replace(
        base,
        tournaments=tournaments if tournaments is not None else FakeTournaments(),
        events=events if events is not None else FakeEvents(),
        roster=roster if roster is not None else FakeRoster(ROSTER),
        **kwargs,
    )
