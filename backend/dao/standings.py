"""
Pure functions for league standings calculation.

This module contains pure functions with no external dependencies,
making them trivially testable without mocking.

These functions are used by MatchDAO.get_league_table() but can be
unit tested independently.
"""

from collections import defaultdict
from datetime import date
from fractions import Fraction
from operator import itemgetter
from typing import Any


def filter_completed_matches(matches: list[dict]) -> list[dict]:
    """
    Filter matches to only include completed ones.

    Uses match_status field if available, otherwise falls back to
    date-based logic for backwards compatibility.

    Args:
        matches: List of match dictionaries from database

    Returns:
        List of completed matches only
    """
    played_matches = []
    for match in matches:
        match_status = match.get("match_status")
        if match_status:
            # Use match_status field if available
            if match_status in ("completed", "forfeit"):
                played_matches.append(match)
        else:
            # Fallback to date-based logic for backwards compatibility
            match_date_str = match.get("match_date")
            if match_date_str:
                match_date = date.fromisoformat(match_date_str)
                if match_date <= date.today():
                    played_matches.append(match)
    return played_matches


def filter_matches_in_division(matches: list[dict], division_id: int) -> list[dict]:
    """
    Filter matches to those filed to a division — `matches.division_id`.

    This used to ask a different question: whether *both teams* carried that
    `teams.division_id`. That reading was wrong twice over (SB-835).

    A Flex bracket's participants are Homegrown teams — every one of them has
    its Homegrown division_id — so the teams test kept 0 of 68 Flex matches and
    every Flex standings table came back empty.

    And `teams.division_id` is a single value per team row, while a club plays
    different divisions at different age groups. In 2025-2026 that quietly
    dropped 88 New England U14 League matches whose teams are recorded under
    Northeast. It is also a *current* value being applied to *historical*
    matches, so a team moving divisions rewrites old tables.

    The match knows which division it was played in. Ask the match.
    """
    return [m for m in matches if m.get("division_id") == division_id]


def filter_by_match_type(matches: list[dict], match_type: str) -> list[dict]:
    """
    Filter matches by match type name.

    Args:
        matches: List of match dictionaries
        match_type: Match type name to filter by (e.g., "League")

    Returns:
        List of matches with the specified match type
    """
    return [m for m in matches if m.get("match_type", {}).get("name") == match_type]


def filter_by_match_types(matches: list[dict], names: set[str] | None) -> list[dict]:
    """
    Keep matches in any of the named competitions. None keeps every one.

    The singular version has no way to ask for "every competition", which is
    why there was no combined table at all (SB-834). None is the pass-through
    rather than a sentinel string, so a caller cannot spell it wrong.
    """
    if names is None:
        return list(matches)
    return [m for m in matches if (m.get("match_type") or {}).get("name") in names]


def teams_in_division(matches: list[dict], division_id: int) -> set[int]:
    """
    The team ids that make up a division's table.

    A team is in the table because it played matches filed to the division.
    For a Homegrown division that means its League matches: its Flex matches
    carry the Flex bracket's division_id and do not, on their own, put a team
    in the Homegrown table.
    """
    team_ids: set[int] = set()
    for match in filter_matches_in_division(matches, division_id):
        for side in ("home_team", "away_team"):
            team_id = (match.get(side) or {}).get("id")
            if team_id is not None:
                team_ids.add(team_id)
    return team_ids


def filter_matches_involving(matches: list[dict], team_ids: set[int]) -> list[dict]:
    """Matches with at least one of these teams in them."""
    kept = []
    for match in matches:
        home_id = (match.get("home_team") or {}).get("id")
        away_id = (match.get("away_team") or {}).get("id")
        if home_id in team_ids or away_id in team_ids:
            kept.append(match)
    return kept


