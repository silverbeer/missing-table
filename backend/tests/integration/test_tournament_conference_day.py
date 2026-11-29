"""Day and conference filters on the paged tournament endpoints, against a real database.

SB-1753 / SB-1865. A team is in a conference at an age group when a
``team_mappings`` row ties it to that division at that age; a match shows
under a conference when either team is in it. This seeds one small tournament
of scraped fixtures — no scores, no rosters — whose teams cover every
placement state:

    T1  Homegrown conference at age A      T4  no team_mappings row at all
    T2  Academy conference at age A        T5  Homegrown conference at age B
    T3  Flex only (not a conference)

The divisions are created here, so the test owns every count it asserts.
The cache is bypassed: a live dev backend shares the local Redis, and a
conference list cached before these divisions existed would not show them.

Requires local Supabase. Skips cleanly if unreachable or not local.
"""

from __future__ import annotations

import os
import uuid
from unittest.mock import MagicMock, patch

import pytest

pytestmark = [pytest.mark.integration, pytest.mark.backend, pytest.mark.database]

DAY_1 = "2020-02-01"
DAY_2 = "2020-02-02"


def _admin_client():
    from supabase import create_client

    url = os.getenv("SUPABASE_URL", "http://127.0.0.1:55321")
    if not ("127.0.0.1" in url or "localhost" in url):
        pytest.skip(f"Refusing to run destructive test against non-local Supabase: {url}")
    key = os.getenv("SUPABASE_SERVICE_KEY") or os.getenv("SUPABASE_SERVICE_ROLE_KEY")
    if not key:
        pytest.skip("SUPABASE_SERVICE_KEY not set - cannot run tournament conference test")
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
    age_a, age_b = _first_ids(admin, "age_groups", 2)
    leagues = {name: _league_id(admin, name) for name in ("Homegrown", "Academy", "Flex")}
    tag = uuid.uuid4().hex[:8]

    division_ids: dict[str, int] = {}
    club_id = None
    team_ids: list[int] = []
    tournament_id = None
    try:
        for key, league in (("hg", "Homegrown"), ("ad", "Academy"), ("empty", "Homegrown"), ("flex", "Flex")):
            division_ids[key] = (
                admin.table("divisions")
                .insert({"name": f"ZZ Conf {key} {tag}", "league_id": leagues[league]})
                .execute()
                .data[0]["id"]
            )
        club_id = admin.table("clubs").insert({"name": f"ZZ Conf Club {tag}"}).execute().data[0]["id"]
        for i in range(1, 6):
            team_ids.append(
                admin.table("teams")
                .insert({"name": f"ZZ Conf Team {i} {tag}", "club_id": club_id})
                .execute()
                .data[0]["id"]
            )
        t1, t2, t3, t4, t5 = team_ids
        admin.table("team_mappings").insert(
            [
                {"team_id": t1, "age_group_id": age_a, "division_id": division_ids["hg"]},
                {"team_id": t2, "age_group_id": age_a, "division_id": division_ids["ad"]},
                {"team_id": t3, "age_group_id": age_a, "division_id": division_ids["flex"]},
                {"team_id": t5, "age_group_id": age_b, "division_id": division_ids["hg"]},
            ]
        ).execute()

        tournament_id = (
            admin.table("tournaments")
            .insert(
                {
                    "name": f"ZZ Conf Fest {tag}",
                    "start_date": DAY_1,
                    "season_id": season_id,
                    "is_active": True,
                    "is_test": False,
                }
            )
            .execute()
            .data[0]["id"]
        )

        def match(day, age, home, away):
            return {
                "match_date": day,
                "home_team_id": home,
                "away_team_id": away,
                "season_id": season_id,
                "age_group_id": age,
                "match_type_id": match_type_id,
                "tournament_id": tournament_id,
                "tournament_round": "group_stage",
                "match_status": "scheduled",
            }

        admin.table("matches").insert(
            [
                match(DAY_1, age_a, t1, t3),
                match(DAY_1, age_a, t2, t4),
                match(DAY_2, age_a, t3, t4),
                match(DAY_2, age_a, t4, t1),  # T1 away: either team counts
                match(DAY_1, age_b, t5, t4),
            ]
        ).execute()

        from dao.tournament_dao import TournamentDAO

        dao = TournamentDAO.__new__(TournamentDAO)
        dao.connection_holder = MagicMock()
        dao.client = admin
        yield {"dao": dao, "tid": tournament_id, "age_a": age_a, "age_b": age_b, "div": division_ids}
    finally:
        steps = []
        if tournament_id is not None:
            steps.append(("matches", "tournament_id", tournament_id))
            steps.append(("tournaments", "id", tournament_id))
        steps.extend(("team_mappings", "team_id", tid) for tid in team_ids)
        steps.extend(("teams", "id", tid) for tid in team_ids)
        if club_id is not None:
            steps.append(("clubs", "id", club_id))
        steps.extend(("divisions", "id", did) for did in division_ids.values())
        failures = []
        for table, column, value in steps:
            try:
                admin.table(table).delete().eq(column, value).execute()
            except Exception as exc:
                failures.append(f"{table}.{column}={value}: {exc!r}")
        if failures:
            raise RuntimeError("conference fixture cleanup left rows behind: " + "; ".join(failures))


