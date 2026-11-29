"""
Tournament match paging and filter facets (SB-1749).

The Tournaments page pages and filters a big event server-side: MLS NEXT Fest
is ~2,400 matches, and one response is capped at 1,000 rows. This module is
the logic behind ``GET /api/tournaments/{id}/matches`` and ``.../filters`` that
needs no database: reading query parameters, and shaping facet rows.

Two rules run through it:

- **A filter that cannot match is not "no filter".** ``age_group_id=abc`` or
  ``round=nonsense`` yields zero matches, never the unfiltered list — the
  caller asked for something specific and would otherwise be shown everything.
- **Unknown is not zero.** When the facet counts cannot be computed the lists
  say so with ``None``; ``[]`` and ``0`` are measurements.

Pure functions only — no DAO or database imports.
"""

import re
from collections import Counter
from dataclasses import dataclass
from datetime import UTC, date, datetime
from zoneinfo import ZoneInfo

from dao.tournament_groups import split_group

DEFAULT_LIMIT = 200
MAX_LIMIT = 500
# Far past any real tournament; keeps a hostile offset out of the query.
MAX_OFFSET = 1_000_000
# age_groups.id is a Postgres integer.
_MAX_ID = 2_147_483_647

FACET_AGE_GROUP = "age_group"
FACET_GROUP = "group"

# The leagues whose divisions are conferences a team is placed in (SB-1753),
# in the order the Conference control lists them. Pro Player Pathway
# conferences are Homegrown divisions, so they come with it. Flex is a
# division too, but not a home conference, and is left out.
CONFERENCE_LEAGUES = ("Homegrown", "Academy")

# The clock that decides which tournament day is "today" (SB-1865).
# TODO(SB-1865): tournaments carry no timezone column; every large event so
# far is MLS NEXT Fest in Mesa, AZ, which keeps no DST. Read it from the
# tournament once one exists.
VENUE_TIMEZONE = "America/Phoenix"


def clamp_limit(limit: int | None) -> int:
    """Page size: the default when absent, otherwise held to 1..MAX_LIMIT."""
    if limit is None:
        return DEFAULT_LIMIT
    return max(1, min(int(limit), MAX_LIMIT))


def clamp_offset(offset: int | None) -> int:
    """Rows to skip: never negative, never past MAX_OFFSET."""
    if offset is None:
        return 0
    return max(0, min(int(offset), MAX_OFFSET))


def _blank(value: str | None) -> bool:
    return value is None or not str(value).strip()


@dataclass(frozen=True)
class MatchFilters:
    """The filters a request asked for, after validation.

    A field is None when that filter was not given. ``satisfiable`` is False
    when one was given but can never match (not an id, not a round key): the
    answer is then zero matches without asking the database.
    """

    age_group_id: int | None = None
    group: str | None = None
    round: str | None = None
    on_date: str | None = None
    conference_id: int | None = None
    satisfiable: bool = True


def parse_age_group_id(value: str | int | None) -> tuple[int | None, bool]:
    """Read an ``age_group_id`` query value as ``(id, valid)``.

    Absent or blank is ``(None, True)`` — no filter. Anything that is not a
    positive Postgres integer is ``(None, False)``.
    """
    if _blank(None if value is None else str(value)):
        return None, True
    text = str(value).strip()
    if not text.isascii() or not text.isdigit():
        return None, False
    number = int(text)
    if number < 1 or number > _MAX_ID:
        return None, False
    return number, True


def resolve_match_filters(
    age_group_id: str | int | None,
    group: str | None,
    round: str | None,
    valid_rounds: set[str] | frozenset[str],
    on_date: str | None = None,
    conference_id: str | int | None = None,
) -> MatchFilters:
    """Decide which filters apply to a matches request.

    ``group`` is compared with the stored ``tournament_group`` exactly, so it
    is passed through untouched; only a blank value counts as not given. An
    ``on_date`` that is not a real day, or a ``conference_id`` that is not an
    id, cannot match.
    """
    age_id, age_ok = parse_age_group_id(age_group_id)
    round_key = None if _blank(round) else str(round).strip()
    round_ok = round_key is None or round_key in valid_rounds
    day = parse_on_date(on_date)
    day_ok = day is not None or _blank(on_date)
    # A division id is a positive Postgres integer, the same rule as an age group's.
    conf_id, conf_ok = parse_age_group_id(conference_id)
    return MatchFilters(
        age_group_id=age_id,
        group=None if _blank(group) else group,
        round=round_key if round_ok else None,
        on_date=day,
        conference_id=conf_id,
        satisfiable=age_ok and round_ok and day_ok and conf_ok,
    )


