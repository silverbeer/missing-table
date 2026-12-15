"""Plain-text formatters for live-match notifications.

Pure functions — no I/O. The same text goes to every platform; each
adapter applies its own escaping at send time.

All timestamps are rendered in the home club's timezone.
"""

from __future__ import annotations

from datetime import datetime
from zoneinfo import ZoneInfo  # noqa: TC003 — used at runtime for tz conversion

# Event type → emoji prefix
_EMOJI = {
    "kickoff": "⏱",
    "goal": "⚽",
    "yellow_card": "🟨",
    "red_card": "🟥",
    "halftime": "⏸",
    "fulltime": "🏁",
}


def _matchup_line(match: dict) -> str:
    return f"{match.get('home_team_name', 'Home')} vs {match.get('away_team_name', 'Away')}"


def _score_inline(match: dict) -> str:
    """Compact score for the headline, e.g. 'IFA 2-1 NEFC'.

    Lives on the first line of the message because that line becomes the Web
    Push *title* — the only field rendered prominently (and at all, on iOS) when
    the notification is collapsed. The score must be there, not in the body.
    """
    home = match.get("home_score") or 0
    away = match.get("away_score") or 0
    return f"{match.get('home_team_name', 'Home')} {home}-{away} {match.get('away_team_name', 'Away')}"


def _minute_str(event: dict) -> str:
    """Return a match-minute label like "34'" or "90+3'"."""
    minute = event.get("match_minute")
    extra = event.get("extra_time") or 0
    if minute is None:
        return ""
    if extra:
        return f"{minute}+{extra}'"
    return f"{minute}'"


def _competition(match: dict) -> str | None:
    """Which competition the match belongs to, e.g. 'Homegrown Flex' (SB-1731).

    Division names alone are ambiguous: Academy and Homegrown both have a
    "Northeast" and a "New England", and a Homegrown team plays League and
    Flex fixtures side by side. Flex is stored as its own league ("Flex") with
    its own match type, but to a fan it is part of Homegrown, so it is named
    that way. A tournament match is named by its tournament.
    """
    if match.get("tournament_name"):
        return str(match["tournament_name"])

    match_type = match.get("match_type_name")
    if match_type == "Friendly":
        return "Friendly"

    league = ((match.get("division") or {}).get("leagues") or {}).get("name")
    if not league or league == "Unknown":
        league = match.get("home_team_league_name")

    if league == "Flex" or match_type == "Flex":
        name = "Homegrown Flex"
    elif league == "Homegrown":
        name = "Homegrown League"
    elif league:
        name = str(league)
    else:
        return None

    if match_type == "Playoff":
        name = f"{name} Play-off"
    return name


def _tag(match: dict) -> str:
    """Compact competition/age-group tag line, e.g. 'Homegrown League · U14 · Northeast'."""
    parts: list[str] = []
    competition = _competition(match)
    if competition:
        parts.append(competition)
    age_group = match.get("age_group_name")
    division = match.get("division_name")
    if age_group:
        parts.append(str(age_group))
    if division and division != "Unknown":
        parts.append(str(division))
    return " · ".join(parts)


def _kickoff_time_str(match: dict, tz: ZoneInfo) -> str:
    raw = match.get("scheduled_kickoff") or match.get("kickoff_time")
    if not raw:
        return ""
    try:
        dt = datetime.fromisoformat(str(raw).replace("Z", "+00:00"))
    except (ValueError, TypeError):
        return ""
    local = dt.astimezone(tz)
    return local.strftime("%-I:%M %p %Z").strip()


def format_kickoff(match: dict, tz: ZoneInfo) -> str:
    """Match has kicked off."""
    lines = [f"{_EMOJI['kickoff']} KICK-OFF — {_matchup_line(match)}"]
    tag = _tag(match)
    if tag:
        lines.append(tag)
    time_str = _kickoff_time_str(match, tz)
    if time_str:
        lines.append(time_str)
    return "\n".join(lines)


def format_goal(event: dict, match: dict, tz: ZoneInfo) -> str:
    """A goal was scored. `event` carries team_id, player_name, minute, extra."""
    scoring_team_id = event.get("team_id")
    if scoring_team_id == match.get("home_team_id"):
        scoring_team = match.get("home_team_name", "Home")
    elif scoring_team_id == match.get("away_team_id"):
        scoring_team = match.get("away_team_name", "Away")
    else:
        scoring_team = "Unknown"

    player = event.get("player_name") or "Unknown player"
    minute = _minute_str(event)
    minute_suffix = f" ({minute})" if minute else ""

    # Headline = score (becomes the push title); scorer drops to the body.
    lines = [f"{_EMOJI['goal']} {_score_inline(match)}{minute_suffix}"]
    lines.append(f"{player} ({scoring_team})")
    return "\n".join(lines)