def _total(fest, **filters):
    return fest["dao"].get_tournament_matches(fest["tid"], limit=200, **filters)["total"]


def test_either_team_in_the_conference(fest):
    assert _total(fest, age_group_id=fest["age_a"], conference_id=fest["div"]["hg"]) == 2
    assert _total(fest, age_group_id=fest["age_a"], conference_id=fest["div"]["ad"]) == 1


def test_day_and_conference_combine(fest):
    page = fest["dao"].get_tournament_matches(
        fest["tid"], age_group_id=fest["age_a"], on_date=DAY_2, conference_id=fest["div"]["hg"], limit=200
    )
    assert page["total"] == 1
    assert page["matches"][0]["match_date"] == DAY_2


def test_membership_is_per_age_group(fest):
    # T5 is Homegrown at age B only; without an age group both ages' members count.
    assert _total(fest, conference_id=fest["div"]["hg"]) == 3
    assert _total(fest, age_group_id=fest["age_b"], conference_id=fest["div"]["hg"]) == 1


def test_an_empty_conference_is_zero_not_unfiltered(fest):
    assert _total(fest, age_group_id=fest["age_a"], conference_id=fest["div"]["empty"]) == 0


def test_flex_is_not_a_conference(fest):
    assert _total(fest, age_group_id=fest["age_a"], conference_id=fest["div"]["flex"]) == 0
    out = fest["dao"].get_tournament_filters(fest["tid"], age_group_id=fest["age_a"])
    assert fest["div"]["flex"] not in {c["id"] for c in out["conferences"]}


def test_an_unplaced_team_is_visible_without_a_conference_and_counted(fest):
    # T4 has no conference; all four age-A matches show with no conference filter.
    assert _total(fest, age_group_id=fest["age_a"]) == 4
    out = fest["dao"].get_tournament_filters(fest["tid"], age_group_id=fest["age_a"])
    assert out["unplaced"] == {"count": 2, "total": 4}  # T3 (Flex only) and T4
    counts = {c["id"]: c["team_count"] for c in out["conferences"]}
    assert counts[fest["div"]["hg"]] == 1
    assert counts[fest["div"]["ad"]] == 1
    assert counts[fest["div"]["empty"]] == 0


def test_days_agree_with_the_day_lists_and_ignore_on_date(fest):
    dao, tid, age = fest["dao"], fest["tid"], fest["age_a"]
    days = dao.get_tournament_filters(tid, age_group_id=age)["days"]
    assert days == [{"date": DAY_1, "count": 2}, {"date": DAY_2, "count": 2}]
    for day in days:
        assert _total(fest, age_group_id=age, on_date=day["date"]) == day["count"]
    picked = dao.get_tournament_filters(tid, age_group_id=age, on_date=DAY_2)
    assert picked["days"] == days
    # The team counts follow the day: T3, T4 and T1 play on day 2.
    assert picked["unplaced"] == {"count": 2, "total": 3}


def test_a_day_with_no_matches_is_empty(fest):
    assert _total(fest, age_group_id=fest["age_a"], on_date="2020-03-01") == 0