def parse_on_date(value: str | None) -> str | None:
    """An ISO ``YYYY-MM-DD`` day, or None when absent or not a real date."""
    if _blank(value):
        return None
    text = str(value).strip()
    if not re.fullmatch(r"\d{4}-\d{2}-\d{2}", text):
        return None
    try:
        return date.fromisoformat(text).isoformat()
    except ValueError:
        return None


def _natural_key(text: str | None) -> list:
    """Sort key that orders "U9" before "U13" and "Group 2" before "Group 10"."""
    parts = re.split(r"(\d+)", text or "")
    return [(0, int(p), "") if p.isdigit() else (1, 0, p.casefold()) for p in parts if p != ""]


def build_age_group_options(rows: list[dict], *, on_date: str | None = None) -> list[dict]:
    """Age-group facet rows -> ``[{id, name, matches, matches_on_date}]``.

    ``matches_on_date`` is a count only when a day was asked for; without one
    it is None — nobody counted, which is not the same as none that day.
    """
    options = []
    for row in rows:
        if row.get("facet") != FACET_AGE_GROUP or row.get("age_group_id") is None:
            continue
        options.append(
            {
                "id": row["age_group_id"],
                "name": row.get("age_group_name"),
                "matches": int(row.get("matches") or 0),
                "matches_on_date": int(row.get("matches_on_date") or 0) if on_date else None,
            }
        )
    options.sort(key=lambda o: (_natural_key(o["name"]), o["id"]))
    return options


def build_group_options(rows: list[dict]) -> list[dict]:
    """Group facet rows -> ``[{key, division, label, matches}]``.

    ``key`` is the stored ``tournament_group`` and is what the matches endpoint
    filters on; division and label are its two halves for display. Ordered by
    division, then label, so ``AD · A`` and ``HD · A`` sit in their own runs.
    """
    options = []
    for row in rows:
        key = row.get("tournament_group")
        if row.get("facet") != FACET_GROUP or _blank(key):
            continue
        parts = split_group(key)
        options.append(
            {
                "key": key,
                "division": parts["division"],
                "label": parts["label"],
                "matches": int(row.get("matches") or 0),
            }
        )
    options.sort(
        key=lambda o: (
            o["division"] is None,
            _natural_key(o["division"]),
            _natural_key(o["label"]),
            o["key"],
        )
    )
    return options


def build_filters_payload(rows: list[dict], *, on_date: str | None = None) -> dict:
    """The filters response when the facet counts were computed."""
    return {
        "facets_available": True,
        "age_groups": build_age_group_options(rows, on_date=on_date),
        "groups": build_group_options(rows),
    }


def unavailable_filters_payload(age_groups: list[dict] | None) -> dict:
    """The filters response when the facet counts could not be computed.

    The tournament's own age groups still make an Age Group control possible,
    so they are listed — with ``matches`` None, because nothing was counted.
    ``groups`` is None: unknown, which is not "this age has no groups".
    """
    options = [
        {"id": ag["id"], "name": ag.get("name"), "matches": None, "matches_on_date": None}
        for ag in (age_groups or [])
        if ag and ag.get("id") is not None
    ]
    options.sort(key=lambda o: (_natural_key(o["name"]), o["id"]))
    return {"facets_available": False, "age_groups": options, "groups": None}


def venue_today(now: datetime | None = None) -> str:
    """Today's date at the venue, ``YYYY-MM-DD`` — the day the page opens on."""
    now = now or datetime.now(UTC)
    return now.astimezone(ZoneInfo(VENUE_TIMEZONE)).date().isoformat()


def build_day_options(rows: list[dict]) -> list[dict]:
    """Match rows -> ``[{date, count}]``, one per day with matches, ascending.

    ``count`` is matches on ``match_date``, the column ``on_date`` filters on,
    so a day's count and that day's list agree. A row with no date is on no day.
    """
    counts = Counter(row["match_date"] for row in rows if row.get("match_date"))
    return [{"date": day, "count": counts[day]} for day in sorted(counts)]


def match_sides(rows: list[dict], *, on_date: str | None = None) -> set[tuple[int, int]]:
    """The ``(team_id, age_group_id)`` of each side of each match.

    A side's age group is its own (``home_age_group_id`` / ``away_age_group_id``,
    set only when a team plays up, SB-1444), else the match's. With ``on_date``
    only that day's matches count.
    """
    sides = set()
    for row in rows:
        if on_date is not None and row.get("match_date") != on_date:
            continue
        for side in ("home", "away"):
            team_id = row.get(f"{side}_team_id")
            age_id = row.get(f"{side}_age_group_id") or row.get("age_group_id")
            if team_id is not None and age_id is not None:
                sides.add((team_id, age_id))
    return sides


