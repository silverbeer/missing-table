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
from functools import lru_cache
from zoneinfo import ZoneInfo

from dao.tournament_groups import GROUP_SEPARATOR, GROUP_WHITESPACE, split_group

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

# ``stage=none``: the matches with no ``tournament_round`` yet (SB-1870). A
# real round key of "none" would be shadowed by it; none exists.
STAGE_NONE = "none"

# The shape of a round key. Mirrors ROUND_KEY_PATTERN and ROUND_KEY_MAX_LENGTH
# in celery_tasks/tournament_filing.py, which cannot be imported here without
# loading the Celery app; test_tournament_league_stage_team pins the two equal.
STAGE_KEY_PATTERN = re.compile(r"^[a-z][a-z0-9]*(_[a-z0-9]+)*$")
STAGE_KEY_MAX_LENGTH = 40

# Round keys whose stored group is namespaced by a competition (SB-1752):
# "GA Cup Qualifier · NEXT Pro". Its namespace names the stage better than
# the key does, unless it is only a division token.
_GROUP_STAGE = "group_stage"
_DIVISION_TOKENS = frozenset({"HD", "AD"})
# The order stages are listed in: VALID_ROUNDS as written in tournament_dao.py
# (a set there, so its order is restated here; a test pins the two equal).
# A key outside it sorts after, by label. tournament_round_order is a position
# within one round, not between rounds, so it cannot order stages.
ROUND_SEQUENCE = (
    "group_stage",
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
)
# Words a humanized round key keeps lower-case: "Round of 16".
_LOWER_WORDS = frozenset({"of"})

# The team search (SB-1870): shorter queries match nearly everything.
TEAM_SEARCH_MIN_QUERY = 2
TEAM_SEARCH_DEFAULT_LIMIT = 20
TEAM_SEARCH_MAX_LIMIT = 50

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
    league: str | None = None
    team_id: int | None = None
    stage: str | None = None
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
    league: str | None = None,
    team_id: str | int | None = None,
    stage: str | None = None,
) -> MatchFilters:
    """Decide which filters apply to a matches request.

    ``group`` is compared with the stored ``tournament_group`` exactly, so it
    is passed through untouched; only a blank value counts as not given. An
    ``on_date`` that is not a real day, a ``conference_id`` or ``team_id``
    that is not an id, a ``league`` that is not Homegrown or Academy, or a
    ``stage`` that is not a round key, cannot match.
    """
    age_id, age_ok = parse_age_group_id(age_group_id)
    round_key = None if _blank(round) else str(round).strip()
    round_ok = round_key is None or round_key in valid_rounds
    day = parse_on_date(on_date)
    day_ok = day is not None or _blank(on_date)
    # A division id is a positive Postgres integer, the same rule as an age group's.
    conf_id, conf_ok = parse_age_group_id(conference_id)
    league_name, league_ok = parse_league(league)
    # A team id is a positive Postgres integer too.
    team, team_ok = parse_age_group_id(team_id)
    stage_key, stage_ok = parse_stage(stage)
    return MatchFilters(
        age_group_id=age_id,
        group=None if _blank(group) else group,
        round=round_key if round_ok else None,
        on_date=day,
        conference_id=conf_id,
        league=league_name,
        team_id=team,
        stage=stage_key,
        satisfiable=age_ok and round_ok and day_ok and conf_ok and league_ok and team_ok and stage_ok,
    )


def parse_league(value: str | None) -> tuple[str | None, bool]:
    """A ``league`` query value as ``(name, valid)``, compared without case.

    Absent or blank is ``(None, True)``. One of ``CONFERENCE_LEAGUES`` comes
    back spelled as stored; anything else is ``(None, False)``.
    """
    if _blank(value):
        return None, True
    text = str(value).strip().casefold()
    for name in CONFERENCE_LEAGUES:
        if name.casefold() == text:
            return name, True
    return None, False


