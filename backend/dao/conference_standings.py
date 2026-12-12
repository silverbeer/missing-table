"""Conference-vs-conference standings for a tournament (SB-1971).

Pure functions: match rows, conferences and ``team_mappings`` placements in,
a standings table out. No database, so every rule is unit-tested directly.

Each row of the table is a conference, treated like a team. A match counts
for a conference when both sides are placed in conferences of the selected
league and the two conferences differ. Everything else that league's teams
played is left out and counted in ``coverage`` by reason, so the table always
states its denominator (CLAUDE.md, "Aggregates state their denominator").

Leagues here are three, not the two of the tournament filters: the Pro Player
Pathway conferences are Homegrown divisions in the database, but their teams
play their own pool at Fest, so they get their own table and are taken out of
Homegrown's.
"""

from __future__ import annotations

# The ``league`` query values, in the order the toggle shows them.
LEAGUE_HOMEGROWN = "homegrown"
LEAGUE_ACADEMY = "academy"
LEAGUE_PPP = "ppp"
LEAGUES = (LEAGUE_HOMEGROWN, LEAGUE_ACADEMY, LEAGUE_PPP)

LEAGUE_LABELS = {
    LEAGUE_HOMEGROWN: "Homegrown",
    LEAGUE_ACADEMY: "Academy",
    LEAGUE_PPP: "Pro Player Pathway",
}

# A Pro Player Pathway conference is a Homegrown division with this in its
# name, e.g. "Northeast (Pro Player Pathway)". One helper, so a column can
# replace the name test later without touching the rules.
_PPP_MARKER = "pro player pathway"

# The GA Cup qualifier (SB-1988): its matches count like any other, but a
# pro academy plays it at an age where it has no conference (U15), so in a
# qualifier match a team placed in a Pro Player Pathway conference at any age
# plays for that one.
_QUALIFIER_PREFIX = "ga cup qualifier"

# Only these results count, as for season stats (SB-671). Live is not final.
COUNTED_STATUSES = ("completed", "forfeit")

# Statuses of a match that has not been played yet but may still count.
_TO_PLAY_STATUSES = ("scheduled", "tbd", "live")

POINTS_WIN = 3
POINTS_DRAW = 1
# A tournament that scores shootouts (SB-2122): a level match with a shootout
# recorded is worth this to its winner, POINTS_DRAW to its loser.
POINTS_SHOOTOUT_WIN = 2


def parse_conference_league(value: str | None) -> str | None:
    """A ``league`` query value -> one of ``LEAGUES``, or None when it is not one.

    Compared without case; "Homegrown", "academy" and "PPP" all parse.
    """
    if value is None:
        return None
    text = str(value).strip().casefold()
    return text if text in LEAGUES else None


def is_ppp_conference(conference: dict) -> bool:
    """Whether a conference row is a Pro Player Pathway one."""
    return conference.get("league") == "Homegrown" and _PPP_MARKER in (conference.get("name") or "").casefold()


def conference_league(conference: dict) -> str | None:
    """The ``LEAGUES`` value a conference belongs to, None for any other league."""
    if is_ppp_conference(conference):
        return LEAGUE_PPP
    if conference.get("league") == "Homegrown":
        return LEAGUE_HOMEGROWN
    if conference.get("league") == "Academy":
        return LEAGUE_ACADEMY
    return None


def is_qualifier(row: dict) -> bool:
    """Whether a match belongs to the GA Cup qualifier, by its group."""
    return (row.get("tournament_group") or "").strip().casefold().startswith(_QUALIFIER_PREFIX)


def side_conferences(conferences: list[dict], placements: list[dict]) -> dict[tuple[int, int], int | None]:
    """``(team_id, age_group_id)`` -> the one conference that side plays for, or None.

    A team placed in a Pro Player Pathway conference and in an ordinary
    Homegrown one at the same age plays for the Pathway one. Placed in two
    conferences of any other kind it is ambiguous: None, which the table
    treats like no placement rather than guessing.
    """
    by_id = {c["id"]: c for c in conferences}
    found: dict[tuple[int, int], set[int]] = {}
    for p in placements:
        conf = by_id.get(p.get("division_id"))
        if conf is None or p.get("team_id") is None or p.get("age_group_id") is None:
            continue
        found.setdefault((p["team_id"], p["age_group_id"]), set()).add(conf["id"])
    out: dict[tuple[int, int], int | None] = {}
    for side, ids in found.items():
        ppp = [i for i in ids if is_ppp_conference(by_id[i])]
        if len(ppp) == 1:
            out[side] = ppp[0]
        elif not ppp and len(ids) == 1:
            out[side] = next(iter(ids))
        else:
            out[side] = None
    return out


