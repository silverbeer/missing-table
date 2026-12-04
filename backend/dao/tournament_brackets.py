"""A tournament's knockout brackets (SB-1986).

A bracket is one ``tournament_group`` in one age group whose matches are on
knockout rounds — "AD · Cup Bracket A" at U17, "GA Cup Qualifier Bracket C"
at U16. A large tournament cannot hold every match in the browser, so the
page lists its brackets here and then loads one bracket's matches at a time.

Pure: match rows in, options out.
"""

from __future__ import annotations

import re

# The rounds of a knockout tree, earliest first. Mirrors KNOCKOUT_ROUND_ORDER
# in frontend/src/utils/tournamentRounds.js.
KNOCKOUT_ROUNDS = ("round_of_32", "round_of_16", "quarterfinal", "semifinal", "third_place", "final")
_RANK = {key: i for i, key in enumerate(KNOCKOUT_ROUNDS)}


def _natural_key(text: str | None) -> list:
    return [int(part) if part.isdigit() else part.casefold() for part in re.split(r"(\d+)", text or "")]


def _side_age(row: dict, side: str) -> int | None:
    return row.get(f"{side}_age_group_id") or row.get("age_group_id")


def build_bracket_options(rows: list[dict]) -> list[dict]:
    """``[{age_group_id, group, rounds, first_round, matches, team_ids}]``, one per bracket.

    ``rounds`` are the knockout rounds it has matches on, earliest first;
    ``first_round`` the earliest — how wide the tree is drawn. ``team_ids``
    are the teams on either side of any of its matches, so the page can open
    the bracket the viewer's team is in. A group whose matches are not on
    knockout rounds (a showcase, a group stage) is not a bracket; neither is
    a knockout match with no group, which the page could not ask for alone.
    Ordered by age group, then group naturally.
    """
    acc: dict[tuple[int, str], dict] = {}
    for row in rows:
        round_key = row.get("tournament_round")
        group = (row.get("tournament_group") or "").strip()
        age_id = row.get("age_group_id")
        if round_key not in _RANK or not group or age_id is None:
            continue
        entry = acc.setdefault((age_id, group), {"rounds": set(), "matches": 0, "team_ids": set()})
        entry["rounds"].add(round_key)
        entry["matches"] += 1
        for side in ("home", "away"):
            team_id = row.get(f"{side}_team_id")
            if team_id is not None and _side_age(row, side) is not None:
                entry["team_ids"].add(team_id)

    options = []
    for (age_id, group), entry in acc.items():
        rounds = sorted(entry["rounds"], key=_RANK.__getitem__)
        options.append(
            {
                "age_group_id": age_id,
                # The stored group: what the matches endpoint's ``group=`` takes.
                "group": group,
                "rounds": rounds,
                "first_round": rounds[0],
                "matches": entry["matches"],
                "team_ids": sorted(entry["team_ids"]),
            }
        )
    options.sort(key=lambda o: (o["age_group_id"], _natural_key(o["group"])))
    return options