def parse_stage(value: str | None) -> tuple[str | None, bool]:
    """A ``stage`` query value as ``(key, valid)``.

    Absent or blank is ``(None, True)``; ``STAGE_NONE`` asks for the matches
    with no round. Any other value must have a round key's shape — it need
    not be a known round, so a stage the feed grows can still be picked.
    """
    if _blank(value):
        return None, True
    text = str(value).strip()
    if len(text) > STAGE_KEY_MAX_LENGTH or not STAGE_KEY_PATTERN.match(text):
        return None, False
    return text, True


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
    """Group facet rows -> the Group control's options, as ``build_stage_group_options``.

    The facet SQL function counts group-stage groups only, so these are the
    group stage's; ``get_tournament_filters`` replaces them with every
    round's groups (``build_schedule_facets``) whenever the match rows were
    read, and these stand only when they were not.
    """
    as_rows = [
        {
            "tournament_round": _GROUP_STAGE,
            "tournament_group": row.get("tournament_group"),
            "matches": row.get("matches"),
        }
        for row in rows
        if row.get("facet") == FACET_GROUP and not _blank(row.get("tournament_group"))
    ]
    return build_stage_group_options(as_rows)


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
        sides |= _row_sides(row)
    return sides


def _row_sides(row: dict) -> set[tuple[int, int]]:
    """The ``(team_id, age_group_id)`` of one match's two sides."""
    sides = set()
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


def league_conference_ids(conferences: list[dict], league: str) -> set[int]:
    """The ids of ``league``'s conferences."""
    return {c["id"] for c in conferences if c.get("league") == league}


def league_team_ages(
    conferences: list[dict],
    sides: set[tuple[int, int]],
    placements: list[dict],
    league: str,
) -> list[dict]:
    """Of ``sides``, those placed in any of ``league``'s conferences.

    ``[{team_id, age_group_id}]``, ordered: the sides the ``league`` filter
    (SB-1870) keeps a match for.
    """
    ids = league_conference_ids(conferences, league)
    placed = set()
    for division_id, teams in _placed_by_division(sides, placements).items():
        if division_id in ids:
            placed |= teams
    return [{"team_id": t, "age_group_id": a} for t, a in sorted(placed)]


def league_match_ids(rows: list[dict], placed: set[tuple[int, int]]) -> list[int]:
    """Ids of the rows with a side in ``placed``, in page order.

    Page order is the paged endpoint's: day, then kickoff, then id, with a
    missing day or kickoff last as Postgres sorts nulls ascending.
    """
    hits = [row for row in rows if _row_sides(row) & placed]
    hits.sort(
        key=lambda r: (
            r.get("match_date") is None,
            r.get("match_date") or "",
            r.get("scheduled_kickoff") is None,
            r.get("scheduled_kickoff") or "",
            r["id"],
        )
    )
    return [row["id"] for row in hits]


def build_league_options(
    rows: list[dict] | None,
    conferences: list[dict] | None,
    placements: list[dict] | None,
    *,
    on_date: str | None = None,
) -> list[dict]:
    """``[{league, match_count, team_count}]``, one per ``CONFERENCE_LEAGUES``.

    ``match_count`` is the matches (that day, with ``on_date``) where either
    side is placed in that league, the same rule the ``league`` filter uses;
    ``team_count`` the sides placed in it. A match between leagues counts in
    both. A league no side here is placed in is left out, so a tournament with
    no conference teams lists none and the page shows no toggle. When any
    lookup failed both leagues are listed with None counts — unknown, not zero.
    """
    if rows is None or conferences is None or placements is None:
        return [{"league": name, "match_count": None, "team_count": None} for name in CONFERENCE_LEAGUES]
    sides = match_sides(rows, on_date=on_date)
    out = []
    for name in CONFERENCE_LEAGUES:
        placed = {(p["team_id"], p["age_group_id"]) for p in league_team_ages(conferences, sides, placements, name)}
        matches = sum(
            1 for row in rows if (on_date is None or row.get("match_date") == on_date) and _row_sides(row) & placed
        )
        if placed:
            out.append({"league": name, "match_count": matches, "team_count": len(placed)})
    return out


def humanize_round(key: str) -> str:
    """``round_of_16`` -> ``Round of 16``, ``group_stage`` -> ``Group Stage``."""
    words = [w for w in key.split("_") if w]
    return " ".join(w if i and w in _LOWER_WORDS else w[:1].upper() + w[1:] for i, w in enumerate(words))