def count_outside_table_opponents(matches: list[dict], team_ids: set[int]) -> tuple[int, int]:
    """
    How much of this table is played against teams that are not in it.

    Returns (matches_against_outsiders, distinct_outsiders).

    This is the combined view's denominator, and it is part of the feature
    rather than a footnote. Flex brackets cut across Homegrown divisions, so a
    team's combined points include results against opponents the table does not
    list — that is a record, not a standing, and per CLAUDE.md a cross-team
    statistic ships with its coverage or it does not ship.
    """
    outsiders: set[int] = set()
    count = 0
    for match in matches:
        home_id = (match.get("home_team") or {}).get("id")
        away_id = (match.get("away_team") or {}).get("id")
        for team_id in (home_id, away_id):
            if team_id is not None and team_id not in team_ids:
                outsiders.add(team_id)
                count += 1
                break
    return count, len(outsiders)


def awards_shootout_points(match: dict) -> bool:
    """
    Does this match's competition score a penalty shootout?

    Read from `match_types.shootout_points`, joined onto the match — never
    from the competition's name, and never from whether a shootout happens to
    be recorded. Tournament matches record shootouts too, and there they are
    knockout progression, not table points (SB-1027) — unless the match's
    tournament says otherwise: `tournaments.shootout_points`, joined as
    `tournament` (MLS NEXT Fest, SB-2122). A missing key reads as off.
    """
    if (match.get("match_type") or {}).get("shootout_points"):
        return True
    return bool((match.get("tournament") or {}).get("shootout_points"))


def shootout_result(match: dict) -> str | None:
    """
    Which side won the shootout: "home", "away", or None.

    None covers every case in which no shootout decided anything: the match
    was not level after regulation, its competition does not score
    shootouts, or the shootout scores are absent or themselves level. A Flex
    match level after regulation with no shootout recorded is scored as a
    plain draw — absent data is not a shootout loss for either side.
    """
    if not awards_shootout_points(match):
        return None
    if match.get("home_score") != match.get("away_score"):
        return None
    home_pens = match.get("home_penalty_score")
    away_pens = match.get("away_penalty_score")
    if home_pens is None or away_pens is None or home_pens == away_pens:
        return None
    return "home" if home_pens > away_pens else "away"


def shootout_competitions(matches: list[dict]) -> list[str]:
    """The competitions among these matches whose shootouts are worth points."""
    names: set[str] = set()
    for m in matches:
        if not awards_shootout_points(m):
            continue
        match_type = m.get("match_type") or {}
        # A tournament that scores shootouts under a competition that does not
        # ("Tournament") is named itself: the competition's name would claim
        # the rule for every tournament (SB-2122).
        owner = match_type if match_type.get("shootout_points") else (m.get("tournament") or {})
        name = owner.get("name")
        if name:
            names.add(name)
    return sorted(names)


