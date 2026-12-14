"""
Live Match Pydantic models.

Models for managing live match state, clock, and events.
"""

from datetime import datetime

from pydantic import BaseModel, Field


class LiveMatchClock(BaseModel):
    """Model for clock management actions during a live match."""

    action: str = Field(
        ...,
        description="Clock action: start_first_half, start_halftime, etc.",
    )
    half_duration: int | None = Field(
        None,
        ge=20,
        le=60,
        description="Duration of each half in minutes (only for start_first_half)",
    )
    occurred_at: datetime | None = Field(
        None,
        description="When the action actually happened (offline clients syncing late); defaults to now",
    )
    best_of: int | None = Field(
        None,
        ge=1,
        le=10,
        description="Kicks per side before sudden death (start_shootout only); defaults to 5",
    )

    @property
    def valid_actions(self) -> list[str]:
        return [
            "start_first_half",
            "start_halftime",
            "cancel_halftime",
            "start_second_half",
            "cancel_second_half",
            "start_shootout",
            "cancel_shootout",
            "end_match",
        ]


class GoalEvent(BaseModel):
    """Model for recording a goal event."""

    team_id: int = Field(..., description="ID of the team that scored")
    player_name: str | None = Field(None, max_length=200, description="Name of the goal scorer (legacy)")
    player_id: int | None = Field(None, description="ID of the goal scorer from roster (preferred)")
    assist_player_id: int | None = Field(None, description="ID of the assisting player from roster")
    message: str | None = Field(None, max_length=500, description="Optional description")
    match_minute: int | None = Field(
        None, ge=0, le=130, description="Minute when scored (offline clients); defaults to clock-derived"
    )
    extra_time: int | None = Field(None, ge=0, le=30, description="Stoppage time minutes (with match_minute)")
    client_event_id: str | None = Field(
        None, max_length=36, description="Client-generated UUID for idempotent retries"
    )


class LiveCardEvent(BaseModel):
    """Model for recording a card event during a live match."""

    team_id: int = Field(..., description="ID of the team the player belongs to")
    player_id: int | None = Field(None, description="ID of the carded player from roster (preferred)")
    player_name: str | None = Field(
        None, max_length=200, description="Free-text player name/number when no roster is available"
    )
    card_type: str = Field(..., pattern="^(yellow_card|red_card)$", description="Type of card: yellow_card or red_card")
    message: str | None = Field(None, max_length=500, description="Optional description (e.g., reason for card)")
    match_minute: int | None = Field(
        None, ge=0, le=130, description="Minute of the card (offline clients); defaults to clock-derived"
    )
    extra_time: int | None = Field(None, ge=0, le=30, description="Stoppage time minutes (with match_minute)")
    client_event_id: str | None = Field(
        None, max_length=36, description="Client-generated UUID for idempotent retries"
    )


class LiveSubstitutionEvent(BaseModel):
    """Model for recording a substitution during a live match."""

    team_id: int = Field(..., description="ID of the team making the substitution")
    player_in_id: int = Field(..., description="ID of the player coming on")
    player_out_id: int = Field(..., description="ID of the player coming off")
    match_minute: int | None = Field(
        None, ge=0, le=130, description="Minute of the sub (offline clients); defaults to clock-derived"
    )
    extra_time: int | None = Field(None, ge=0, le=30, description="Stoppage time minutes (with match_minute)")
    client_event_id: str | None = Field(
        None, max_length=36, description="Client-generated UUID for idempotent retries"
    )


class LivePositionChangeEvent(BaseModel):
    """Model for recording a player changing position during a live match (SB-1351)."""

    team_id: int = Field(..., description="ID of the team the player belongs to")
    player_id: int = Field(..., description="ID of the player changing position")
    position: str = Field(
        ..., min_length=1, max_length=10, description="Formation position code the player moves to (e.g. ST, RW, LCB)"
    )
    match_minute: int | None = Field(
        None, ge=0, le=130, description="Minute of the change (offline clients); defaults to clock-derived"
    )
    extra_time: int | None = Field(None, ge=0, le=30, description="Stoppage time minutes (with match_minute)")
    client_event_id: str | None = Field(
        None, max_length=36, description="Client-generated UUID for idempotent retries"
    )