def pathway_conferences(conferences: list[dict], ppp_placements: list[dict]) -> dict[int, int]:
    """``team_id`` -> the one Pro Player Pathway conference it is placed in, at any age.

    A team placed in two different Pathway conferences is left out rather
    than guessed.
    """
    ppp_ids = {c["id"] for c in conferences if is_ppp_conference(c)}
    found: dict[int, set[int]] = {}
    for p in ppp_placements:
        if p.get("division_id") in ppp_ids and p.get("team_id") is not None:
            found.setdefault(p["team_id"], set()).add(p["division_id"])
    return {team: next(iter(ids)) for team, ids in found.items() if len(ids) == 1}


def _side(row: dict, side: str) -> tuple[int, int] | None:
    team_id = row.get(f"{side}_team_id")
    age_id = row.get(f"{side}_age_group_id") or row.get("age_group_id")
    if team_id is None or age_id is None:
        return None
    return (team_id, age_id)


def _new_row(conf: dict) -> dict:
    return {
        "id": conf["id"],
        "name": conf.get("name"),
        "mp": 0,
        "w": 0,
        "d": 0,
        "l": 0,
        # Of the draws, those won / lost on penalties where the tournament
        # scores shootouts (SB-2122); always 0 elsewhere.
        "sw": 0,
        "sl": 0,
        "gf": 0,
        "ga": 0,
    }


def _shootout(row: dict, side: str) -> str | None:
    """``won`` / ``lost`` for ``side`` when a shootout settled this level match, else None.

    Both penalty scores, and not level, or it settled nothing: a level match
    with no shootout recorded is a draw, as the source reports it (SB-2122).
    """
    home, away = row.get("home_penalty_score"), row.get("away_penalty_score")
    if home is None or away is None or home == away or row.get("home_score") != row.get("away_score"):
        return None
    home_won = home > away
    return "won" if home_won == (side == "home") else "lost"


def _record(row: dict, scored: int, conceded: int, shootout: str | None = None) -> None:
    row["mp"] += 1
    row["gf"] += scored
    row["ga"] += conceded
    if scored > conceded:
        row["w"] += 1
    elif scored == conceded:
        # Level after regulation is a draw in D, as in the Flex standings;
        # a shootout only changes the points (SB-1027, SB-2122).
        row["d"] += 1
        if shootout == "won":
            row["sw"] += 1
        elif shootout == "lost":
            row["sl"] += 1
    else:
        row["l"] += 1


def _finish(row: dict) -> dict:
    # Every draw is worth POINTS_DRAW; a shootout win adds the difference.
    pts = row["w"] * POINTS_WIN + row["d"] * POINTS_DRAW + row["sw"] * (POINTS_SHOOTOUT_WIN - POINTS_DRAW)
    return {
        **row,
        "gd": row["gf"] - row["ga"],
        "pts": pts,
        # No matches is no rate, not a rate of zero.
        "ppg": round(pts / row["mp"], 2) if row["mp"] else None,
    }


def rows_through(rows: list[dict], through: str | None) -> list[dict]:
    """The match rows played on or before ``through`` (``YYYY-MM-DD``), SB-2112.

    None keeps every row: the table as it stands now. With a day, a match
    after it is left out entirely, from the table and from ``coverage``
    alike, so a table "after Day 1" states Day 1's denominator. A row with no
    date cannot be placed on a day and is left out too.
    """
    if not through:
        return list(rows)
    return [r for r in rows if r.get("match_date") and str(r["match_date"])[:10] <= through]


def main_event_start(rows: list[dict]) -> str | None:
    """An age group's Day 1 at a tournament: its first day with a non-qualifier match (SB-2115).

    Fest staggers its age groups and runs the GA Cup qualifier before the main
    event (U15 2026: qualifier Dec 8-9, main event from Dec 10), so neither the
    tournament's start date nor the first match of any kind is Day 1. None when
    there is no such match: days then show as dates only.
    """
    days = [str(r["match_date"])[:10] for r in rows if r.get("match_date") and not is_qualifier(r)]
    return min(days) if days else None


def tournament_day(start_date: str | None, day: str | None) -> int | None:
    """Day ``day`` is, counting ``start_date`` as Day 1 (SB-2112).

    None when either is missing or not a date, or the day is before the start
    (a qualifier day before the main event): a card then names the date alone
    rather than a wrong day number.
    """
    from datetime import date

    try:
        n = (date.fromisoformat(str(day)[:10]) - date.fromisoformat(str(start_date)[:10])).days + 1
    except (TypeError, ValueError):
        return None
    return n if n >= 1 else None