# ---------------------------------------------------------------------------
# Stages (SB-1870, SB-1873, SB-1875)
#
# A stage is the competition a match is played in, read off its stored
# ``tournament_group`` on every round, else its round. ``match_stage_of`` is
# the one rule: the ``stages`` facet counts by it, ``stage_query_filter``
# selects by it, every match carries it, and the Group control is built from
# it. ``frontend/src/utils/tournamentStages.js`` mirrors it; change one and
# change the other.
# ---------------------------------------------------------------------------

# A trailing "Group A" / "Bracket 3" is the group or bracket inside the stage,
# not part of its name. Only these two words, capitalised as the feed sends
# them, and only a single letter or a 1-3 digit number after them.
_SUB_TOKEN = re.compile(r"^(?:(?P<name>.*[^ ]) +)?(?P<sub>(?:Group|Bracket) +(?:[A-Za-z]|[0-9]{1,3}))$")
# A bare pool label: "A", "12", "B2" — what follows "HD · " in a side's pool.
_POOL = r"(?:[A-Z]|[0-9]{1,3}|[A-Z][0-9]{1,2})"
_POOL_LABEL = re.compile(rf"^{_POOL}$")
# A pool after a dash: "BU13 AD - A" is pool A of "BU13 AD".
_DASH_POOL = re.compile(rf"^(?P<name>.*[^ ]) - (?P<sub>{_POOL})$")
# The round's own label, prefixed by the event: "Fest - Showcase".
_EVENT_SEPARATOR = " - "

# A competition is merged with a round of its name only for the Showcase,
# whose legacy rows are that round (SB-1873). Any other round name, and
# STAGE_NONE, is kept apart by this suffix.
_COMPETITION_MERGES = frozenset({"showcase"})
_COMPETITION_SUFFIX = "_groups"


@dataclass(frozen=True)
class _GroupParts:
    """A stored group read as a stage name and the group inside it.

    ``name`` is the competition ("AD Cup", "Showcase") or None; ``base`` is
    the name without its division side ("Cup" for "AD · Cup Bracket A");
    ``sub`` is the group or bracket ("Bracket A", "Group 17", "A") or None;
    ``prefix`` is the stored text up to and including the separator when the
    name is a namespace ("Showcase · "), else None.
    """

    name: str | None = None
    base: str | None = None
    sub: str | None = None
    prefix: str | None = None


# Pure and called once per match row: cached across requests.
@lru_cache(maxsize=8192)
def _parse_group(group: str | None) -> _GroupParts:
    """Read a stored ``tournament_group``; never raises.

    - ``"Showcase · Group 17"`` -> name Showcase, sub "Group 17": a
      namespace (the split ``split_group`` makes and ``compose_group``
      joins). Only leading whitespace is trimmed before the split, so a blank
      label ``"Showcase · "`` is still Showcase, as ``LIKE 'Showcase · %'``
      says.
    - ``"AD · Cup Bracket A"`` -> name "AD Cup", sub "Bracket A": a division
      token joins the name that follows it.
    - ``"HD · A"`` -> no name, sub "A": a side's pool.
    - ``"GA Cup Qualifier Bracket A"`` -> name "GA Cup Qualifier", sub
      "Bracket A"; ``"Pro Player Pathway"`` -> that name, no sub;
      ``"BU13 AD - A"`` -> name "BU13 AD", sub "A";
      ``"Bracket A"`` / ``"A"`` -> no name, that sub.
    """
    if group is None:
        return _GroupParts()
    text = str(group)
    lead = len(text) - len(text.lstrip(GROUP_WHITESPACE))
    at = text.find(GROUP_SEPARATOR, lead)
    division = None
    if at >= 0:
        head = text[lead:at].strip(GROUP_WHITESPACE)
        rest = text[at + len(GROUP_SEPARATOR) :].strip(GROUP_WHITESPACE)
        if head and head.upper() not in _DIVISION_TOKENS:
            return _GroupParts(name=head, base=head, sub=rest or None, prefix=text[: at + len(GROUP_SEPARATOR)])
        division = head or None
    else:
        rest = text.strip(GROUP_WHITESPACE)
    if not rest:
        return _GroupParts()
    if _POOL_LABEL.match(rest):
        return _GroupParts(sub=rest)
    token = _SUB_TOKEN.match(rest) or _DASH_POOL.match(rest)
    base, sub = (token["name"], token["sub"]) if token else (rest, None)
    if not base:
        return _GroupParts(sub=sub)
    return _GroupParts(name=f"{division} {base}" if division else base, base=base, sub=sub)


