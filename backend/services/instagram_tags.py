"""Which hashtags and @mentions a post carries (SB-2037).

One resolver for every caption MT writes: the final-score feed post today,
the carousel (SB-2035) and the ig-post skill (SB-2036) later.

- Hashtags, in this order, duplicates dropped case-insensitively:
  tournament -> league -> club -> team -> MT's own tags. A team's hashtags
  ADD to its club's. Capped at MAX_CAPTION_HASHTAGS, MT's own always kept.
- Mentions: the tournament's handle, then each side's handle, where a team's
  handle REPLACES its club's and falls back to it when the team has none.
  Written into a caption only when INSTAGRAM_MENTIONS_ENABLED is on (default
  off): a mention notifies the account, a hashtag notifies nobody.

Collab posts are not here and never will be: a collab is a per-post choice
made by hand in the ig-post skill, never added automatically.

HARD RULE: players are minors. This module reads Instagram fields from
clubs, teams, tournaments and leagues only, by explicit column list. It never
reads user_profiles, so a player's handle can never reach a caption.
"""

from __future__ import annotations

import os
from dataclasses import dataclass, field
from typing import Any

import structlog

logger = structlog.get_logger(__name__)

# Meta's IG Graph API reference (ig-user/media, `caption`): "Maximum 2200
# characters, 30 hashtags, and 20 @ tags." Checked 2026-12-06. A short list
# reads better and stays clear of any tighter limit Instagram may apply.
API_MAX_HASHTAGS = 30
API_MAX_MENTIONS = 20
MAX_CAPTION_HASHTAGS = 8
MAX_CAPTION_MENTIONS = 6
# MT's own tags, always last and never trimmed.
MT_HASHTAGS: tuple[str, ...] = ("missingtable",)

# The only columns read. No `*`: a column added later must be chosen here.
TEAM_COLUMNS = "id, club_id, league_id, instagram_handle, instagram_hashtags"
CLUB_COLUMNS = "id, instagram_handle, instagram_hashtags"
TOURNAMENT_COLUMNS = "id, instagram_handle, instagram_hashtags"
LEAGUE_COLUMNS = "id, instagram_hashtags"
TAG_TABLES = frozenset({"teams", "clubs", "tournaments", "leagues"})


def mentions_enabled() -> bool:
    """INSTAGRAM_MENTIONS_ENABLED. Off unless set to a true value."""
    return os.getenv("INSTAGRAM_MENTIONS_ENABLED", "false").strip().lower() in {"1", "true", "yes", "on"}


@dataclass(frozen=True)
class Side:
    """One side of a post: a team, its club and its league. Any may be None."""

    team: dict[str, Any] | None = None
    club: dict[str, Any] | None = None
    league: dict[str, Any] | None = None


@dataclass(frozen=True)
class PostTags:
    hashtags: list[str] = field(default_factory=list)
    mentions: list[str] = field(default_factory=list)


def _tags(row: dict[str, Any] | None) -> list[str]:
    return [t for t in ((row or {}).get("instagram_hashtags") or []) if isinstance(t, str) and t]


def _handle(row: dict[str, Any] | None) -> str | None:
    h = (row or {}).get("instagram_handle")
    return h.strip().removeprefix("@") if isinstance(h, str) and h.strip() else None


def _dedupe(items: list[str]) -> list[str]:
    seen: set[str] = set()
    out: list[str] = []
    for item in items:
        if item.lower() not in seen:
            seen.add(item.lower())
            out.append(item)
    return out


def side_handle(side: Side) -> str | None:
    """A team's handle replaces its club's; falls back to it when null."""
    return _handle(side.team) or _handle(side.club)


def resolve_post_tags(tournament: dict[str, Any] | None, sides: list[Side]) -> PostTags:
    """The hashtags and mentions for a post about these sides, in a tournament or not."""
    ordered: list[str] = list(_tags(tournament))
    ordered += [t for s in sides for t in _tags(s.league)]
    ordered += [t for s in sides for t in _tags(s.club)]
    ordered += [t for s in sides for t in _tags(s.team)]
    mt_lower = {t.lower() for t in MT_HASHTAGS}
    entity = [t for t in _dedupe(ordered) if t.lower() not in mt_lower]
    room = max(0, MAX_CAPTION_HASHTAGS - len(MT_HASHTAGS))
    hashtags = entity[:room] + list(MT_HASHTAGS)

    handles = [_handle(tournament)] + [side_handle(s) for s in sides]
    mentions = _dedupe([h for h in handles if h])[:MAX_CAPTION_MENTIONS]
    return PostTags(hashtags=hashtags, mentions=mentions)


def caption_lines(tags: PostTags, *, mentions_on: bool | None = None) -> list[str]:
    """What a caption appends: the mentions line (only when switched on), then the hashtags."""
    on = mentions_enabled() if mentions_on is None else mentions_on
    lines: list[str] = []
    if on and tags.mentions:
        lines.append(" ".join(f"@{h}" for h in tags.mentions))
    if tags.hashtags:
        lines.append(" ".join(f"#{t}" for t in tags.hashtags))
    return lines


# ── loading the rows for a match ────────────────────────────────────────────


def _rows(client: Any, table: str, columns: str, ids: set[int]) -> dict[int, dict[str, Any]]:
    if table not in TAG_TABLES:
        raise ValueError(f"not a tag table: {table}")
    ids = {i for i in ids if i}
    if not ids:
        return {}
    data = client.table(table).select(columns).in_("id", sorted(ids)).execute().data or []
    return {r["id"]: r for r in data}


def load_match_tags(client: Any, match: dict[str, Any]) -> PostTags:
    """The tags for a post about one match: its tournament and both sides.

    `client` is a Supabase client. Reads teams, clubs, leagues and tournaments
    only (TAG_TABLES), by explicit column list.
    """
    team_ids = {match.get("home_team_id"), match.get("away_team_id")}
    teams = _rows(client, "teams", TEAM_COLUMNS, team_ids)
    clubs = _rows(client, "clubs", CLUB_COLUMNS, {t.get("club_id") for t in teams.values()})
    leagues = _rows(client, "leagues", LEAGUE_COLUMNS, {t.get("league_id") for t in teams.values()})
    tournament_id = match.get("tournament_id") or (match.get("tournament") or {}).get("id")
    tournament = _rows(client, "tournaments", TOURNAMENT_COLUMNS, {tournament_id}).get(tournament_id)

    sides = []
    for key in ("home_team_id", "away_team_id"):
        team = teams.get(match.get(key))
        if team is None:
            continue
        sides.append(Side(team=team, club=clubs.get(team.get("club_id")), league=leagues.get(team.get("league_id"))))
    return resolve_post_tags(tournament, sides)
