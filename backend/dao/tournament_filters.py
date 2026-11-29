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
    """Group facet rows -> ``[{key, division, label, stage, matches}]``.

    ``key`` is the stored ``tournament_group`` and is what the matches endpoint
    filters on; division and label are its two halves for display. ``stage``
    is the stage the group's matches are in (SB-1873): the facet counts
    group-stage matches only, so it is ``match_stage_key`` of the group stage
    — ``showcase`` for ``"Showcase · Group 17"``, ``group_stage`` for
    ``"HD · A"``. Ordered by division, then label, so ``AD · A`` and
    ``HD · A`` sit in their own runs and ``Group 2`` comes before ``Group 10``.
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
                "stage": match_stage_key(_GROUP_STAGE, key),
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


def _competition_split(group: str | None) -> tuple[str, str] | None:
    """``(prefix, competition)`` of a group-stage group, else None.

    The competition is the text before the first separator, the same split
    ``split_group`` makes and ``compose_group`` joins (SB-1873). ``prefix`` is
    the stored text up to and including that separator: every stored value
    that starts with it has the same competition, which is what the
    ``stage=`` filter's LIKE relies on. Only leading whitespace is trimmed
    before the split, so ``"Showcase · "`` (a blank label) is still Showcase,
    as ``LIKE 'Showcase · %'`` says. A bare division token (``"HD · A"``) is a
    side, not a competition, and a legacy un-namespaced group has none.
    """
    if group is None:
        return None
    text = str(group)
    lead = len(text) - len(text.lstrip(GROUP_WHITESPACE))
    at = text.find(GROUP_SEPARATOR, lead)
    if at < 0:
        return None
    name = text[lead:at].strip(GROUP_WHITESPACE)
    if not name or name.upper() in _DIVISION_TOKENS:
        return None
    return text[: at + len(GROUP_SEPARATOR)], name


def group_competition(group: str | None) -> str | None:
    """The competition a group-stage group is namespaced by, else None.

    ``"Showcase · Group 17"`` -> ``"Showcase"``; see ``_competition_split``.
    """
    split = _competition_split(group)
    return split[1] if split else None


# A competition is merged with a round of the same name only for the Showcase,
# whose legacy rows are that round (SB-1873). Any other round name, and
# STAGE_NONE, is kept apart by this suffix.
_COMPETITION_MERGES = frozenset({"showcase"})
_COMPETITION_SUFFIX = "_groups"


def competition_stage_key(name: str) -> str | None:
    """A competition name as a stage key: casefolded, each run of other
    characters one ``_``, held to ``STAGE_KEY_MAX_LENGTH``. None when what is
    left is not a key (empty, or starting with a digit).

    A slug that is ``STAGE_NONE`` or a round key other than ``showcase`` gets
    ``_COMPETITION_SUFFIX`` — "Final · Group A" is ``final_groups``, never the
    knockout ``final`` — so a competition stage is never a round's stage by
    accident and never the no-round stage.
    """
    slug = re.sub(r"[^a-z0-9]+", "_", name.casefold()).strip("_")
    slug = slug[:STAGE_KEY_MAX_LENGTH].rstrip("_")
    if not STAGE_KEY_PATTERN.match(slug):
        return None
    if slug == STAGE_NONE or (slug in ROUND_SEQUENCE and slug not in _COMPETITION_MERGES):
        slug = slug[: STAGE_KEY_MAX_LENGTH - len(_COMPETITION_SUFFIX)].rstrip("_") + _COMPETITION_SUFFIX
    return slug


def match_stage_key(round_key: str | None, group: str | None) -> str | None:
    """The stage a match is listed under; None when it has no round (SB-1873).

    A group-stage match whose group names a competition is in that
    competition's stage — ``"Showcase · Group 17"`` is ``showcase``, the same
    stage as the legacy ``tournament_round="showcase"`` rows, so the two
    count as one. Any other group-stage match is ``group_stage``; any other
    round is its round, exactly as stored, since ``stage=`` compares it with
    ``eq``. ``build_stage_options`` lists by this and ``stage_query_filter``
    selects by it, so the two cannot disagree.
    """
    if _blank(round_key):
        return None
    if round_key != _GROUP_STAGE:
        return round_key
    name = group_competition(group)
    return (name and competition_stage_key(name)) or _GROUP_STAGE


def match_stage(row: dict) -> dict:
    """``{stage_key, stage_label}`` of one match row, as the ``stages`` facet names it.

    Both None for a match with no round. Carried on every match the
    tournament endpoints return, so the page heads its sections by the same
    stage the Stage chips filter on.
    """
    key = match_stage_key(row.get("tournament_round"), row.get("tournament_group"))
    if key is None:
        return {"stage_key": None, "stage_label": None}
    name = group_competition(row.get("tournament_group")) if row.get("tournament_round") == _GROUP_STAGE else None
    return {"stage_key": key, "stage_label": stage_label(key, {name} if name and key != _GROUP_STAGE else set())}


def stage_needs_groups(stage: str | None) -> bool:
    """Whether ``stage_query_filter`` needs the scope's stored groups for ``stage``.

    ``group_stage`` excludes the competitions, ``showcase`` adds its
    competition's groups, and a key that is no round may be a competition.
    Any other round, and ``STAGE_NONE``, is a plain column filter:
    ``competition_stage_key`` never makes one of them.
    """
    if stage is None or stage == STAGE_NONE:
        return False
    return stage == _GROUP_STAGE or stage in _COMPETITION_MERGES or stage not in ROUND_SEQUENCE


def _postgrest_quote(value: str) -> str:
    """A value for a PostgREST logic tree: double-quoted, ``\\`` and ``"`` escaped."""
    return '"' + value.replace("\\", "\\\\").replace('"', '\\"') + '"'