def _slug(name: str | None) -> str | None:
    """A name casefolded, each run of other characters one ``_``, held to
    ``STAGE_KEY_MAX_LENGTH``; None when that is not a key."""
    if not name:
        return None
    slug = re.sub(r"[^a-z0-9]+", "_", name.casefold()).strip("_")
    slug = slug[:STAGE_KEY_MAX_LENGTH].rstrip("_")
    return slug if STAGE_KEY_PATTERN.match(slug) else None


def competition_stage_key(name: str) -> str | None:
    """A competition name as a stage key: ``_slug``, and a slug that is
    ``STAGE_NONE`` or a round key other than ``showcase`` gets
    ``_COMPETITION_SUFFIX`` — "Final · Group A" is ``final_groups``, never
    the knockout ``final``. None when the name makes no key (empty, or
    starting with a digit)."""
    slug = _slug(name)
    if slug is None:
        return None
    if slug == STAGE_NONE or (slug in ROUND_SEQUENCE and slug not in _COMPETITION_MERGES):
        slug = slug[: STAGE_KEY_MAX_LENGTH - len(_COMPETITION_SUFFIX)].rstrip("_") + _COMPETITION_SUFFIX
    return slug


def _name_key(parts: _GroupParts, round_key: str) -> tuple[str, bool] | None:
    """``(stage key, is a competition)`` a group's name gives on ``round_key``.

    A name that is the round's own label — "Showcase" on ``showcase``, its
    side's "HD · Showcase", the event's "Fest - Showcase" — is the round's
    stage, not a competition. None when the name makes no key.
    """
    key = competition_stage_key(parts.name)
    if key is None:
        return None
    own = {_slug(parts.name), _slug(parts.base), _slug(parts.name.rsplit(_EVENT_SEPARATOR, 1)[-1])}
    if round_key in own:
        return round_key, False
    return key, True


@dataclass(frozen=True)
class MatchStage:
    """The stage a match is in: ``key`` (what ``stage=`` takes), ``label``,
    ``group`` (the group or bracket inside it, or None) and ``competition``
    (named by its group rather than its round)."""

    key: str
    label: str
    group: str | None
    competition: bool


# Pure and called once per match row: cached across requests.
@lru_cache(maxsize=8192)
def match_stage_of(round_key: str | None, group: str | None) -> MatchStage | None:
    """The stage of a match with this stored round and group; None with no round.

    The competition the group names, on every round (SB-1875): "GA Cup
    Qualifier · Group A" on ``group_stage`` and "GA Cup Qualifier Bracket A"
    on ``round_of_16`` are both ``ga_cup_qualifier``. With no competition —
    no group, a pool ("HD · A", "Bracket A"), the round's own label — it is
    the round, exactly as stored, since ``stage=`` compares it with ``eq``.
    """
    if round_key is None or round_key == "":
        return None
    parts = _parse_group(group)
    named = _name_key(parts, round_key) if parts.name else None
    if named is not None:
        key, competition = named
        return MatchStage(key, parts.name if competition else humanize_round(key), parts.sub, competition)
    return MatchStage(round_key, humanize_round(round_key), parts.sub, False)


def match_stage_key(round_key: str | None, group: str | None) -> str | None:
    """The key of ``match_stage_of``, or None for a match with no round."""
    stage = match_stage_of(round_key, group)
    return stage.key if stage else None


def match_stage(row: dict) -> dict:
    """``{stage_key, stage_label, stage_group, stage_competition}`` of one match row.

    All None for a match with no round. Carried on every match the
    tournament endpoints return, so the page heads its sections by the same
    stage the Stage chips filter on.
    """
    stage = match_stage_of(row.get("tournament_round"), row.get("tournament_group"))
    if stage is None:
        return {"stage_key": None, "stage_label": None, "stage_group": None, "stage_competition": None}
    return {
        "stage_key": stage.key,
        "stage_label": stage.label,
        "stage_group": stage.group,
        "stage_competition": stage.competition,
    }


