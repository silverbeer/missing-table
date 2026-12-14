"""Live penalty shootouts (SB-2127): who may go to pens, and the running score.

Pure functions, no I/O, so the rules are tested without a database.
"""

from __future__ import annotations

from dao.standings import awards_shootout_points

# Kicks per side before sudden death when the scorer does not say (SB-2127).
# Youth formats vary: MLS NEXT Fest ran best of 3 at U15 and best of 5 at U16.
DEFAULT_SHOOTOUT_BEST_OF = 5


def shootout_eligible(match: dict) -> bool:
    """Can a level match in this competition be settled on penalties?

    - Flex: its match type scores shootouts (``match_types.shootout_points``).
    - A tournament that scores level games on PKs (``tournaments.shootout_points``,
      MLS NEXT Fest).
    - Any tournament knockout round: a bracket tie has to produce a winner.
    - League play never: a draw is a result.

    ``match`` carries ``match_type`` and ``tournament`` dicts as joined by
    ``get_live_match_state``, plus ``tournament_id`` and ``tournament_round``.
    """
    if awards_shootout_points(match):
        return True
    if not match.get("tournament_id"):
        return False
    tournament_round = (match.get("tournament_round") or "").strip().lower()
    return bool(tournament_round) and tournament_round != "group_stage"


def shootout_tally(kicks: list[dict], home_team_id: int, away_team_id: int) -> tuple[int, int]:
    """Kicks scored per side, (home, away), from non-deleted penalty_kick events."""
    home = away = 0
    for kick in kicks:
        if kick.get("is_deleted") or kick.get("event_type") != "penalty_kick":
            continue
        if not kick.get("penalty_scored"):
            continue
        if kick.get("team_id") == home_team_id:
            home += 1
        elif kick.get("team_id") == away_team_id:
            away += 1
    return home, away


def shootout_winner(
    kicks: list[dict], home_team_id: int, away_team_id: int, best_of: int | None
) -> str | None:
    """'home' or 'away' once the shootout is decided, else None.

    Within the first ``best_of`` kicks each, it is decided as soon as one side
    cannot catch up with the kicks it has left (best of 3: 3-1 after five
    kicks). After that it is sudden death: decided when both sides have taken
    the same number of kicks and the score is not level.
    """
    best_of = best_of or DEFAULT_SHOOTOUT_BEST_OF
    taken = {"home": 0, "away": 0}
    scored = {"home": 0, "away": 0}
    for kick in kicks:
        if kick.get("is_deleted") or kick.get("event_type") != "penalty_kick":
            continue
        if kick.get("team_id") == home_team_id:
            side = "home"
        elif kick.get("team_id") == away_team_id:
            side = "away"
        else:
            continue
        taken[side] += 1
        scored[side] += 1 if kick.get("penalty_scored") else 0

    if taken["home"] <= best_of and taken["away"] <= best_of:
        if scored["home"] > scored["away"] + (best_of - taken["away"]):
            return "home"
        if scored["away"] > scored["home"] + (best_of - taken["home"]):
            return "away"
        return None
    if taken["home"] == taken["away"] and scored["home"] != scored["away"]:
        return "home" if scored["home"] > scored["away"] else "away"
    return None


def start_shootout_refusal(match: dict) -> str | None:
    """Why this match cannot go to penalties now, or None when it can.

    ``match`` is the live state from ``get_live_match_state``, which carries
    ``shootout_eligible`` already worked out.
    """
    if not match.get("kickoff_time"):
        return "The match has not kicked off."
    if match.get("match_end_time") or match.get("match_status") == "completed":
        return "The match has ended. Reopen it before starting a shootout."
    if (match.get("home_score") or 0) != (match.get("away_score") or 0):
        return "A shootout needs a level score."
    if not match.get("shootout_eligible"):
        return "This competition does not settle draws on penalties."
    return None


def recorded_shootout_refusal(
    match: dict, kicks: list[dict], best_of: int
) -> str | None:
    """Why these kicks cannot be recorded on a finished match, or None (SB-2129).

    For a shootout taken before it could be scored live: the match is over,
    so the kicks arrive all at once. ``match`` is the live state from
    ``get_live_match_state``; ``kicks`` are ``{team_id, penalty_scored}`` in
    the order taken.

    The kicks must replay to a decided shootout with nothing after the
    decision, and they must agree with any shootout result already recorded:
    attribution never rewrites a result (CLAUDE.md rule 5).
    """
    if not (match.get("match_end_time") or match.get("match_status") == "completed"):
        return "The match has not finished. Score a shootout in progress from the live scorer."
    home_score, away_score = match.get("home_score"), match.get("away_score")
    if home_score is None or away_score is None or home_score != away_score:
        return "A shootout needs a level score."
    if not match.get("shootout_eligible"):
        return "This competition does not settle draws on penalties."
    if not kicks:
        return "No kicks given."

    home_id, away_id = match.get("home_team_id"), match.get("away_team_id")
    replayed: list[dict] = []
    for number, kick in enumerate(kicks, start=1):
        if kick.get("team_id") not in (home_id, away_id):
            return f"Kick {number}: the team is not in this match."
        if shootout_winner(replayed, home_id, away_id, best_of):
            return f"Kick {number} comes after the shootout was already decided."
        replayed.append({**kick, "event_type": "penalty_kick"})
    if not shootout_winner(replayed, home_id, away_id, best_of):
        return "These kicks do not decide the shootout."

    home_pens, away_pens = shootout_tally(replayed, home_id, away_id)
    recorded = (match.get("home_penalty_score"), match.get("away_penalty_score"))
    if recorded != (None, None) and recorded != (home_pens, away_pens):
        return (
            f"The kicks make it {home_pens}-{away_pens} on penalties, but the match "
            f"records {recorded[0]}-{recorded[1]}. Correct the result first."
        )
    return None
