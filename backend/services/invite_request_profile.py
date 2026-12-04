"""Who is asking for an invite (SB-2001). Pure: no database.

The public request form asks whether the requester is a player or a fan.
A player names one team exactly: age group, level and jersey number are
required, because a ``team_player`` invite needs all three. A fan may follow
one team (age group + level → ``team_fan``) or a whole club (neither →
``club_fan``), so both are optional.

Public copy says HG / AD, never the league's own words.
"""

from __future__ import annotations

import re

ROLES = ("player", "fan")
LEVELS = ("hg", "ad")
LEVEL_LABELS = {"hg": "HG", "ad": "AD"}
AGE_GROUP_PATTERN = re.compile(r"^U\d{2}$")
JERSEY_MIN, JERSEY_MAX = 0, 99


def profile_error(role: str | None, age_group: str | None, level: str | None, jersey_number: int | None) -> str | None:
    """The first thing wrong with a requester profile, in words, or None."""
    if role not in ROLES:
        return "Choose player or fan."
    if age_group is not None and not AGE_GROUP_PATTERN.match(age_group):
        return "Choose an age group."
    if level is not None and level not in LEVELS:
        return "Choose HG or AD."
    if jersey_number is not None and not JERSEY_MIN <= jersey_number <= JERSEY_MAX:
        return "Jersey number must be 0 to 99."
    if role == "player":
        if age_group is None:
            return "Players: choose an age group."
        if level is None:
            return "Players: choose HG or AD."
        if jersey_number is None:
            return "Players: enter a jersey number."
    elif jersey_number is not None:
        return "Only players have a jersey number."
    return None


def describe_requester(
    role: str | None, age_group: str | None, level: str | None, jersey_number: int | None
) -> str | None:
    """ "Player · U15 HG · #7", "Fan · U16 AD", "Fan". None when the role was never asked."""
    if role not in ROLES:
        return None
    team = " ".join(part for part in (age_group, LEVEL_LABELS.get(level or "")) if part)
    number = f"#{jersey_number}" if jersey_number is not None else None
    return " · ".join(part for part in (role.capitalize(), team, number) if part)