def stage_needs_groups(stage: str | None) -> bool:
    """Whether ``stage_query_filter`` needs the scope's stored groups for ``stage``.

    Every stage but ``STAGE_NONE`` does since SB-1875: any round can hold a
    competition's matches, which its own stage must leave out.
    """
    return stage is not None and stage != STAGE_NONE


# Pure and called once per match row: cached across requests.
@lru_cache(maxsize=8192)
def _round_free_prefix(parts: _GroupParts) -> bool:
    """Whether every stored group under ``parts.prefix`` is in one stage on
    every round, so a LIKE on the prefix selects exactly that stage."""
    if parts.prefix is None or "*" in parts.prefix:
        # PostgREST reads * in a LIKE pattern as % with no escape.
        return False
    keys = {_name_key(parts, r) for r in (*ROUND_SEQUENCE, "")}
    keys = {k[0] if k else None for k in keys}
    return len(keys) == 1 and None not in keys


def _postgrest_quote(value: str) -> str:
    """A value for a PostgREST logic tree: double-quoted, ``\\`` and ``"`` escaped."""
    return '"' + value.replace("\\", "\\\\").replace('"', '\\"') + '"'


def _like_prefix(prefix: str) -> str:
    """A LIKE pattern for values starting with ``prefix``: ``\\ % _`` escaped."""
    return prefix.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_") + "%"


@dataclass(frozen=True)
class StageFilter:
    """How ``stage=`` narrows a matches query: ``either``, one PostgREST
    ``or`` filter. ``likes`` and ``pairs`` are what it was built from — the
    namespace prefixes matched on any staged round, and the exact
    ``(round, groups)`` — and ``null_round`` the round whose group-less
    matches it takes (None for ``STAGE_NONE``)."""

    either: str
    likes: tuple[str, ...] = ()
    pairs: tuple[tuple[str, tuple[str, ...]], ...] = ()
    null_round: str | None = None


_NO_ROUND = 'tournament_round.is.null,tournament_round.eq.""'


def stage_query_filter(stage: str, rows: list[dict]) -> StageFilter:
    """The query filter that selects exactly the matches ``match_stage_of`` puts in ``stage``.

    ``stage`` is a key ``parse_stage`` accepted; it is written into the
    filter only as a round key of the validated shape. ``rows`` are the
    scope's ``{tournament_round, tournament_group}`` rows; every other value
    in the filter is a stored one, quoted, so user text never reaches the
    ``or``. Three kinds of clause, ORed:

    - a namespace prefix whose groups are this stage on every round
      (``"Showcase · "``) is a LIKE, so a group that arrives later is in it;
    - every other stored group of the stage, exactly, with its round;
    - the stage's own round with no group at all.
    """
    if stage == STAGE_NONE:
        return StageFilter(either=_NO_ROUND)
    likes: set[str] = set()
    pairs: dict[str, set[str]] = {}
    for row in rows:
        round_key, group = row.get("tournament_round"), row.get("tournament_group")
        if group is None or match_stage_key(round_key, group) != stage:
            continue
        parts = _parse_group(group)
        if _round_free_prefix(parts):
            likes.add(parts.prefix)
        else:
            pairs.setdefault(round_key, set()).add(group)
    clauses = [
        'and(tournament_round.not.is.null,tournament_round.neq."",'
        f"tournament_group.like.{_postgrest_quote(_like_prefix(p))})"
        for p in sorted(likes)
    ]
    for round_key in sorted(pairs):
        values = ",".join(_postgrest_quote(g) for g in sorted(pairs[round_key]))
        clauses.append(f"and(tournament_round.eq.{_postgrest_quote(round_key)},tournament_group.in.({values}))")
    clauses.append(f"and(tournament_round.eq.{stage},tournament_group.is.null)")
    return StageFilter(
        either=",".join(clauses),
        likes=tuple(sorted(likes)),
        pairs=tuple((r, tuple(sorted(pairs[r]))) for r in sorted(pairs)),
        null_round=stage,
    )


