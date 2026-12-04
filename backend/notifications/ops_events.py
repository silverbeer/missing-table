"""Operator-channel events through sb-notify (SB-1849).

The follower push and club-channel fan-out (dispatcher.py) are product
notifications. This is the operator's feed: one routed sb-notify event per new
final score, so the owner sees results land without opening the app. Where it
goes is the routing config's call (`$SB_NOTIFY_CONFIG`), never this module's.

Dormant unless `SB_NOTIFY_CONFIG` is set. sb-notify reads its own destinations
from env, holds events overnight (quiet hours) and drops repeats of a
`dedupe_key`, using the state file at `$SB_NOTIFY_STATE`.

Never raises: it runs in a background task after the response is sent, and a
broken operator feed must not touch the fan-out that runs beside it.
"""

from __future__ import annotations

import os
from typing import TYPE_CHECKING

import structlog
from sb_notify import notify

from dao.tournament_filters import humanize_round

if TYPE_CHECKING:
    from collections.abc import Callable

logger = structlog.get_logger(__name__)

CONFIG_ENV = "SB_NOTIFY_CONFIG"
SOURCE = "mt-backend"
MATCH_FINAL_KIND = "mt.match_final"
# An en dash, as a score is typeset.
SCORE_DASH = "\u2013"

# Rounds a tournament group already names: "Showcase · Group 12" says group stage.
_ROUNDS_THE_GROUP_NAMES = {"group_stage", "showcase"}

# The match DAO fills unknown joins with "Unknown"; that says nothing to a reader.
_ABSENT = {"", "unknown"}

# A team's league as the Fest names its side (SB-1987): Academy plays the AD
# events, Homegrown the HD ones, and Flex folds into Homegrown.
_SIDE_OF_LEAGUE = {"academy": "AD", "homegrown": "HD", "flex": "HD"}

# Fest posts are a feed people scan (SB-2002): a colour per side, a marker on
# the winner, and a tag when the score itself is the story.
_SIDE_DOT = {"AD": "\U0001f535", "HD": "\U0001f7e2"}  # blue, green circle
WIN_MARK = "\u26bd"  # soccer ball
DRAW_MARK = "\U0001f91d"  # handshake
PENS_MARK = "\U0001f3af"  # direct hit
BLOWOUT_MARGIN = 4
BLOWOUT_TAG = "\U0001f4a5 Blowout"  # collision
GOAL_FEST_GOALS = 7
GOAL_FEST_TAG = "\U0001f386 Goal fest"  # fireworks
# A cup bracket's final gets the trophy (SB-2014). Only `final`: a
# placement final decides a place, not the cup.
FINAL_ROUND = "final"
TROPHY_MARK = "\U0001f3c6"  # trophy

_dormant_logged = False


def is_enabled() -> bool:
    return bool(os.getenv(CONFIG_ENV))


def _log_dormant_once() -> None:
    global _dormant_logged
    if not _dormant_logged:
        _dormant_logged = True
        logger.info("ops_events.dormant", reason=f"{CONFIG_ENV} is not set")


def _present(value: object) -> str | None:
    if value is None:
        return None
    text = str(value).strip()
    return None if text.lower() in _ABSENT else text


def _match_date(match: dict) -> str | None:
    # A timestamp reads as its day; the time is the scheduled kickoff's business.
    date = _present(match.get("match_date"))
    return date[:10] if date else None


def _round_label(match: dict) -> str | None:
    """A knockout round as people say it ("Round of 16"), or None."""
    key = _present(match.get("tournament_round"))
    if not key or key in _ROUNDS_THE_GROUP_NAMES:
        return None
    return humanize_round(key)


def _side(match: dict) -> str | None:
    """The Fest side, AD or HD, when both teams' leagues agree; else None (SB-1987).

    A Showcase group ("Showcase · Group 17") does not say which side it is,
    and a Fest match row has no division. The teams' leagues do. A match
    across sides, or a team with no league, shows no side rather than a guess.
    """
    sides = {
        _SIDE_OF_LEAGUE.get((_present(match.get(f"{team}_team_league_name")) or "").casefold())
        for team in ("home", "away")
    }
    return sides.pop() if len(sides) == 1 else None


def _names_its_side(group: str) -> bool:
    """A group that already says AD / HD ("AD · Cup Bracket A", "AD Cup Bracket A")."""
    return group.split(maxsplit=1)[0].upper() in _SIDE_DOT


def _score_tags(home_score: int, away_score: int) -> list[str]:
    """Tags for a score that is the story by itself (SB-2002)."""
    tags = []
    if abs(home_score - away_score) >= BLOWOUT_MARGIN:
        tags.append(BLOWOUT_TAG)
    if home_score + away_score >= GOAL_FEST_GOALS:
        tags.append(GOAL_FEST_TAG)
    return tags


def _feed_round(match: dict) -> str | None:
    """The round label, with the trophy on a final (SB-2014)."""
    label = _round_label(match)
    if label and _present(match.get("tournament_round")) == FINAL_ROUND:
        return f"{TROPHY_MARK} {label}"
    return label