def format_card(event: dict, match: dict, tz: ZoneInfo) -> str:
    """A yellow or red card was shown."""
    card_type = event.get("card_type", "yellow_card")
    emoji = _EMOJI.get(card_type, "🟨")
    label = "Red card" if card_type == "red_card" else "Yellow card"

    carded_team_id = event.get("team_id")
    if carded_team_id == match.get("home_team_id"):
        team = match.get("home_team_name", "Home")
    elif carded_team_id == match.get("away_team_id"):
        team = match.get("away_team_name", "Away")
    else:
        team = "Unknown"

    player = event.get("player_name") or "Unknown player"
    minute = _minute_str(event)
    minute_suffix = f" {minute}" if minute else ""

    lines = [f"{emoji} {label} — {_matchup_line(match)}"]
    lines.append(f"{player} ({team}){minute_suffix}")
    return "\n".join(lines)


def format_halftime(match: dict, tz: ZoneInfo) -> str:
    """Halftime has begun. Score-first headline."""
    lines = [f"{_EMOJI['halftime']} HT · {_score_inline(match)}"]
    tag = _tag(match)
    if tag:
        lines.append(tag)
    return "\n".join(lines)


def _shootout_suffix(match: dict) -> str:
    """' (5-4 pens)' for a level match settled on penalties, else ''."""
    home_pens, away_pens = match.get("home_penalty_score"), match.get("away_penalty_score")
    if home_pens is None or away_pens is None:
        return ""
    if (match.get("home_score") or 0) != (match.get("away_score") or 0):
        return ""
    return f" ({home_pens}-{away_pens} pens)"


def format_fulltime(match: dict, tz: ZoneInfo) -> str:
    """Final whistle. Score-first headline; a shootout result rides along (SB-2127)."""
    lines = [f"{_EMOJI['fulltime']} FT · {_score_inline(match)}{_shootout_suffix(match)}"]
    tag = _tag(match)
    if tag:
        lines.append(tag)
    return "\n".join(lines)


EVENT_FORMATTERS = {
    "kickoff": format_kickoff,
    "halftime": format_halftime,
    "fulltime": format_fulltime,
}


def thread_title(match: dict, tz: ZoneInfo) -> str:
    """A match thread's name (SB-1606), e.g. 'IFA vs NEFC · U15 · Sat Nov 14'. Max 100 chars."""
    parts = [_matchup_line(match)]
    age = match.get("age_group_name")
    if age:
        parts.append(str(age))
    raw = match.get("scheduled_kickoff") or match.get("match_date")
    if raw:
        try:
            when = datetime.fromisoformat(str(raw).replace("Z", "+00:00"))
            if when.tzinfo is not None:
                when = when.astimezone(tz)
            parts.append(when.strftime("%a %b %-d"))
        except (ValueError, TypeError):
            pass
    return " · ".join(parts)[:100]


def format_lineup(event: dict, match: dict, tz: ZoneInfo) -> str | None:
    """A squad's lineup was saved (SB-1610). Player channels only.

    Names stay in Missing Table: the post says the lineup is up, with the
    formation and how many players are in it, not who. `event` carries
    team_id, formation and player_count; no players means nothing to post.
    """
    count = event.get("player_count") or 0
    if count <= 0:
        return None
    team_id = event.get("team_id")
    if team_id == match.get("home_team_id"):
        team = match.get("home_team_name", "Home")
    elif team_id == match.get("away_team_id"):
        team = match.get("away_team_name", "Away")
    else:
        return None
    lines = [f"📋 LINEUP — {_matchup_line(match)}"]
    tag = _tag(match)
    if tag:
        lines.append(tag)
    formation = event.get("formation")
    detail = f"{team} lineup is up in Missing Table: {count} player{'s' if count != 1 else ''}"
    lines.append(f"{detail}, {formation}" if formation else detail)
    time_str = _kickoff_time_str(match, tz)
    if time_str:
        lines.append(f"Kick-off {time_str}")
    return "\n".join(lines)


def format_event(event_type: str, match: dict, extra: dict | None, tz: ZoneInfo) -> str | None:
    """Entry point: dispatch to the right formatter. Returns None if unsupported."""
    if event_type == "lineup":
        return format_lineup(extra or {}, match, tz)
    if event_type == "goal":
        return format_goal(extra or {}, match, tz)
    if event_type in {"yellow_card", "red_card"}:
        merged = {**(extra or {}), "card_type": event_type}
        return format_card(merged, match, tz)
    formatter = EVENT_FORMATTERS.get(event_type)
    if formatter is None:
        return None
    return formatter(match, tz)