def stage_label(key: str, competitions: set[str]) -> str:
    """How a stage is named: its competition when its groups name one, else its key.

    Names differing only in case share a key; the first in natural order is
    shown. Anything else is the key, humanized.
    """
    if competitions:
        return min(competitions, key=lambda n: (_natural_key(n), n))
    return humanize_round(key)


def _round_rank(round_key: str | None) -> int:
    try:
        return ROUND_SEQUENCE.index(round_key)
    except ValueError:
        return len(ROUND_SEQUENCE)


def build_stage_options(rows: list[dict], *, on_date: str | None = None) -> tuple[list[dict], int]:
    """``([{key, label, count}], unstaged_count)`` of the matches in scope.

    ``key`` is ``match_stage_key`` and is what ``stage=`` filters on. Ordered
    by the earliest round a stage plays (``ROUND_SEQUENCE``), so competitions
    with a group stage come first (GA Cup Qualifier, Showcase), a knockout
    competition sits at its first round (AD Cup at the round of 16), and a
    stage that is just a round keeps that round's place; at the same round a
    competition comes before a bare round, then by label (SB-1875). A match
    with no round is not a stage: it is counted in ``unstaged_count`` and
    reached with ``stage=none``, never listed.
    """
    counts: Counter = Counter()
    names: dict[str, set[str]] = {}
    first: dict[str, int] = {}
    unstaged = 0
    for row in rows:
        if on_date is not None and row.get("match_date") != on_date:
            continue
        stage = match_stage_of(row.get("tournament_round"), row.get("tournament_group"))
        if stage is None:
            unstaged += 1
            continue
        counts[stage.key] += 1
        names.setdefault(stage.key, set())
        if stage.competition:
            names[stage.key].add(stage.label)
        first[stage.key] = min(first.get(stage.key, len(ROUND_SEQUENCE)), _round_rank(row["tournament_round"]))
    stages = [{"key": k, "label": stage_label(k, names[k]), "count": counts[k]} for k in counts]
    stages.sort(key=lambda s: (first[s["key"]], not names[s["key"]], _natural_key(s["label"]), s["key"]))
    return stages, unstaged


