"""League, team and stage filters and the team search, against a real database (SB-1870).

A match shows under a league when either team is placed — by a
``team_mappings`` row at that side's age group — in any of the league's
conferences. This seeds one small tournament of scraped fixtures — no scores,
no rosters — whose teams cover each placement state:

    T1  Homegrown conference        T3  no team_mappings row at all
    T2  Academy conference          T4  no team_mappings row, odd name "100%_Odd"

    m1  day 1  T1 v T3  showcase
    m2  day 1  T3 v T4  showcase
    m3  day 2  T4 v T2  no round yet
    m4  day 2  T3 v T4  no round yet
    m5  day 3  T1 v T2  group_stage, "GA Cup Qualifier · Pathway"
    m6  day 3  T3 v T4  group_stage, "Showcase · Group 1"  (the SB-1873 re-send)
    m7  day 3  T3 v T4  group_stage, "HD · A"  (a division side: plain group stage)
    m8  day 3  T3 v T4  round_of_16, "GA Cup Qualifier Bracket A"  (SB-1875: same stage as m5)
    m9  day 3  T3 v T4  round_of_16, "AD · Cup Bracket A"  (SB-1875: the AD Cup)
    m10 day 3  T3 v T4  placement_final, "HD · Group Play"  (SB-1749 legacy side label)
    m11 day 3  T3 v T4  group_stage, "Pool A"  (an un-namespaced pool)

The divisions, clubs and teams are created here, so the test owns every count
it asserts. The cache is bypassed: a live dev backend shares the local Redis.

Requires local Supabase. Skips cleanly if unreachable or not local.
"""

from __future__ import annotations

import os
import uuid
from unittest.mock import MagicMock, patch

import pytest

pytestmark = [pytest.mark.integration, pytest.mark.backend, pytest.mark.database]

DAY_1 = "2020-03-01"
DAY_2 = "2020-03-02"
DAY_3 = "2020-03-03"


def _admin_client():
    from supabase import create_client

    url = os.getenv("SUPABASE_URL", "http://127.0.0.1:55321")
    if not ("127.0.0.1" in url or "localhost" in url):
        pytest.skip(f"Refusing to run destructive test against non-local Supabase: {url}")
    key = os.getenv("SUPABASE_SERVICE_KEY") or os.getenv("SUPABASE_SERVICE_ROLE_KEY")
    if not key:
        pytest.skip("SUPABASE_SERVICE_KEY not set - cannot run tournament league test")
    return create_client(url, key)


def _first_ids(admin, table: str, n: int = 1) -> list[int]:
    rows = admin.table(table).select("id").order("id").limit(n).execute().data
    if len(rows) < n:
        pytest.skip(f"Need {n} reference rows in {table}; seed the local DB first")
    return [r["id"] for r in rows]


def _league_id(admin, name: str) -> int:
    rows = admin.table("leagues").select("id").eq("name", name).eq("is_test", False).limit(1).execute().data
    if not rows:
        pytest.skip(f"No {name} league in the local DB; seed it first")
    return rows[0]["id"]


@pytest.fixture(autouse=True)
def no_cache():
    with patch("dao.base_dao.cache_get", return_value=None), patch("dao.base_dao.cache_set"):
        yield