def result_days(rows: list[dict], start_date: str | None = None) -> list[dict]:
    """Each day with at least one counted result, oldest first (SB-2112).

    The days a table can be shown "after", as ``{date, day}``: ``day`` is the
    tournament's own numbering (Day 1, Day 2), None when it is not known. A
    result is a counted status with both scores, as in the table itself.
    """
    days = {
        str(r["match_date"])[:10]
        for r in rows
        if r.get("match_date")
        and r.get("match_status") in COUNTED_STATUSES
        and r.get("home_score") is not None
        and r.get("away_score") is not None
    }
    return [{"date": d, "day": tournament_day(start_date, d)} for d in sorted(days)]


def _sort_key(row: dict):
    ppg = row["ppg"]
    return (ppg is None, -(ppg or 0), -row["pts"], -row["gd"], -row["gf"], (row["name"] or "").casefold(), row["id"])


def build_conference_standings(
    rows: list[dict],
    conferences: list[dict],
    placements: list[dict],
    league: str,
    ppp_placements: list[dict] | None = None,
    shootout_points: bool = False,
) -> dict:
    """The selected league's conferences as a standings table, with its coverage.

    ``rows`` are match rows with both sides, both scores, ``match_status`` and
    ``tournament_group``. Returns ``{league, label, conferences, coverage}``:

    - ``conferences``: every conference of ``league`` with a team in these
      matches, sorted by points per game. One with teams but no counted
      match yet has ``mp`` 0 and ``ppg`` None.
    - ``coverage``: of the finished matches with a side in ``league``
      (``total``), how many the table counts and why the rest are left out:
      ``same_conference``, ``other_league`` (the opponent plays for another
      league's conference), ``unplaced`` (a side in no conference, or in two);
      plus ``to_play``, matches between two of the league's conferences not
      finished yet.

    GA Cup qualifier matches count (SB-1988). In one, a side whose team
    ``ppp_placements`` put in a Pro Player Pathway conference at any age plays
    for that conference — the U15 qualifier is pro academies, which have no
    conference at U15; every other side plays for its own conference.

    ``shootout_points`` is the tournament's flag (SB-2122, MLS NEXT Fest): a
    level match with both penalty scores is then worth 2 to the shootout's
    winner and 1 to its loser, counted in ``d`` and in ``sw`` / ``sl``. A
    level match with no shootout is a draw either way. The payload echoes the
    flag so the table can say why its points are not 3 / 1.
    """
    league_of = {c["id"]: conference_league(c) for c in conferences}
    by_id = {c["id"]: c for c in conferences}
    plays_for = side_conferences(conferences, placements)
    pathway = pathway_conferences(conferences, ppp_placements or [])

    def conference_of(row: dict, side: str) -> int | None:
        key = _side(row, side)
        if key is None:
            return None
        if is_qualifier(row) and key[0] in pathway:
            return pathway[key[0]]
        return plays_for.get(key)

    table: dict[int, dict] = {}
    coverage = {
        "counted": 0,
        "total": 0,
        "same_conference": 0,
        "other_league": 0,
        "unplaced": 0,
        "to_play": 0,
    }

    for row in rows:
        confs = [conference_of(row, "home"), conference_of(row, "away")]
        in_league = [c is not None and league_of.get(c) == league for c in confs]
        if not any(in_league):
            continue

        # A conference is listed once any of its teams plays, counted or not.
        for conf_id, mine in zip(confs, in_league, strict=True):
            if mine and conf_id not in table:
                table[conf_id] = _new_row(by_id[conf_id])

        status = row.get("match_status")
        finished = (
            status in COUNTED_STATUSES and row.get("home_score") is not None and row.get("away_score") is not None
        )
        countable = all(in_league) and confs[0] != confs[1]

        if not finished:
            if countable and status in _TO_PLAY_STATUSES:
                coverage["to_play"] += 1
            continue

        coverage["total"] += 1
        if None in confs:
            coverage["unplaced"] += 1
        elif not all(in_league):
            coverage["other_league"] += 1
        elif confs[0] == confs[1]:
            coverage["same_conference"] += 1
        else:
            coverage["counted"] += 1
            home, away = int(row["home_score"]), int(row["away_score"])
            _record(table[confs[0]], home, away, _shootout(row, "home") if shootout_points else None)
            _record(table[confs[1]], away, home, _shootout(row, "away") if shootout_points else None)

    standings = sorted((_finish(r) for r in table.values()), key=_sort_key)
    return {
        "league": league,
        "label": LEAGUE_LABELS[league],
        "conferences": standings,
        "coverage": coverage,
        "shootout_points": shootout_points,
    }


def team_conference_id(
    conferences: list[dict], placements: list[dict], team_id: int, age_group_id: int | None
) -> int | None:
    """The conference one team plays for at an age group, for highlighting; None when unknown."""
    if age_group_id is None:
        return None
    return side_conferences(conferences, placements).get((team_id, age_group_id))
