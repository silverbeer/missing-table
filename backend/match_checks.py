"""Checks on a live-scored match, shown to the scorer as warnings (SB-2204).

Pure: no database. Each rule is a small function from a team's facts to one
warning or None, listed in KICKOFF_RULES or FULL_TIME_RULES. To add a check,
write the rule and list it; the endpoint and the clients need no change.

Warnings inform, they never block: the scorer is pitch-side and may know
better. A fact nobody recorded gives no warning, because most teams have no
squad or lineup in MT and that is normal.

A warning is ``{code, team_id, team_name, message, players}``, with players as
``[{player_id, jersey_number, name}]`` (empty when the rule names nobody).
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from collections.abc import Callable, Iterable

KEEPER = "GK"
_TEAM_SIZE = {"futsal": 5}

KICKOFF = "kickoff"
FULL_TIME = "full_time"


def team_size(sport_type: str | None) -> int:
    """Players a side: 11, or 5 at futsal."""
    return _TEAM_SIZE.get(sport_type or "", 11)


def stage(match: dict) -> str | None:
    """Which checks apply to a match now; None while it is being played.

    A finished match is checked only if it was live scored: without a kick-off
    on the clock there is no timeline for minutes to be wrong against.
    """
    if match.get("match_status") == "completed":
        return FULL_TIME if match.get("kickoff_time") else None
    if match.get("kickoff_time") or match.get("match_status") == "forfeit":
        return None
    return KICKOFF


@dataclass(frozen=True)
class KickoffFacts:
    """One team before kick-off."""

    team_id: int
    team_name: str
    size: int
    has_squad: bool = False
    # Saved lineup positions, [{position, player_id}]; None when none is saved.
    lineup: list[dict] | None = None
    # The suspension-risk answer: {previous_match, players} (SB-2116).
    suspension_risk: dict = field(default_factory=dict)

    @property
    def starters(self) -> list[dict]:
        return [p for p in self.lineup or [] if p.get("player_id")]


@dataclass(frozen=True)
class FullTimeFacts:
    """One team after a live-scored match."""

    team_id: int
    team_name: str
    size: int
    match_minutes: int
    # The squad for this age group, [{id, jersey_number, display_name}].
    squad: list[dict] = field(default_factory=list)
    # {player_id: minutes}; a player missing here has none.
    minutes: dict[int, int] = field(default_factory=dict)
    # Minutes played short after sendings-off.
    lost_to_reds: int = 0


Facts = KickoffFacts | FullTimeFacts


def _warning(facts: Facts, code: str, message: str, players: Iterable[dict] = ()) -> dict:
    return {
        "code": code,
        "team_id": facts.team_id,
        "team_name": facts.team_name,
        "message": message,
        "players": list(players),
    }


# --- Before kick-off ---


def no_lineup(facts: KickoffFacts) -> dict | None:
    """A team with a squad but no lineup: nobody would get an appearance."""
    if facts.starters or not facts.has_squad:
        return None
    return _warning(facts, "no_lineup", "No lineup saved, so no appearances or minutes will be recorded.")


def short_lineup(facts: KickoffFacts) -> dict | None:
    count = len({p["player_id"] for p in facts.starters})
    if not count or count >= facts.size:
        return None
    return _warning(facts, "short_lineup", f"Only {count} of {facts.size} players in the lineup.")


def no_keeper(facts: KickoffFacts) -> dict | None:
    if not facts.starters or any(p.get("position") == KEEPER for p in facts.starters):
        return None
    return _warning(facts, "no_keeper", "No goalkeeper in the lineup.")


def sent_off_last_match(facts: KickoffFacts) -> dict | None:
    """A starter who had a red last match. MT asks, it does not decide (SB-2116)."""
    starting = {p["player_id"] for p in facts.starters}
    flagged = [p for p in facts.suspension_risk.get("players") or [] if p["player_id"] in starting]
    if not flagged:
        return None
    opponent = (facts.suspension_risk.get("previous_match") or {}).get("opponent")
    return _warning(
        facts,
        "sent_off_last_match",
        f"Sent off last match{f' (vs {opponent})' if opponent else ''}. Check they can play:",
        [
            {"player_id": p["player_id"], "jersey_number": p.get("jersey_number"), "name": p.get("player_name")}
            for p in flagged
        ],
    )


# --- At full time ---


def no_minutes(facts: FullTimeFacts) -> dict | None:
    """Squad players with no minutes, once anyone on the team has some."""
    if not any(facts.minutes.values()):
        return None
    missing = [p for p in facts.squad if not facts.minutes.get(p["id"])]
    if not missing:
        return None
    return _warning(
        facts,
        "no_minutes",
        "No minutes recorded for:",
        [
            {"player_id": p["id"], "jersey_number": p.get("jersey_number"), "name": p.get("display_name")}
            for p in missing
        ],
    )


def minutes_total(facts: FullTimeFacts) -> dict | None:
    """Team minutes must be team size x match length, less time lost to reds."""
    actual = sum(facts.minutes.values())
    expected = facts.size * facts.match_minutes - facts.lost_to_reds
    if not actual or actual == expected:
        return None
    gap = abs(expected - actual)
    return _warning(
        facts,
        "minutes_total",
        f"Minutes don't add up: {actual} recorded, {expected} expected "
        f"({gap} {'missing' if actual < expected else 'too many'}).",
    )


KICKOFF_RULES: tuple[Callable[[KickoffFacts], dict | None], ...] = (
    no_lineup,
    short_lineup,
    no_keeper,
    sent_off_last_match,
)
FULL_TIME_RULES: tuple[Callable[[FullTimeFacts], dict | None], ...] = (no_minutes, minutes_total)


def run(rules: Iterable[Callable], teams: Iterable[Facts]) -> list[dict]:
    """Every warning the rules raise, team by team, in rule order."""
    return [w for facts in teams for rule in rules if (w := rule(facts))]