def conference_divisions(rows: list[dict]) -> list[dict]:
    """Division rows with their league -> the conferences, league then name.

    Rows are ``{id, name, league: {name, is_test}}``. Only
    ``CONFERENCE_LEAGUES`` divisions are conferences; a test league's are not.
    """
    order = {name: i for i, name in enumerate(CONFERENCE_LEAGUES)}
    out = []
    for row in rows:
        league = row.get("league") or {}
        if league.get("name") not in order or league.get("is_test") or row.get("id") is None:
            continue
        out.append({"id": row["id"], "name": row.get("name"), "league": league["name"]})
    out.sort(key=lambda c: (order[c["league"]], _natural_key(c["name"]), c["id"]))
    return out


def build_conference_options(
    conferences: list[dict] | None,
    sides: set[tuple[int, int]] | None,
    placements: list[dict] | None,
) -> list[dict] | None:
    """Conferences -> ``[{id, name, league, team_count}]``.

    ``team_count`` is how many of ``sides`` a ``team_mappings`` row places in
    that conference at that age group; None when either was not looked up —
    unknown, not zero. Every conference is listed, counted or not.
    """
    if conferences is None:
        return None
    counts = None
    if sides is not None and placements is not None:
        counts = Counter()
        for division_id, placed in _placed_by_division(sides, placements).items():
            counts[division_id] = len(placed)
    return [{**c, "team_count": None if counts is None else counts[c["id"]]} for c in conferences]


def build_unplaced(
    conferences: list[dict] | None,
    sides: set[tuple[int, int]] | None,
    placements: list[dict] | None,
) -> dict | None:
    """``{count, total}``: of ``total`` sides, ``count`` are in no conference.

    None when any lookup failed — a team that could not be looked up is not
    a team with no conference.
    """
    if conferences is None or sides is None or placements is None:
        return None
    conference_ids = {c["id"] for c in conferences}
    placed = set()
    for division_id, teams in _placed_by_division(sides, placements).items():
        if division_id in conference_ids:
            placed |= teams
    return {"count": len(sides - placed), "total": len(sides)}


def _placed_by_division(sides: set[tuple[int, int]], placements: list[dict]) -> dict[int, set[tuple[int, int]]]:
    out: dict[int, set[tuple[int, int]]] = {}
    for p in placements:
        key = (p.get("team_id"), p.get("age_group_id"))
        if key in sides and p.get("division_id") is not None:
            out.setdefault(p["division_id"], set()).add(key)
    return out


def conference_match_filter(team_ages: list[dict]) -> str | None:
    """PostgREST ``or`` filter: either side is one of these teams at its age group.

    ``team_ages`` is ``[{team_id, age_group_id}]`` — a conference's
    ``team_mappings``. A side's age group is its own when set, else the
    match's (see ``match_sides``). None when there are no teams: the caller
    must answer with no matches, not drop the filter.
    """
    by_age: dict[int, set[int]] = {}
    for row in team_ages:
        if row.get("team_id") is not None and row.get("age_group_id") is not None:
            by_age.setdefault(int(row["age_group_id"]), set()).add(int(row["team_id"]))
    clauses = []
    for age_id in sorted(by_age):
        ids = ",".join(str(t) for t in sorted(by_age[age_id]))
        for side in ("home", "away"):
            clauses.append(
                f"and({side}_team_id.in.({ids}),"
                f"or({side}_age_group_id.eq.{age_id},and({side}_age_group_id.is.null,age_group_id.eq.{age_id})))"
            )
    return ",".join(clauses) or None


def build_schedule_facets(
    rows: list[dict] | None,
    conferences: list[dict] | None,
    placements: list[dict] | None,
    *,
    on_date: str | None = None,
    today: str | None = None,
) -> dict:
    """The day and conference facets (SB-1753, SB-1865), each degrading alone.

    ``rows`` are the age group's matches, ``conferences`` from
    ``conference_divisions`` and ``placements`` the ``team_mappings`` of
    those conferences; any of them None means that lookup failed. ``days``
    ignores ``on_date`` so the day strip does not shrink to the day picked;
    ``team_count`` and ``unplaced`` count the teams playing that day.
    """
    sides = None if rows is None else match_sides(rows, on_date=on_date)
    return {
        "days": None if rows is None else build_day_options(rows),
        "conferences": build_conference_options(conferences, sides, placements),
        "unplaced": build_unplaced(conferences, sides, placements),
        "today": today or venue_today(),
    }


def empty_page(limit: int, offset: int) -> dict:
    """A page with nothing on it: a filter that cannot match, or no matches."""
    return {"matches": [], "total": 0, "limit": limit, "offset": offset}