@pytest.fixture(scope="module")
def fest():
    admin = _admin_client()
    try:
        admin.table("tournaments").select("id").limit(1).execute()
    except Exception:  # pragma: no cover - infra guard
        pytest.skip("Local Supabase not reachable")

    season_id = _first_ids(admin, "seasons")[0]
    match_type_id = _first_ids(admin, "match_types")[0]
    age = _first_ids(admin, "age_groups")[0]
    leagues = {name: _league_id(admin, name) for name in ("Homegrown", "Academy")}
    tag = uuid.uuid4().hex[:8]

    division_ids: dict[str, int] = {}
    club_ids: list[int] = []
    team_ids: list[int] = []
    tournament_id = None
    try:
        for key, league in (("hg", "Homegrown"), ("ad", "Academy")):
            division_ids[key] = (
                admin.table("divisions")
                .insert({"name": f"ZZ Lg Conf {key} {tag}", "league_id": leagues[league]})
                .execute()
                .data[0]["id"]
            )
        for name in (f"ZZ Lg Club {tag}", f"ZZ Riverside Crest {tag}"):
            club_ids.append(admin.table("clubs").insert({"name": name}).execute().data[0]["id"])
        names = [
            (f"ZZ Lg Team 1 {tag}", club_ids[1]),
            (f"ZZ Lg Team 2 {tag}", club_ids[0]),
            (f"ZZ Lg Team 3 {tag}", club_ids[0]),
            (f"ZZ 100%_Odd {tag}", None),
        ]
        for name, club_id in names:
            team_ids.append(admin.table("teams").insert({"name": name, "club_id": club_id}).execute().data[0]["id"])
        t1, t2, t3, t4 = team_ids
        admin.table("team_mappings").insert(
            [
                {"team_id": t1, "age_group_id": age, "division_id": division_ids["hg"]},
                {"team_id": t2, "age_group_id": age, "division_id": division_ids["ad"]},
            ]
        ).execute()

        tournament_id = (
            admin.table("tournaments")
            .insert(
                {
                    "name": f"ZZ Lg Fest {tag}",
                    "start_date": DAY_1,
                    "season_id": season_id,
                    "is_active": True,
                    "is_test": False,
                }
            )
            .execute()
            .data[0]["id"]
        )

        def match(day, home, away, round_key, group=None):
            return {
                "match_date": day,
                "home_team_id": home,
                "away_team_id": away,
                "season_id": season_id,
                "age_group_id": age,
                "match_type_id": match_type_id,
                "tournament_id": tournament_id,
                "tournament_round": round_key,
                "tournament_group": group,
                "match_status": "scheduled",
            }

        match_ids = [
            r["id"]
            for r in admin.table("matches")
            .insert(
                [
                    match(DAY_1, t1, t3, "showcase", "Fest - Showcase"),
                    match(DAY_1, t3, t4, "showcase", "Fest - Showcase"),
                    match(DAY_2, t4, t2, None),
                    match(DAY_2, t3, t4, None),
                    match(DAY_3, t1, t2, "group_stage", "GA Cup Qualifier · Pathway"),
                    match(DAY_3, t3, t4, "group_stage", "Showcase · Group 1"),
                    match(DAY_3, t3, t4, "group_stage", "HD · A"),
                    match(DAY_3, t3, t4, "round_of_16", "GA Cup Qualifier Bracket A"),
                    match(DAY_3, t3, t4, "round_of_16", "AD · Cup Bracket A"),
                    match(DAY_3, t3, t4, "placement_final", "HD · Group Play"),
                    match(DAY_3, t3, t4, "group_stage", "Pool A"),
                ]
            )
            .execute()
            .data
        ]

        from dao.tournament_dao import TournamentDAO

        dao = TournamentDAO.__new__(TournamentDAO)
        dao.connection_holder = MagicMock()
        dao.client = admin
        yield {
            "dao": dao,
            "tid": tournament_id,
            "age": age,
            "div": division_ids,
            "teams": team_ids,
            "matches": match_ids,
            "tag": tag,
        }
    finally:
        steps = []
        if tournament_id is not None:
            steps.append(("matches", "tournament_id", tournament_id))
            steps.append(("tournaments", "id", tournament_id))
        steps.extend(("team_mappings", "team_id", tid) for tid in team_ids)
        steps.extend(("teams", "id", tid) for tid in team_ids)
        steps.extend(("clubs", "id", cid) for cid in club_ids)
        steps.extend(("divisions", "id", did) for did in division_ids.values())
        failures = []
        for table, column, value in steps:
            try:
                admin.table(table).delete().eq(column, value).execute()
            except Exception as exc:
                failures.append(f"{table}.{column}={value}: {exc!r}")
        if failures:
            raise RuntimeError("league fixture cleanup left rows behind: " + "; ".join(failures))


def _ids(fest, **filters):
    page = fest["dao"].get_tournament_matches(fest["tid"], limit=200, **filters)
    assert page["total"] == len(page["matches"])
    return [m["id"] for m in page["matches"]]


def _m(fest, *numbers):
    return [fest["matches"][n - 1] for n in numbers]


def test_either_team_in_the_league(fest):
    assert _ids(fest, league="Homegrown") == _m(fest, 1, 5)
    assert _ids(fest, league="Academy") == _m(fest, 3, 5)