def calculate_standings(matches: list[dict], only_team_ids: set[int] | None = None) -> list[dict]:
    """
    Calculate league standings from a list of completed matches.

    This is a pure function with no external dependencies.
    It expects matches that have already been filtered to only include
    completed matches with scores.

    Args:
        matches: List of match dictionaries, each containing:
            - home_team: dict with "name" key
            - away_team: dict with "name" key
            - home_score: int or None
            - away_score: int or None
            - match_type: dict with "name" and "shootout_points" keys
            - tournament: optional dict with a "shootout_points" key (SB-2122)
            - home_penalty_score / away_penalty_score: int or None

    Returns:
        List of team standings in MLS NEXT order: points per match first,
        then the official tiebreaks (see rank_table). Ranking by total
        points misleads when teams have played different numbers of games,
        as they do across League and Flex (SB-1623).

        Each standing contains:
        - team: Team name
        - played: Matches played
        - wins: Regulation wins
        - draws: Matches level after regulation, shootout or not
        - losses: Regulation losses
        - shootout_wins / shootout_losses: how many of the draws were
          settled on penalties, and which way — the reader's way of seeing
          why 1W 2D can be worth 7
        - goals_for: Goals scored (regulation only; shootout kicks are not goals)
        - goals_against: Goals conceded
        - goal_difference: goals_for - goals_against
        - points: Total points
        - points_per_match, gd_per_match, gf_per_match, ga_per_match:
          per match played, to 2 decimals (see per_match_stats)

    Business Rules:
        - Win = 3 points
        - Loss = 0 points
        - Draw = 1 point each — unless the competition scores shootouts
          (`match_types.shootout_points`, MLS NEXT Flex), in which case the
          shootout winner takes 2 and the loser 1. The rule belongs to the
          competition, not the match, so a combined table can hold a League
          draw at 1-1 and a Flex shootout at 2-1 side by side (SB-1027).
          A tournament can carry the rule too (`tournaments.shootout_points`,
          MLS NEXT Fest, SB-2122).
        - Matches without scores are skipped

    only_team_ids restricts which teams get a *row*, without discarding the
    match. The combined qualifying table needs exactly that: a team's Flex
    results count towards its points even when the opponent sits outside the
    division, and that opponent must not appear as a row — it has not played
    the rest of the table (SB-834). None means every team gets a row.
    """
    standings: dict[str, dict[str, Any]] = defaultdict(
        lambda: {
            "played": 0,
            "wins": 0,
            "draws": 0,
            "losses": 0,
            "shootout_wins": 0,
            "shootout_losses": 0,
            "goals_for": 0,
            "goals_against": 0,
            "goal_difference": 0,
            "points": 0,
            "logo_url": None,
            "team_id": None,
            "club_id": None,
        }
    )

    def record(team: dict, goals_for: int, goals_against: int, shootout: str | None) -> None:
        """Fold one team's side of one result into its row.

        `shootout` is "won", "lost" or None for this side.
        """
        row = standings[team["name"]]

        if row["team_id"] is None:
            row["team_id"] = team.get("id")

        club = team.get("club") or {}
        if not row["logo_url"]:
            row["logo_url"] = club.get("logo_url")
        if row["club_id"] is None:
            row["club_id"] = club.get("id")

        row["played"] += 1
        row["goals_for"] += goals_for
        row["goals_against"] += goals_against

        if goals_for > goals_against:
            row["wins"] += 1
            row["points"] += 3
        elif goals_for < goals_against:
            row["losses"] += 1
        elif shootout == "won":
            row["draws"] += 1
            row["shootout_wins"] += 1
            row["points"] += 2
        elif shootout == "lost":
            row["draws"] += 1
            row["shootout_losses"] += 1
            row["points"] += 1
        else:
            row["draws"] += 1
            row["points"] += 1

    def in_table(team: dict) -> bool:
        return only_team_ids is None or team.get("id") in only_team_ids

    # Inputs to the tiebreaks: points each team took from each opponent, and
    # each team's home and away (goals for, goals against) results.
    h2h: dict[tuple[str, str], int] = defaultdict(int)
    venue: dict[str, dict[str, list[tuple[int, int]]]] = defaultdict(lambda: {"home": [], "away": []})

    for match in matches:
        home = match["home_team"]
        away = match["away_team"]
        home_score = match.get("home_score")
        away_score = match.get("away_score")

        # Skip matches without scores
        if home_score is None or away_score is None:
            continue

        winner = shootout_result(match)
        home_shootout = away_shootout = None
        if winner == "home":
            home_shootout, away_shootout = "won", "lost"
        elif winner == "away":
            home_shootout, away_shootout = "lost", "won"

        if in_table(home):
            record(home, home_score, away_score, home_shootout)
        if in_table(away):
            record(away, away_score, home_score, away_shootout)

        if in_table(home):
            venue[home["name"]]["home"].append((home_score, away_score))
        if in_table(away):
            venue[away["name"]]["away"].append((away_score, home_score))
        if in_table(home) and in_table(away):
            h2h[(home["name"], away["name"])] += _points(home_score, away_score, home_shootout)
            h2h[(away["name"], home["name"])] += _points(away_score, home_score, away_shootout)

    # Convert to list and calculate goal difference
    table = []
    for team, stats in standings.items():
        stats["goal_difference"] = stats["goals_for"] - stats["goals_against"]
        stats["team"] = team
        stats.update(per_match_stats(stats))
        table.append(stats)

    return rank_table(table, h2h, venue)


