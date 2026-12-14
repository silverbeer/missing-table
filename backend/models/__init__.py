"""
Pydantic models for data validation and serialization.

All models are organized by domain for better maintainability.
"""

# Auth models
from .auth import (
    AdminPlayerTeamAssignment,
    AdminPlayerTeamEnd,
    AdminPlayerUpdate,
    ForgotPasswordRequest,
    PlayerCustomization,
    PlayerHistoryCreate,
    PlayerHistoryUpdate,
    ProfilePhotoSlot,
    RefreshTokenRequest,
    ResetPasswordRequest,
    RoleUpdate,
    UserLogin,
    UserProfile,
    UserProfileUpdate,
    UserSignup,
)

# Club models
from .clubs import Club, ClubData, ClubWithTeams, TeamData, load_clubs_from_json

# League/Division models
from .leagues import (
    DivisionCreate,
    DivisionUpdate,
    League,
    LeagueCreate,
    LeagueUpdate,
)

# Lineup models
from .lineup import (
    LineupPositionEntry,
    LineupPositionResponse,
    LineupResponse,
    LineupSave,
)

# Live match models
from .live_match import (
    GoalEvent,
    GoalEventUpdate,
    LiveCardEvent,
    LiveMatchClock,
    LiveMatchState,
    LiveMatchSummary,
    LivePenaltyKick,
    LivePositionChangeEvent,
    LiveSubstitutionEvent,
    MatchEventResponse,
    MessageEvent,
    RecordedShootout,
)

# Match models
from .matches import EnhancedMatch, MatchPatch, MatchSubmissionData

# Playoff models
from .playoffs import (
    AdvanceWinnerRequest,
    ForfeitMatchRequest,
    GenerateBracketRequest,
    PlayoffBracketSlot,
)

# Post-match stats models
from .post_match import (
    BatchPlayerStatsUpdate,
    PlayerStatEntry,
    PostMatchCard,
    PostMatchGoal,
    PostMatchSubstitution,
)

# Roster models
from .roster import (
    BulkAgeGroupUpdate,
    BulkRenumberRequest,
    BulkRosterCreate,
    BulkRosterPlayer,
    JerseyNumberUpdate,
    RenumberEntry,
    RosterPlayerCreate,
    RosterPlayerResponse,
    RosterPlayerUpdate,
)

# Season/AgeGroup models
from .seasons import AgeGroupCreate, AgeGroupUpdate, SeasonCreate, SeasonUpdate

# Team models
from .teams import DivisionGuestCreate, Team, TeamMappingCreate, TeamMatchTypeMapping, TeamUpdate

# Note: MatchData has Pydantic compatibility issues, import directly if needed
# from .match_data import MatchData

__all__ = [
    "AdminPlayerTeamAssignment",
    "AdminPlayerTeamEnd",
    "AdminPlayerUpdate",
    "AdvanceWinnerRequest",
    "AgeGroupCreate",
    "AgeGroupUpdate",
    "BatchPlayerStatsUpdate",
    "BulkAgeGroupUpdate",
    "BulkRenumberRequest",
    "BulkRosterCreate",
    "BulkRosterPlayer",
    "Club",
    "ClubData",
    "ClubWithTeams",
    "DivisionCreate",
    "DivisionGuestCreate",
    "DivisionUpdate",
    "EnhancedMatch",
    "ForfeitMatchRequest",
    "ForgotPasswordRequest",
    "GenerateBracketRequest",
    "GoalEvent",
    "GoalEventUpdate",
    "JerseyNumberUpdate",
    "League",
    "LeagueCreate",
    "LeagueUpdate",
    "LineupPositionEntry",
    "LineupPositionResponse",
    "LineupResponse",
    "LineupSave",
    "LiveCardEvent",
    "LiveMatchClock",
    "LiveMatchState",
    "LiveMatchSummary",
    "LivePenaltyKick",
    "LivePositionChangeEvent",
    "LiveSubstitutionEvent",
    "MatchEventResponse",
    "MatchPatch",
    "MatchSubmissionData",
    "MessageEvent",
    "PlayerCustomization",
    "PlayerHistoryCreate",
    "PlayerHistoryUpdate",
    "PlayerStatEntry",
    "PlayoffBracketSlot",
    "PostMatchCard",
    "PostMatchGoal",
    "PostMatchSubstitution",
    "ProfilePhotoSlot",
    "RecordedShootout",
    "RefreshTokenRequest",
    "RenumberEntry",
    "ResetPasswordRequest",
    "RoleUpdate",
    "RosterPlayerCreate",
    "RosterPlayerResponse",
    "RosterPlayerUpdate",
    "SeasonCreate",
    "SeasonUpdate",
    "Team",
    "TeamData",
    "TeamMappingCreate",
    "TeamMatchTypeMapping",
    "TeamUpdate",
    "UserLogin",
    "UserProfile",
    "UserProfileUpdate",
    "UserSignup",
    "load_clubs_from_json",
]