def test_a_team_in_no_league_shows_only_without_a_league(fest):
    # m2, m4 and m6-m11 are T3 v T4, neither placed anywhere.
    assert _ids(fest) == _m(fest, 1, 2, 3, 4, 5, 6, 7, 8, 9, 10, 11)
    for league in ("Homegrown", "Academy"):
        assert not set(_m(fest, 2, 4, 6, 7, 8, 9, 10, 11)) & set(_ids(fest, league=league))


def test_league_and_day_combine(fest):
    assert _ids(fest, league="Academy", on_date=DAY_2) == _m(fest, 3)
    assert _ids(fest, league="Homegrown", on_date=DAY_2) == []


def test_a_conference_of_the_other_league_is_zero(fest):
    assert _ids(fest, league="Academy", conference_id=fest["div"]["hg"]) == []
    assert _ids(fest, league="Homegrown", conference_id=fest["div"]["hg"]) == _m(fest, 1, 5)


def test_team_across_days(fest):
    t3 = fest["teams"][2]
    page = fest["dao"].get_tournament_matches(fest["tid"], team_id=t3, limit=200)
    assert [m["id"] for m in page["matches"]] == _m(fest, 1, 2, 4, 6, 7, 8, 9, 10, 11)
    assert {m["match_date"] for m in page["matches"]} == {DAY_1, DAY_2, DAY_3}
    assert _ids(fest, team_id=t3, on_date=DAY_1) == _m(fest, 1, 2)
    assert _ids(fest, team_id=t3, age_group_id=fest["age"]) == _m(fest, 1, 2, 4, 6, 7, 8, 9, 10, 11)


def test_team_and_league_combine(fest):
    t3 = fest["teams"][2]
    # T3 is in no league; its matches show under Homegrown only when the opponent is.
    assert _ids(fest, team_id=t3, league="Homegrown") == _m(fest, 1)


def test_team_and_conference_intersect(fest):
    # Two or= filters (team, conference) must be ANDed by PostgREST, not ORed.
    t1, _, t3, _ = fest["teams"]
    hg, ad = fest["div"]["hg"], fest["div"]["ad"]
    assert _ids(fest, team_id=t3, conference_id=hg) == _m(fest, 1)
    assert _ids(fest, team_id=t3, conference_id=ad) == []
    assert _ids(fest, team_id=t1, conference_id=hg) == _m(fest, 1, 5)
    assert _ids(fest, team_id=t1, conference_id=ad) == _m(fest, 5)


def test_stage_filter(fest):
    # Legacy showcase rounds and the re-sent "Showcase · Group N" are one stage.
    assert _ids(fest, stage="showcase") == _m(fest, 1, 2, 6)
    # SB-1875: the stage is the competition on every round.
    assert _ids(fest, stage="ga_cup_qualifier") == _m(fest, 5, 8)
    assert _ids(fest, stage="ad_cup") == _m(fest, 9)
    assert _ids(fest, stage="round_of_16") == []
    # Review: pools of any shape stay in the group stage, a legacy side label
    # in its round.
    assert _ids(fest, stage="group_stage") == _m(fest, 7, 11)
    assert _ids(fest, stage="placement_final") == _m(fest, 10)
    # A bracket is picked with its round, and agrees with its stage.
    assert _ids(fest, stage="ga_cup_qualifier", group="GA Cup Qualifier Bracket A", round="round_of_16") == _m(fest, 8)
    assert _ids(fest, stage="ad_cup", group="GA Cup Qualifier Bracket A", round="round_of_16") == []
    # The stage or= is ANDed with the team or=.
    assert _ids(fest, stage="showcase", team_id=fest["teams"][2]) == _m(fest, 1, 2, 6)
    assert _ids(fest, stage="showcase", league="Homegrown") == _m(fest, 1)
    # Every row says the stage its chip filters on (SB-1873).
    page = fest["dao"].get_tournament_matches(fest["tid"], limit=200)
    stages = {m["id"]: (m["stage_key"], m["stage_label"]) for m in page["matches"]}
    assert stages[_m(fest, 6)[0]] == ("showcase", "Showcase")
    assert stages[_m(fest, 5)[0]] == ("ga_cup_qualifier", "GA Cup Qualifier")
    assert stages[_m(fest, 7)[0]] == ("group_stage", "Group Stage")
    assert stages[_m(fest, 8)[0]] == ("ga_cup_qualifier", "GA Cup Qualifier")
    assert stages[_m(fest, 9)[0]] == ("ad_cup", "AD Cup")
    assert stages[_m(fest, 3)[0]] == (None, None)
    # Past the last page the head count uses the same stage filter.
    past = fest["dao"].get_tournament_matches(fest["tid"], stage="showcase", limit=1, offset=50)
    assert (past["matches"], past["total"]) == ([], 3)
    assert _ids(fest, stage="none") == _m(fest, 3, 4)
    assert _ids(fest, stage="none", league="Academy") == _m(fest, 3)
    assert _ids(fest, stage="final") == []