def _points(goals_for: int, goals_against: int, shootout: str | None) -> int:
    """One side's points from one result, by the same rules as record()."""
    if goals_for > goals_against:
        return 3
    if goals_for < goals_against:
        return 0
    return 2 if shootout == "won" else 1


def per_match_stats(row: dict) -> dict[str, float | None]:
    """
    Points, goal difference, goals for and goals against per match played.

    Rounded to 2 decimals for display; ranking uses exact fractions, never
    these. None when the team has not played: a missing rate is not a rate
    of zero.
    """
    played = row["played"]
    if not played:
        return dict.fromkeys(PER_MATCH_FIELDS)
    return {
        "points_per_match": round(row["points"] / played, 2),
        "gd_per_match": round(row["goal_difference"] / played, 2),
        "gf_per_match": round(row["goals_for"] / played, 2),
        "ga_per_match": round(row["goals_against"] / played, 2),
    }


PER_MATCH_FIELDS = ("points_per_match", "gd_per_match", "gf_per_match", "ga_per_match")


def _rate(total: int, played: int) -> Fraction:
    return Fraction(total, played) if played else Fraction(0)


def _venue_rates(results: list[tuple[int, int]]) -> tuple[Fraction, Fraction]:
    """Goal difference and goals for per match, over home or away results."""
    n = len(results)
    return (
        _rate(sum(gf - ga for gf, ga in results), n),
        _rate(sum(gf for gf, _ in results), n),
    )


def rank_table(
    table: list[dict],
    h2h: dict[tuple[str, str], int] | None = None,
    venue: dict[str, dict[str, list[tuple[int, int]]]] | None = None,
) -> list[dict]:
    """
    Order a table the way MLS NEXT ranks one (2026-27 rules, XIII.l).

    1. Points per match.
    2. Head-to-head points, only when exactly two clubs are level. In a
       tie of three or more it is skipped and never comes back.
    3. Wins per match (regulation wins: a Flex shootout win is a draw).
    4. Goal difference per match.
    5. Goals for per match.
    6. Away goal difference per match, then away goals for per match.
    7. Home goal difference per match, then home goals for per match.

    The rules then use disciplinary points and a coin toss. MT records
    neither, so a tie that survives all of the above falls back to team
    name, which keeps the order stable. Teams with no games sort last.

    h2h maps (team, opponent) to the points the team took from that
    opponent; venue maps team to its home and away (gf, ga) results. Both
    come from calculate_standings(); without them those steps are skipped.
    """
    h2h = h2h or {}
    venue = venue or {}

    def key(row: dict) -> tuple:
        played = row["played"]
        sides = venue.get(row["team"], {})
        away_gd, away_gf = _venue_rates(sides.get("away", []))
        home_gd, home_gf = _venue_rates(sides.get("home", []))
        return (
            played > 0,
            _rate(row["wins"], played),
            _rate(row["goal_difference"], played),
            _rate(row["goals_for"], played),
            away_gd,
            away_gf,
            home_gd,
            home_gf,
        )

    groups: dict[tuple[bool, Fraction], list[dict]] = defaultdict(list)
    for row in table:
        groups[(row["played"] > 0, _rate(row["points"], row["played"]))].append(row)

    ranked: list[dict] = []
    for _, group in sorted(groups.items(), key=itemgetter(0), reverse=True):
        group.sort(key=itemgetter("team"))  # last resort: name, ascending
        group.sort(key=key, reverse=True)
        if len(group) == 2:
            first, second = group
            mine = h2h.get((first["team"], second["team"]), 0)
            theirs = h2h.get((second["team"], first["team"]), 0)
            if theirs > mine:
                group.reverse()
        ranked.extend(group)
    return ranked