def _group_clauses(prefixes: dict[str, set[str]], *, negate: bool) -> list[str]:
    """``tournament_group`` clauses selecting (or, ``negate``, excluding) the
    groups under these competition prefixes.

    A prefix is a LIKE pattern with ``\\ % _`` escaped. PostgREST reads ``*``
    in a LIKE pattern as ``%`` with no escape, so a prefix containing one is
    matched by its stored groups exactly instead.
    """
    like, eq = ("not.like", "neq") if negate else ("like", "eq")
    clauses = []
    for prefix in sorted(prefixes):
        if "*" in prefix:
            clauses += [f"tournament_group.{eq}.{_postgrest_quote(g)}" for g in sorted(prefixes[prefix])]
            continue
        pattern = prefix.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_") + "%"
        clauses.append(f"tournament_group.{like}.{_postgrest_quote(pattern)}")
    return clauses


@dataclass(frozen=True)
class StageFilter:
    """How ``stage=`` narrows a matches query: ``round`` an exact
    ``tournament_round`` (or None), ``round_is_null`` for ``STAGE_NONE``, and
    ``either`` a PostgREST ``or`` filter (or None)."""

    round: str | None = None
    round_is_null: bool = False
    either: str | None = None


def stage_query_filter(stage: str, rows: list[dict]) -> StageFilter:
    """The query filter that selects exactly the matches ``match_stage_key`` puts in ``stage``.

    ``stage`` is a key ``parse_stage`` accepted; it is only ever compared, never
    written into the filter except as a round key of the validated shape.
    ``rows`` are the scope's ``{tournament_round, tournament_group}`` rows:
    the competition prefixes in the filter come from the stored groups, so
    user text never reaches the ``or``.

    ``showcase`` -> the ``showcase`` round, or group-stage groups under
    ``"Showcase · "``. ``group_stage`` -> group-stage matches under no
    competition (no group, or a division-token group). With no competition in
    scope both are a plain round filter.
    """
    if stage == STAGE_NONE:
        return StageFilter(round_is_null=True)
    by_key: dict[str, dict[str, set[str]]] = {}
    for row in rows:
        group = row.get("tournament_group")
        if row.get("tournament_round") != _GROUP_STAGE:
            continue
        key = match_stage_key(_GROUP_STAGE, group)
        if key == _GROUP_STAGE:
            continue
        by_key.setdefault(key, {}).setdefault(_competition_split(group)[0], set()).add(group)
    if stage == _GROUP_STAGE:
        others: dict[str, set[str]] = {}
        for prefixes in by_key.values():
            for prefix, groups in prefixes.items():
                others.setdefault(prefix, set()).update(groups)
        if not others:
            return StageFilter(round=_GROUP_STAGE)
        excluded = _group_clauses(others, negate=True)
        rest = excluded[0] if len(excluded) == 1 else f"and({','.join(excluded)})"
        return StageFilter(round=_GROUP_STAGE, either=f"tournament_group.is.null,{rest}")
    if stage not in by_key:
        return StageFilter(round=stage)
    included = ",".join(_group_clauses(by_key[stage], negate=False))
    return StageFilter(either=f"tournament_round.eq.{stage},and(tournament_round.eq.{_GROUP_STAGE},or({included}))")


def stage_label(key: str, competitions: set[str]) -> str:
    """How a stage is named: its competition when its groups name one, else its key.

    ``competitions`` are the names ``group_competition`` found for the
    stage's matches. Names differing only in case share a key; the first in
    natural order is shown. Anything else is the key, humanized.
    """
    if competitions:
        return min(competitions, key=lambda n: (_natural_key(n), n))
    return humanize_round(key)


def build_stage_options(rows: list[dict], *, on_date: str | None = None) -> tuple[list[dict], int]:
    """``([{key, label, count}], unstaged_count)`` of the matches in scope.

    ``key`` is ``match_stage_key`` and is what ``stage=`` filters on, so a
    legacy ``showcase`` round and ``"Showcase · Group N"`` group-stage matches
    are one ``showcase`` stage (SB-1873). Listed in ``ROUND_SEQUENCE`` order,
    then by label: a key that is a round keeps its round's place (``showcase``
    stays where it was); any other competition stage sits with
    ``group_stage``, before the knockouts. A match with no round is not a
    stage: it is counted in ``unstaged_count`` and reached with
    ``stage=none``, never listed.
    """
    counts: Counter = Counter()
    competitions: dict[str, set[str]] = {}
    unstaged = 0
    for row in rows:
        if on_date is not None and row.get("match_date") != on_date:
            continue
        key = match_stage_key(row.get("tournament_round"), row.get("tournament_group"))
        if key is None:
            unstaged += 1
            continue
        counts[key] += 1
        if key != _GROUP_STAGE and row["tournament_round"] == _GROUP_STAGE:
            competitions.setdefault(key, set()).add(group_competition(row["tournament_group"]))
    stages = [{"key": k, "label": stage_label(k, competitions.get(k, set())), "count": counts[k]} for k in counts]
    rank = {key: i for i, key in enumerate(ROUND_SEQUENCE)}

    def place(key: str) -> int:
        if key in rank:
            return rank[key]
        return rank[_GROUP_STAGE] if competitions.get(key) else len(rank)

    stages.sort(key=lambda s: (place(s["key"]), _natural_key(s["label"]), s["key"]))
    return stages, unstaged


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
    ``team_count``, ``unplaced``, ``leagues`` and ``stages`` count that day.
    """
    sides = None if rows is None else match_sides(rows, on_date=on_date)
    stages, unstaged = (None, None) if rows is None else build_stage_options(rows, on_date=on_date)
    return {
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