def test_stages_and_unstaged_count(fest):
    out = fest["dao"].get_tournament_filters(fest["tid"], age_group_id=fest["age"])
    assert out["stages"] == [
        {"key": "ga_cup_qualifier", "label": "GA Cup Qualifier", "count": 2},
        {"key": "showcase", "label": "Showcase", "count": 3},
        {"key": "group_stage", "label": "Group Stage", "count": 2},
        {"key": "ad_cup", "label": "AD Cup", "count": 1},
        {"key": "placement_final", "label": "Placement Final", "count": 1},
    ]
    # SB-1875: the Group control has every round's groups and brackets.
    assert [(g["key"], g["stage"], g["label"], g["round"]) for g in out["groups"]] == [
        ("GA Cup Qualifier · Pathway", "ga_cup_qualifier", "Pathway", "group_stage"),
        ("HD · A", "group_stage", "A", "group_stage"),
        ("Showcase · Group 1", "showcase", "Group 1", "group_stage"),
        ("Pool A", "group_stage", "Pool A", "group_stage"),
        ("AD · Cup Bracket A", "ad_cup", "Bracket A", "round_of_16"),
        ("GA Cup Qualifier Bracket A", "ga_cup_qualifier", "Bracket A", "round_of_16"),
    ]
    assert out["unstaged_count"] == 2
    # Each stage count agrees with its own list.
    for stage in out["stages"]:
        assert len(_ids(fest, stage=stage["key"])) == stage["count"]
    assert len(_ids(fest, stage="none")) == out["unstaged_count"]


def test_league_facet_agrees_with_the_lists(fest):
    out = fest["dao"].get_tournament_filters(fest["tid"], age_group_id=fest["age"])
    assert out["leagues"] == [
        {"league": "Homegrown", "match_count": 2, "team_count": 1},
        {"league": "Academy", "match_count": 2, "team_count": 1},
    ]
    on_day = fest["dao"].get_tournament_filters(fest["tid"], age_group_id=fest["age"], on_date=DAY_2)
    # No Homegrown team plays on day 2: the league is left out, not listed as 0.
    assert on_day["leagues"] == [{"league": "Academy", "match_count": 1, "team_count": 1}]
    assert on_day["unstaged_count"] == 2


def _search(fest, q):
    return fest["dao"].search_tournament_teams(fest["tid"], q)


def test_team_search_by_team_name(fest):
    out = _search(fest, f"lg team 2 {fest['tag']}")
    assert [t["team_id"] for t in out] == [fest["teams"][1]]
    (t2,) = out
    assert t2["club_name"] == f"ZZ Lg Club {fest['tag']}"
    assert t2["league"] == "Academy"
    assert t2["age_groups"] == [{"id": fest["age"], "name": t2["age_groups"][0]["name"]}]


def test_team_search_by_club_name(fest):
    out = _search(fest, "riverside crest")
    assert [t["team_id"] for t in out] == [fest["teams"][0]]
    assert (out[0]["league"], out[0]["league_known"]) == ("Homegrown", True)


def test_team_search_orders_by_name_and_reports_no_league_as_none(fest):
    out = _search(fest, fest["tag"])
    assert [t["team_id"] for t in out] == [fest["teams"][3], *fest["teams"][:3]]
    odd, *_ = out
    assert (odd["club_id"], odd["league"], odd["league_known"]) == (None, None, True)


def test_team_search_short_query_is_empty(fest):
    assert _search(fest, "z") == []
    assert _search(fest, " ") == []


def test_team_search_wildcards_are_literal(fest):
    assert [t["team_id"] for t in _search(fest, "100%_")] == [fest["teams"][3]]
    assert _search(fest, "%%") == []
    assert _search(fest, "__") == []
