"""Sendings-off and suspensions in live scoring (SB-2116).

Pure functions over match events; no database, so every rule is unit-tested
directly.

The rules:

- A second yellow in a match is a sending-off. It is recorded as a red card
  whose message says "2nd yellow", so the timeline, stats and minutes played
  (match_minutes.compute_minutes_played) all see a red.
- A sent-off player is off for the rest of the match: no substitution may
  bring him back on (rolling subs included) or replace him, so his team
  plays one short.
- A red can also mean missing the next match, but how many matches depends on
  the competition (a league: the next one; Fest and other tournaments: their
  own rules). MT does not decide: it lists who had a red in the team's
  previous match, and the scorer says whether each may play.

A player is identified by ``player_id`` when rostered, else by team and the
free-text name (SB-117: an opposing team may have no roster).
"""

from __future__ import annotations

import uuid
from typing import TYPE_CHECKING, Any

if TYPE_CHECKING:
    from collections.abc import Iterable

YELLOW = "yellow_card"
RED = "red_card"

# Namespace for the red a second yellow brings, derived from the yellow's own
# client_event_id: a replayed yellow finds the same red instead of a second.
_SECOND_YELLOW_NS = uuid.UUID("6f0b1d8e-2c43-4f5e-9a51-2b116d5e0f11")


def player_key(team_id: Any, player_id: Any, player_name: Any) -> tuple | None:
    """Who a card is for: the rostered id, else the team and the name as typed."""
    if player_id is not None:
        return ("id", int(player_id))
    name = " ".join(str(player_name or "").split()).casefold()
    if not name or team_id is None:
        return None
    return ("name", int(team_id), name)


def _event_key(event: dict) -> tuple | None:
    return player_key(event.get("team_id"), event.get("player_id"), event.get("player_name"))


def _live(events: Iterable[dict]) -> list[dict]:
    return [e for e in events or [] if not e.get("is_deleted")]


def card_counts(events: Iterable[dict], key: tuple | None) -> tuple[int, int]:
    """(yellows, reds) this player has had in the match so far."""
    if key is None:
        return 0, 0
    yellows = reds = 0
    for e in _live(events):
        if _event_key(e) != key:
            continue
        if e.get("event_type") == YELLOW:
            yellows += 1
        elif e.get("event_type") == RED:
            reds += 1
    return yellows, reds


def is_sent_off(events: Iterable[dict], key: tuple | None) -> bool:
    """A red, or two yellows, ends this player's match."""
    yellows, reds = card_counts(events, key)
    return reds > 0 or yellows >= 2


def sent_off_ids(events: Iterable[dict]) -> set[int]:
    """Rostered players sent off in the match so far."""
    keys = {_event_key(e) for e in _live(events) if e.get("event_type") in (YELLOW, RED)}
    return {k[1] for k in keys if k and k[0] == "id" and is_sent_off(events, k)}


def existing_red(events: Iterable[dict], key: tuple | None) -> dict | None:
    """The red already recorded for this player, if any (the first one)."""
    if key is None:
        return None
    return next((e for e in _live(events) if e.get("event_type") == RED and _event_key(e) == key), None)


def second_yellow_client_id(yellow_client_id: str | None) -> str | None:
    """The client_event_id of the red a second yellow brings; None without one."""
    if not yellow_client_id:
        return None
    return str(uuid.uuid5(_SECOND_YELLOW_NS, yellow_client_id))


def second_yellow_message(player_name: str) -> str:
    return f"RED CARD: {player_name} (2nd yellow)"


def substitution_refusal(events: Iterable[dict], player_in_id: int, player_out_id: int) -> str | None:
    """Why this substitution may not happen, or None when it may.

    A sent-off player can neither come back on nor be replaced: his team plays
    one short for the rest of the match.
    """
    gone = sent_off_ids(events)
    if player_in_id in gone:
        return "That player was sent off and can't come back on."
    if player_out_id in gone:
        return "That player was sent off: he can't be substituted, and his team plays one short."
    return None


def red_carded_players(events: Iterable[dict], team_id: int) -> list[dict]:
    """Rostered players of ``team_id`` sent off in a match: ``[{player_id, player_name}]``.

    A second yellow with no red recorded (data from before SB-2116) counts too.
    In order of the first card.
    """
    team_events = [e for e in _live(events) if e.get("team_id") == team_id]
    out: list[dict] = []
    seen: set[int] = set()
    for e in team_events:
        pid = e.get("player_id")
        if pid is None or pid in seen or e.get("event_type") not in (YELLOW, RED):
            continue
        if is_sent_off(team_events, ("id", int(pid))):
            seen.add(pid)
            out.append({"player_id": pid, "player_name": e.get("player_name")})
    return out


# Statuses of a match that was played: only these can carry a red that matters.
PLAYED_STATUSES = ("completed", "forfeit")


def _when(match: dict) -> tuple[str, str]:
    return (str(match.get("match_date") or "")[:10], str(match.get("scheduled_kickoff") or ""))


def previous_match(candidates: Iterable[dict], current: dict) -> dict | None:
    """The team's last played match before ``current``, from ``candidates``.

    Before means an earlier day, or the same day with an earlier kickoff (two
    matches a day at a tournament). A candidate with no kickoff on the same
    day is not known to be earlier, so it is skipped rather than guessed.
    """
    day, kickoff = _when(current)
    earlier = []
    for m in candidates or []:
        if m.get("id") == current.get("id") or m.get("match_status") not in PLAYED_STATUSES:
            continue
        m_day, m_kick = _when(m)
        if not m_day:
            continue
        if m_day < day or (m_day == day and m_kick and kickoff and m_kick < kickoff):
            earlier.append(m)
    return max(earlier, key=_when, default=None)