class LivePenaltyKick(BaseModel):
    """One kick of a live penalty shootout (SB-2127).

    A shootout kick is not a goal: it never changes the score or player stats.
    The kicker is optional — absent means nobody recorded who took it.
    """

    team_id: int = Field(..., description="ID of the team taking the kick")
    scored: bool = Field(..., description="True if the kick went in, False if missed or saved")
    player_id: int | None = Field(None, description="ID of the kicker from roster (preferred)")
    player_name: str | None = Field(
        None, max_length=200, description="Free-text kicker name/number when no roster is available"
    )
    client_event_id: str | None = Field(
        None, max_length=36, description="Client-generated UUID for idempotent retries"
    )
    # SB-2134: on a missed kick, the other side's keeper who saved it.
    saved_by_player_id: int | None = Field(None, description="Keeper who saved a missed kick (other team)")
    saved_by_player_name: str | None = Field(
        None, max_length=200, description="Free-text keeper name when no roster is available"
    )



class RecordedShootout(BaseModel):
    """A whole shootout, recorded after the match (SB-2129).

    For a match that went to pens before kicks could be scored live. The kicks
    are in the order taken; client_event_id on a kick is ignored.
    """

    best_of: int = Field(..., ge=1, le=10, description="Kicks each before sudden death")
    kicks: list[LivePenaltyKick] = Field(..., min_length=1, max_length=60, description="Every kick, in order")


class MessageEvent(BaseModel):
    """Model for posting a chat message."""

    message: str = Field(..., min_length=1, max_length=500, description="Message content")
    client_event_id: str | None = Field(
        None, max_length=36, description="Client-generated UUID for idempotent retries"
    )


class GoalEventUpdate(BaseModel):
    """Model for updating a goal event (admin corrections)."""

    match_minute: int | None = Field(None, ge=0, le=120, description="Match minute when goal was scored")
    extra_time: int | None = Field(None, ge=0, le=30, description="Extra/stoppage time minutes")
    player_name: str | None = Field(None, max_length=200, description="Name of the goal scorer")
    player_id: int | None = Field(None, description="ID of the goal scorer from roster")
    assist_player_id: int | None = Field(None, description="ID of the assisting player from roster")


class MatchEventResponse(BaseModel):
    """Response model for a match event."""

    id: int
    match_id: int
    event_type: str
    team_id: int | None = None
    player_name: str | None = None
    player_id: int | None = None
    player_out_id: int | None = None
    position: str | None = None
    penalty_scored: bool | None = None
    saved_by_player_id: int | None = None
    saved_by_player_name: str | None = None
    assist_player_id: int | None = None
    assist_player_name: str | None = None
    match_minute: int | None = None
    extra_time: int | None = None
    message: str
    created_by: str | None = None
    created_by_username: str | None = None
    created_at: datetime
    is_deleted: bool = False
    client_event_id: str | None = None


class LiveMatchState(BaseModel):
    """Full live match state returned to clients."""

    match_id: int
    match_status: str
    home_score: int | None = None
    away_score: int | None = None

    # Clock timestamps
    kickoff_time: datetime | None = None
    halftime_start: datetime | None = None
    second_half_start: datetime | None = None
    match_end_time: datetime | None = None
    half_duration: int = 45  # Minutes per half (default 45 for 90-min games)

    # Penalty shootout (SB-2127). The running/final score is the pair below;
    # shootout_kicks is every kick, oldest first (GET /live and the penalty
    # endpoint only).
    shootout_start: datetime | None = None
    shootout_eligible: bool = False
    shootout_best_of: int | None = None
    home_penalty_score: int | None = None
    away_penalty_score: int | None = None
    shootout_kicks: list[MatchEventResponse] = []

    # Team info
    home_team_id: int
    home_team_name: str
    away_team_id: int
    away_team_name: str

    # Match metadata
    match_date: str
    age_group_name: str | None = None
    match_type_name: str | None = None
    division_name: str | None = None

    # Recent events (last N)
    recent_events: list[MatchEventResponse] = []

    # All substitution + position_change events, oldest first, unpaginated
    # and chat-free (SB-1369). Populated only by GET /api/matches/{id}/live;
    # the write endpoints that echo state back (clock, goal) carry neither
    # this nor recent_events.
    pitch_events: list[MatchEventResponse] = []


class LiveMatchSummary(BaseModel):
    """Summary info for the live matches list (for tab polling)."""

    match_id: int
    match_status: str
    home_team_name: str
    away_team_name: str
    home_score: int | None = None
    away_score: int | None = None
    kickoff_time: datetime | None = None
    match_date: str