def build_stage_group_options(rows: list[dict]) -> list[dict]:
    """The Group control's options from match rows: ``[{key, division, label, stage, round, matches}]``.

    One per stored group that names a group or bracket inside its stage
    (SB-1875) — "Group A" of the group stage and "Bracket A" of the round of
    16 alike; a group that is its whole stage ("Pro Player Pathway") is not
    one. ``key`` is the stored group and is what ``group=`` takes; ``label``
    the short name inside the stage; ``division`` the ``split_group``
    division (the HD / AD side); ``round`` the one round its matches are on,
    sent with it so stage and group agree, or None when they span several.
    Ordered by round, then division, then label naturally.
    """
    acc: dict[tuple[str, str], dict] = {}
    for row in rows:
        group = row.get("tournament_group")
        if _blank(group):
            continue
        stage = match_stage_of(row.get("tournament_round"), group)
        if stage is None or stage.group is None:
            continue
        entry = acc.setdefault((stage.key, group), {"label": stage.group, "rounds": set(), "matches": 0})
        entry["rounds"].add(row["tournament_round"])
        # A facet row carries its count; a match row is one match.
        entry["matches"] += int(row.get("matches", 1) or 0)
    options = []
    for (stage_key, group), entry in acc.items():
        rounds = entry["rounds"]
        options.append(
            {
                "key": group,
                "division": split_group(group)["division"],
                "label": entry["label"],
                "stage": stage_key,
                "round": next(iter(rounds)) if len(rounds) == 1 else None,
                "matches": entry["matches"],
                "_rank": min(_round_rank(r) for r in rounds),
            }
        )
    options.sort(
        key=lambda o: (
            o["_rank"],
            o["division"] is None,
            _natural_key(o["division"]),
            _natural_key(o["label"]),
            o["key"],
        )
    )
    for o in options:
        del o["_rank"]
    return options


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
    ``team_count``, ``unplaced``, ``leagues`` and ``stages`` count that day;
    ``groups`` does not, like the facet function's.
    """
    sides = None if rows is None else match_sides(rows, on_date=on_date)
    stages, unstaged = (None, None) if rows is None else build_stage_options(rows, on_date=on_date)
    # Every round's groups and brackets (SB-1875). Left out when the rows were
    # not read, so the facet function's group-stage groups stand.
    groups = {} if rows is None else {"groups": build_stage_group_options(rows)}
    return {
        **groups,
        "days": None if rows is None else build_day_options(rows),
        "conferences": build_conference_options(conferences, sides, placements),
        "unplaced": build_unplaced(conferences, sides, placements),
        "leagues": build_league_options(rows, conferences, placements, on_date=on_date),
        "stages": stages,
        "unstaged_count": unstaged,
        "today": today or venue_today(),
    }


def empty_page(limit: int, offset: int) -> dict:
    """A page with nothing on it: a filter that cannot match, or no matches."""
    return {"matches": [], "total": 0, "limit": limit, "offset": offset}


def clamp_team_search_limit(limit: int | None) -> int:
    """Team search results: the default when absent, otherwise 1..TEAM_SEARCH_MAX_LIMIT."""
    if limit is None:
        return TEAM_SEARCH_DEFAULT_LIMIT
    return max(1, min(int(limit), TEAM_SEARCH_MAX_LIMIT))


def build_team_index(rows: list[dict], age_names: dict[int, str]) -> list[dict]:
    """Match rows with both teams embedded -> one entry per team that plays.

    Rows carry ``home_team``/``away_team`` as ``{id, name, club: {id, name,
    logo_url}}`` and the match's ``age_group_id``. ``age_groups`` are the ages
    the team's matches are listed under — the match's, not a side's own when it
    plays up (SB-1444) — because that is what ``age_group_id`` filters on, so
    every age offered finds the team's matches. Youngest first; ordered by name.
    """
    teams: dict[int, dict] = {}
    for row in rows:
        for side in ("home", "away"):
            team = row.get(f"{side}_team") or {}
            team_id = team.get("id")
            if team_id is None:
                continue
            entry = teams.get(team_id)
            if entry is None:
                club = team.get("club") or {}
                entry = teams[team_id] = {
                    "team_id": team_id,
                    "name": team.get("name"),
                    "club_id": club.get("id"),
                    "club_name": club.get("name"),
                    "logo_url": club.get("logo_url"),
                    "age_group_ids": set(),
                }
            if row.get("age_group_id") is not None:
                entry["age_group_ids"].add(row["age_group_id"])
    out = []
    for entry in teams.values():
        ages = [{"id": a, "name": age_names.get(a)} for a in entry.pop("age_group_ids")]
        ages.sort(key=lambda a: (_natural_key(a["name"]), a["id"]))
        out.append({**entry, "age_groups": ages})
    out.sort(key=lambda t: (_natural_key(t["name"]), t["team_id"]))
    return out


def normalize_team_query(q: str | None) -> str | None:
    """The search text, trimmed; None when shorter than TEAM_SEARCH_MIN_QUERY."""
    if q is None:
        return None
    text = str(q).strip()
    return text if len(text) >= TEAM_SEARCH_MIN_QUERY else None


def search_team_index(index: list[dict], q: str, limit: int) -> list[dict]:
    """Entries whose team or club name contains ``q``, ignoring case.

    A literal substring test — ``%`` and ``_`` in ``q`` match themselves, as
    an escaped ``ilike '%q%'`` would. ``index`` is already in name order.
    """
    needle = q.casefold()
    hits = [
        t
        for t in index
        if needle in (t.get("name") or "").casefold() or needle in (t.get("club_name") or "").casefold()
    ]
    return hits[:limit]


def team_league(conferences: list[dict], placements: list[dict], team_id: int, age_ids: set[int]) -> str | None:
    """The one league a team is placed in at these ages, else None.

    None covers both "in no conference" and "in conferences of both leagues":
    neither is a side the toggle can put it on.
    """
    league_of = {c["id"]: c["league"] for c in conferences}
    leagues = {
        league_of[p["division_id"]]
        for p in placements
        if p.get("team_id") == team_id and p.get("age_group_id") in age_ids and p.get("division_id") in league_of
    }
    return leagues.pop() if len(leagues) == 1 else None