def get_team_form(matches: list[dict], last_n: int = 5) -> dict[str, list[str]]:
    """
    Calculate recent form (W/D/L) for each team from completed matches.

    Args:
        matches: List of completed match dicts with scores and match_date
        last_n: Number of recent results to return (default 5)

    Returns:
        Dict mapping team name to list of results, most recent last.
        e.g. {"Northeast IFA": ["W", "L", "D", "W", "W"]}
    """
    # Build per-team results ordered by match_date
    team_results: dict[str, list[tuple[str, str]]] = defaultdict(list)

    for match in matches:
        home_team = match["home_team"]["name"]
        away_team = match["away_team"]["name"]
        home_score = match.get("home_score")
        away_score = match.get("away_score")
        match_date = match.get("match_date", "")

        if home_score is None or away_score is None:
            continue

        if home_score > away_score:
            team_results[home_team].append((match_date, "W"))
            team_results[away_team].append((match_date, "L"))
        elif away_score > home_score:
            team_results[home_team].append((match_date, "L"))
            team_results[away_team].append((match_date, "W"))
        else:
            team_results[home_team].append((match_date, "D"))
            team_results[away_team].append((match_date, "D"))

    # Sort by date and take last N
    form: dict[str, list[str]] = {}
    for team, results in team_results.items():
        results.sort(key=itemgetter(0))
        form[team] = [r for _, r in results[-last_n:]]

    return form


def calculate_position_movement(
    current_matches: list[dict],
    only_team_ids: set[int] | None = None,
) -> dict[str, int]:
    """
    Calculate position change for each team by comparing standings
    with and without the most recent match day's results.

    Args:
        current_matches: All completed matches (with scores and match_date)

    Returns:
        Dict mapping team name to position change (positive = moved up,
        negative = moved down, 0 = unchanged). Teams with no previous
        position (first match day) get 0.
    """
    # Find distinct match dates
    match_dates = set()
    for match in current_matches:
        md = match.get("match_date")
        if md and match.get("home_score") is not None:
            match_dates.add(md)

    if len(match_dates) < 2:
        # Only one match day — no previous standings to compare
        return {}

    latest_date = max(match_dates)

    # Previous standings: exclude the latest match day
    previous_matches = [m for m in current_matches if m.get("match_date") != latest_date]
    previous_table = calculate_standings(previous_matches, only_team_ids)

    # Build position maps (1-indexed)
    previous_positions = {row["team"]: i + 1 for i, row in enumerate(previous_table)}

    current_table = calculate_standings(current_matches, only_team_ids)
    current_positions = {row["team"]: i + 1 for i, row in enumerate(current_table)}

    # Calculate movement: previous - current (positive = moved up)
    movement: dict[str, int] = {}
    for team, current_pos in current_positions.items():
        previous_pos = previous_positions.get(team)
        if previous_pos is None:
            # New team (first match day for them)
            movement[team] = 0
        else:
            movement[team] = previous_pos - current_pos

    return movement


def calculate_standings_with_extras(matches: list[dict], only_team_ids: set[int] | None = None) -> list[dict]:
    """
    Calculate standings enriched with position movement and recent form.

    Wraps calculate_standings() and adds:
        - form: list of last 5 results (e.g. ["W", "D", "L", "W", "W"])
        - position_change: int (positive = moved up, negative = down, 0 = same)

    Args:
        matches: List of completed match dicts

    Returns:
        Same as calculate_standings() but each row also has 'form' and
        'position_change' keys.
    """
    table = calculate_standings(matches, only_team_ids)
    form = get_team_form(matches)
    movement = calculate_position_movement(matches, only_team_ids)

    for row in table:
        team = row["team"]
        row["form"] = form.get(team, [])
        row["position_change"] = movement.get(team, 0)

    return table