def _feed_title(match: dict, home: str, away: str, home_score: int, away_score: int) -> tuple[str, str]:
    """``(title, score)``: winner first behind a ball; a draw keeps home first
    behind a handshake (SB-2002). The score is the part of the title the
    Discord feed shows boxed (SB-2010).

    A final's winner gets the trophy instead of the ball, and a final drawn
    and settled on penalties has a winner too: the shootout's (SB-2014)."""
    is_final = _present(match.get("tournament_round")) == FINAL_ROUND
    home_won, away_won = home_score > away_score, away_score > home_score
    if is_final and not (home_won or away_won):
        home_pens, away_pens = match.get("home_penalty_score"), match.get("away_penalty_score")
        if home_pens is not None and away_pens is not None and home_pens != away_pens:
            home_won, away_won = home_pens > away_pens, away_pens > home_pens
    mark = TROPHY_MARK if is_final else WIN_MARK
    if home_won:
        score = f"{home_score}{SCORE_DASH}{away_score}"
        return f"{mark} {home} {score} {away}", score
    if away_won:
        score = f"{away_score}{SCORE_DASH}{home_score}"
        return f"{mark} {away} {score} {home}", score
    score = f"{home_score}{SCORE_DASH}{away_score}"
    return f"{DRAW_MARK} {home} {score} {away}", score


def build_match_final_event(match: dict) -> dict | None:
    """The notify() fields for a final score, or None if the row has no score.

    Team names are typed by people. They go through as plain text: each sink
    escapes and defangs for its own platform, so adding markup here would only
    break that.
    """
    match_id = match.get("id")
    home_score, away_score = match.get("home_score"), match.get("away_score")
    if match_id is None or home_score is None or away_score is None:
        return None

    home = _present(match.get("home_team_name")) or "Home team"
    away = _present(match.get("away_team_name")) or "Away team"

    title = f"{home} {home_score}{SCORE_DASH}{away_score} {away}"
    highlight = None
    pens_prefix = ""
    group = _present(match.get("tournament_group"))
    if group:
        # A tournament match with a stage: say where in the event it was
        # played (SB-1961). The tournament and the day are the channel's
        # context, so they would only repeat on every post.
        # "U17 AD · Showcase · Group 17": the side rides with the age group,
        # as the Fest names its squads (SB-1987).
        side = _side(match)
        label = None if _names_its_side(group) else side
        age = " ".join(part for part in (_present(match.get("age_group_name")), label) if part)
        dot = _SIDE_DOT.get(side or "")
        details = [
            f"{dot} {age}" if dot and age else age,
            group,
            _feed_round(match),
            *_score_tags(home_score, away_score),
        ]
        title, highlight = _feed_title(match, home, away, home_score, away_score)
        pens_prefix = f"{PENS_MARK} "
    else:
        competition = _present(match.get("tournament_name")) or _present(match.get("match_type_name"))
        details = [
            competition,
            _present(match.get("age_group_name")),
            _present(match.get("division_name")),
            _match_date(match),
        ]
    body = " · ".join(part for part in details if part) or None
    home_pens, away_pens = match.get("home_penalty_score"), match.get("away_penalty_score")
    if home_pens is not None and away_pens is not None:
        pens = f"{pens_prefix}Penalties {home_pens}{SCORE_DASH}{away_pens}"
        body = f"{body}\n{pens}" if body else pens

    tags = {
        "age_group": _present(match.get("age_group_name")),
        "match_type": _present(match.get("match_type_name")),
        # Who wrote the score: the scraper, or a person in the app.
        "match_source": _present(match.get("source")),
        # Routes match on the id (stable); the name is for people (SB-1853).
        "tournament_id": str(match["tournament_id"]) if match.get("tournament_id") is not None else None,
        "tournament": _present(match.get("tournament_name")),
    }

    base_url = os.getenv("APP_BASE_URL", "https://missingtable.com").rstrip("/")
    event = {
        "source": SOURCE,
        "kind": MATCH_FINAL_KIND,
        "level": "info",
        "title": title,
        "body": body,
        # The SPA opens MatchDetailView from ?matchId= (see App.vue, SB-86).
        "links": [("Match", f"{base_url}/?matchId={match_id}")],
        "tags": {key: value for key, value in tags.items() if value},
        "dedupe_key": f"{MATCH_FINAL_KIND}:{match_id}:{home_score}-{away_score}",
    }
    if highlight:
        # Boxed by a "feed" sink (sb-notify 0.4.0, SB-2010); others ignore it.
        event["highlight"] = highlight
    return event


def emit_match_final(match: dict) -> None:
    """Send one `mt.match_final` event for a match that just got its final score."""
    if not is_enabled():
        _log_dormant_once()
        return
    match_id = (match or {}).get("id")
    try:
        if match.get("is_test"):
            # A TSC rehearsal is not a result (SB-591 keeps it out of every public room too).
            logger.info("ops_events.skipped", kind=MATCH_FINAL_KIND, match_id=match_id, reason="test_match")
            return
        fields = build_match_final_event(match)
        if fields is None:
            logger.info("ops_events.skipped", kind=MATCH_FINAL_KIND, match_id=match_id, reason="no_score")
            return
        result = notify(**fields)
        # Status and reason only: outcomes are safe too, but a destination never is.
        logger.info(
            "ops_events.sent",
            kind=MATCH_FINAL_KIND,
            match_id=match_id,
            status=str(result.status),
            reason=str(result.reason) if result.reason else None,
            held_until=result.held_until,
        )
    except Exception as exc:
        logger.warning(
            "ops_events.failed",
            kind=MATCH_FINAL_KIND,
            match_id=match_id,
            error_type=type(exc).__name__,
        )


def emit_match_final_by_id(match_id: int, load_match: Callable[[int], dict | None]) -> None:
    """Load the match, then `emit_match_final`. The read is skipped while dormant."""
    if not is_enabled():
        _log_dormant_once()
        return
    try:
        match = load_match(match_id)
    except Exception as exc:
        logger.warning(
            "ops_events.failed",
            kind=MATCH_FINAL_KIND,
            match_id=match_id,
            error_type=type(exc).__name__,
        )
        return
    if not match:
        logger.info("ops_events.skipped", kind=MATCH_FINAL_KIND, match_id=match_id, reason="match_not_found")
        return
    emit_match_final(match)


# --- admin queue events (SB-1959) ------------------------------------------------
#
# A new invite request or app access request is someone waiting on the admin.
# Routed (chart config) to Slack #mt-admin-new-users in real time, beside the
# Telegram/Discord pings in invite_request_alerts.py.

INVITE_REQUEST_KIND = "mt.invite_request"
APP_ACCESS_REQUEST_KIND = "mt.app_access_request"
_APP_NAMES = {"android": "the Android app", "ios": "the iPhone beta"}


def _base_url() -> str:
    return os.getenv("APP_BASE_URL", "https://missingtable.com").rstrip("/")


def build_invite_request_event(
    name: str,
    team: str | None,
    wants_ios_beta: bool = False,
    wants_android: bool = False,
    requester: str | None = None,
) -> dict:
    """The notify() fields for a new invite request. Names are typed by the public: plain text."""
    who = _present(name) or "Someone"
    wants = [label for flag, label in ((wants_ios_beta, "iPhone beta"), (wants_android, "Android app")) if flag]
    # requester: "Player · U15 HG · #7" (SB-2001), from fixed choices.
    parts = (_present(team) and f"Team: {_present(team)}", _present(requester), *wants)
    body = " · ".join(part for part in parts if part) or None
    return {
        "source": SOURCE,
        "kind": INVITE_REQUEST_KIND,
        "level": "info",
        "title": f"New invite request: {who}",
        "body": body,
        "links": [("Review (Admin → Requests)", f"{_base_url()}/")],
        "tags": {"ios_beta": "yes" if wants_ios_beta else "no", "android": "yes" if wants_android else "no"},
    }


def build_app_access_event(user: str, platform: str) -> dict:
    """The notify() fields for a signed-in user asking for an app (SB-1957)."""
    who = _present(user) or "A user"
    return {
        "source": SOURCE,
        "kind": APP_ACCESS_REQUEST_KIND,
        "level": "info",
        "title": f"{who} asked for {_APP_NAMES.get(platform, 'an app')}",
        "body": None,
        "links": [("Review (Admin → App access)", f"{_base_url()}/")],
        "tags": {"platform": platform},
    }


def _send(kind: str, fields: dict) -> None:
    if not is_enabled():
        _log_dormant_once()
        return
    try:
        result = notify(**fields)
        logger.info(
            "ops_events.sent",
            kind=kind,
            status=str(result.status),
            reason=str(result.reason) if result.reason else None,
        )
    except Exception as exc:
        logger.warning("ops_events.failed", kind=kind, error_type=type(exc).__name__)


def emit_invite_request(
    name: str,
    team: str | None,
    wants_ios_beta: bool = False,
    wants_android: bool = False,
    requester: str | None = None,
) -> None:
    """Send one `mt.invite_request` event. Never raises."""
    try:
        fields = build_invite_request_event(name, team, wants_ios_beta, wants_android, requester)
    except Exception as exc:
        logger.warning("ops_events.failed", kind=INVITE_REQUEST_KIND, error_type=type(exc).__name__)
        return
    _send(INVITE_REQUEST_KIND, fields)


def emit_app_access_request(user: str, platform: str) -> None:
    """Send one `mt.app_access_request` event. Never raises."""
    try:
        fields = build_app_access_event(user, platform)
    except Exception as exc:
        logger.warning("ops_events.failed", kind=APP_ACCESS_REQUEST_KIND, error_type=type(exc).__name__)
        return
    _send(APP_ACCESS_REQUEST_KIND, fields)
