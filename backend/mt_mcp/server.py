"""The mt-mcp server: tools, tier gate, HTTP app (SB-1302).

Tool logic lives in plain Python (`mt_ai.tools`) with its own tests; this module
adapts it to MCP. Every tool here:

- takes the viewer from the authenticated caller, never from its arguments;
- returns its Pydantic result model, so the SDK publishes a typed output schema
  and sends the result as structuredContent;
- runs the synchronous DAO-backed logic off the event loop;
- turns an unexpected failure into a generic message — the SDK would otherwise
  send `str(exc)` to the client.

`TierGate` filters `tools/list` and refuses `tools/call` for tools outside the
caller's tiers (role and client, see scopes.py). A refused call reads exactly like
an unknown tool, so a hidden tool's existence is not disclosed.
"""

from collections.abc import Callable, Mapping
from typing import Annotated, Any, Literal

import anyio.to_thread
import structlog
from mcp.server.auth.routes import create_protected_resource_routes
from mcp.server.auth.settings import AuthSettings
from mcp.server.context import CallNext, HandlerResult, ServerRequestContext
from mcp.server.mcpserver import MCPServer
from mcp.server.mcpserver.exceptions import ToolError
from mcp.server.transport_security import TransportSecuritySettings
from mcp.types import CallToolResult, ListToolsResult, TextContent
from pydantic import AnyHttpUrl, Field
from starlette.applications import Starlette
from starlette.routing import Route

from mt_ai.tools import (
    ToolDeps,
    Viewer,
    get_live_match,
    get_recent_results,
    get_standings,
    get_upcoming_matches,
    list_divisions,
    search_teams,
)
from mt_ai.tools.schemas import (
    DivisionsResult,
    LiveMatchResult,
    RecentResultsResult,
    ResolveResult,
    StandingsResult,
    UpcomingMatchesResult,
)
from mt_mcp.auth import MTTokenVerifier, Principal, current_principal
from mt_mcp.observe import ToolCallObserver
from mt_mcp.scopes import CLIENT_HEADER, Tier, allowed_tiers
from mt_tools.ingest import (
    IngestFailuresResult,
    IngestSource,
    ResolveIngestFailureResult,
    list_ingest_failures,
    resolve_ingest_failure,
)
from mt_tools.leaderboards import DEFAULT_LIMIT as LEADERS_DEFAULT_LIMIT
from mt_tools.leaderboards import MAX_LIMIT as LEADERS_MAX_LIMIT
from mt_tools.leaderboards import LeaderboardsResult, get_leaderboards
from mt_tools.match_report import MatchPreviewResult, MatchResult, get_match_preview, get_match_result
from mt_tools.matchup import MatchupResult, get_matchup
from mt_tools.motw_candidates import MotwCandidatesResult, suggest_from_deps
from mt_tools.my_team import MyTeamResult, resolve_my_team
from mt_tools.power_rating_read import (
    PowerRatingResult,
    PowerRatingTeamResult,
    get_power_rating,
    get_power_rating_team,
)
from mt_tools.team_dossier import TeamDossierResult, get_team_dossier
from mt_tools.tournaments import DEFAULT_MATCH_LIMIT as TOURNAMENT_DEFAULT_LIMIT
from mt_tools.tournaments import MAX_MATCH_LIMIT as TOURNAMENT_MAX_LIMIT
from mt_tools.tournaments import (
    TournamentMatchesResult,
    TournamentsResult,
    TournamentStandingsResult,
    TournamentStructureResult,
    get_tournament,
    get_tournament_matches,
    get_tournament_standings,
    list_tournaments,
)

logger = structlog.get_logger()

SERVER_NAME = "mt-mcp"
SERVER_VERSION = "0.1.0"

INSTRUCTIONS = """\
MissingTable (MT) data for youth soccer: teams, matches and standings.
Resolve a team with search_teams (or get_my_team) before using its id elsewhere.
Past results ("last weekend", "last 5 games", head-to-head): get_recent_results.
A match in progress or just played ("what's the score?", "who scored?"): find its
match_id with get_upcoming_matches or get_recent_results, then get_live_match.
Resolve a division by name ("U15 Northeast") with list_divisions before calling
get_standings by division: pass its division.id and the age_groups[].id.
Standings ship with their coverage: say how many matches were played of how many
scheduled, and for a combined view how many were against teams outside the table.
Results distinguish "not tracked" (null) from "none" ([]); never report an absent
value as zero.
Match of the Week ideas: suggest_motw_candidates. Every claim about a candidate must
come from one of its facts; a fact with confirmed=false may only be stated as
unconfirmed.
Cross-conference stat boards (points, goals, unbeaten): get_leaderboards. State its
coverage; it is a stat board, not a ranking, because conferences only meet at tournaments.
Describing one team (a match preview, Match of the Day): get_team_dossier. Cite its fact
ids, and never say one team is better than another from a different conference.
Previewing one match (a Fest scouting report): get_matchup, both dossiers side by side.
Cite its fact ids, and never compare the two teams across conferences.
One match on its own: get_match_preview before kick-off (recent form, common
opponents, head-to-head, lineups), get_match_result after it (score, scorers, and a
penalty shootout kick by kick). shootout null means no kick was logged: give the
penalty totals, never invent the kicks.
The MT Power Rating (an Elo rating from results): get_power_rating, and
get_power_rating_team for one team's "why it moved". State coverage.note. Without a
national list, teams are ranked within their conference only: never compare two
conferences' ranks. An unranked team is "4 of 6 matches", never rank 0.
Tournaments (MLS NEXT Fest, the GA Cup, …): list_tournaments for the id, then
get_tournament for its structure. A tournament runs several competitions side by
side (Showcase, GA Cup Qualifier, AD Cup, Pro Player Pathway): keep them apart,
and name the group or bracket inside one ("Showcase, Group 17"), never pool them.
Results: get_tournament_matches; group tables: get_tournament_standings, which
says when a competition has none (a knockout, or fixtures). Goal scorers exist
only for live-scored matches: goals null is "not recorded", never no goals.
Talk about MT data in British football terms: football (not soccer), match or
fixture (not game), pitch (not field), kit (not uniform), draw (not tie), nil
(2-0 is "two-nil"), clean sheet (not shutout), the table (not the standings),
home and away fixtures. Give scores home side first.
"""

UNAVAILABLE = "MT could not answer that right now."

# Every tool, and the tier that may use it. A tool missing here is never listed
# and never callable.
TOOL_TIERS: dict[str, Tier] = {
    "search_teams": "read",
    "get_upcoming_matches": "read",
    "get_recent_results": "read",
    "get_live_match": "read",
    "get_standings": "read",
    "list_divisions": "read",
    "suggest_motw_candidates": "read",
    "get_leaderboards": "read",
    "get_team_dossier": "read",
    "get_matchup": "read",
    "get_match_preview": "read",
    "get_match_result": "read",
    "get_power_rating": "read",
    "get_power_rating_team": "read",
    "list_tournaments": "read",
    "get_tournament": "read",
    "get_tournament_matches": "read",
    "get_tournament_standings": "read",
    "get_my_team": "my",
    "list_ingest_failures": "admin",
    "resolve_ingest_failure": "admin",
}

DepsProvider = Callable[[], ToolDeps]
IngestProvider = Callable[[], IngestSource]


def _caller() -> Principal:
    principal = current_principal()
    if principal is None:  # RequireAuthMiddleware makes this unreachable over HTTP
        raise ToolError("Authentication required.")
    return principal


async def _run(fn: Callable[[], Any], tool: str) -> Any:
    try:
        return await anyio.to_thread.run_sync(fn)
    except ToolError:
        raise
    except Exception:
        logger.exception("mt_mcp tool failed", tool=tool)
        raise ToolError(UNAVAILABLE) from None


def register_tools(server: MCPServer, deps: DepsProvider, ingest: IngestProvider) -> None:
    @server.tool(name="search_teams")
    async def search_teams_tool(query: str, age_group: str | None = None) -> ResolveResult:
        """Find an MT team by name. Returns resolved, ambiguous (with candidates)
        or not_found. `age_group` is like "U15" when the user gave one."""
        viewer = Viewer.from_user(_caller().as_user())
        return await _run(lambda: search_teams(deps(), query, viewer, age_group=age_group), "search_teams")

    @server.tool(name="get_upcoming_matches")
    async def get_upcoming_matches_tool(
        team_id: int, age_group_id: int | None = None, limit: int = 5
    ) -> UpcomingMatchesResult:
        """A team's next matches, today or later in the club's time zone: scheduled,
        tbd, live or postponed. Use team_id and age_group.id from search_teams.
        "matches" is [] when nothing is scheduled and null when it could not be
        checked (see "error")."""
        viewer = Viewer.from_user(_caller().as_user())
        return await _run(
            lambda: get_upcoming_matches(deps(), team_id, viewer, age_group_id=age_group_id, limit=limit),
            "get_upcoming_matches",
        )

    @server.tool(name="get_recent_results")
    async def get_recent_results_tool(
        team_id: int,
        age_group_id: int | None = None,
        limit: int = 5,
        opponent_id: int | None = None,
    ) -> RecentResultsResult:
        """A team's last played matches, newest first, scored from its side:
        "result" W/D/L, goals_for, goals_against, plus a "summary" over the
        matches returned. Use team_id and age_group.id from search_teams. For
        head-to-head, pass the other team's team_id as opponent_id (any season).
        A level match decided on penalties is a draw with the shootout alongside.
        "matches" is [] when none were played and null when it could not be
        checked (see "error"); meta.truncated means there are older ones."""
        viewer = Viewer.from_user(_caller().as_user())
        return await _run(
            lambda: get_recent_results(
                deps(), team_id, viewer, age_group_id=age_group_id, limit=limit, opponent_id=opponent_id
            ),
            "get_recent_results",
        )

    @server.tool(name="get_live_match")
    async def get_live_match_tool(match_id: int) -> LiveMatchResult:
        """One match's live state: score (and any shootout), period and running
        minute, and every goal and card with its minute, team and player. Take
        match_id from get_upcoming_matches (status "live") or get_recent_results.
        Players are "#7 Tom D." at most. "events" is [] when none were recorded
        and null when they could not be checked; meta.coverage says when a match
        was not tracked live (score only)."""
        viewer = Viewer.from_user(_caller().as_user())
        return await _run(lambda: get_live_match(deps(), match_id, viewer), "get_live_match")

    @server.tool(name="get_standings")
    async def get_standings_tool(
        team_id: int | None = None,
        age_group_id: int | None = None,
        division_id: int | None = None,
        competition: str = "League",
        season_id: int | None = None,
    ) -> StandingsResult:
        """One standings table and its coverage. Give team_id (from search_teams or
        get_my_team, plus age_group.id when known) for that team's table, or
        division_id with age_group_id. competition: a name ("League", "Flex"),
        "qualifying" (every competition that qualifies for the cup, League + Flex,
        combined: a record, not a standing) or "all". Season defaults to the
        current one. "ambiguous" lists "options": pick one (a Flex table is the
        option whose division league is Flex) and call again with its
        age_group.id and division.id, or ask. "rows" [] with coverage.fixtures > 0
        means no match played yet; fixtures 0 means nothing scheduled there;
        null means it could not be checked (see "error"). Always state the
        coverage. A team with no row has not played a counted match yet."""
        viewer = Viewer.from_user(_caller().as_user())
        return await _run(
            lambda: get_standings(
                deps(),
                viewer,
                team_id=team_id,
                age_group_id=age_group_id,
                division_id=division_id,
                competition=competition,
                season_id=season_id,
            ),
            "get_standings",
        )

    @server.tool(name="list_divisions")
    async def list_divisions_tool(
        age_group: str | None = None, league: str | None = None, query: str | None = None
    ) -> DivisionsResult:
        """Divisions (conferences and Flex brackets) with teams, each with its
        league and the age groups it runs (id, name, number of teams). Use it to
        resolve a division by name, then call get_standings with division.id and
        the age group's id. Filters are optional and combine: age_group like
        "U15", league like "Homegrown" or "Flex", query part of a division or
        league name ("Northeast"). "not_found" lists "alternatives" that exist
        with fewer filters: pick one or ask."""
        viewer = Viewer.from_user(_caller().as_user())
        return await _run(
            lambda: list_divisions(deps(), viewer, age_group=age_group, league=league, query=query),
            "list_divisions",
        )

    @server.tool(name="suggest_motw_candidates")
    async def suggest_motw_candidates_tool(
        week: str | None = None,
        limit: Annotated[int, Field(ge=1, le=10)] = 5,
        pool: Literal["main", "pathway"] = "main",
        age_group: str | None = None,
    ) -> MotwCandidatesResult:
        """Match of the Week candidates for one slot: a pool and an age group. There is
        one Match of the Week per age group in each pool. pool "main" = Homegrown
        Northeast League + Flex Empire/New England/Turnpike, U15/U16/U17/U19; pool
        "pathway" = Northeast Pro Player Pathway League, U16/U17/U19. `age_group`
        (e.g. "U16") narrows to that slot; omitted ranks every age in the pool.
        Ranked by score (quality, closeness, stakes, form). `week` is any YYYY-MM-DD
        date in the wanted Monday-Sunday week; default this week (New York time).
        Each candidate carries "facts" with ids ("<match_id>:<slug>") and the
        qualification "rules" its table feeds: cite a fact id for every claim, and
        state a fact with confirmed=false only as unconfirmed. "current_pick" is the
        slot's existing pick: never replace it without asking. "candidates" [] with
        "reason" means nothing eligible that week; null with "error" means MT could
        not check. Always state "coverage"."""
        _caller()
        return await _run(
            lambda: suggest_from_deps(deps(), week, limit=limit, pool=pool, age_group=age_group),
            "suggest_motw_candidates",
        )

    @server.tool(name="get_leaderboards")
    async def get_leaderboards_tool(
        age_group: str,
        league: str = "Homegrown",
        season: str | None = None,
        limit: Annotated[int, Field(ge=1, le=LEADERS_MAX_LIMIT)] = LEADERS_DEFAULT_LIMIT,
    ) -> LeaderboardsResult:
        """Season stat boards for one league (with its Flex) at one age group, across
        every conference: points and points per game (W=3, D=1; a level score is a
        draw even when a Flex shootout decided it), goals for, goals
        against (fewest), goal difference, each total and per game; unbeaten; wins
        over pro academies. Counts completed/forfeit League + Flex results of the
        season (default current; a name like "2026-2027"). age_group like "U15".
        Ties share a rank. Every board ranks only teams with coverage.min_gp games;
        teams under it are listed once, in "unranked" (most games first, at most
        `limit`), of "unranked_count", and each board has its own "unranked_count".
        league is a top-level league (Homegrown, Academy). "no_conference" marks a
        team with no Homegrown conference (Flex only): name it as such. A team
        missing from "pro_wins" never played a pro academy: not 0 wins. This is a
        stat board, not a ranking: conferences only meet at tournaments. Always
        state coverage.note. "rows" [] with "reason" means nothing played yet;
        null "boards" with "error" means MT could not check."""
        _caller()
        return await _run(
            lambda: get_leaderboards(deps(), league, age_group, season, limit=limit),
            "get_leaderboards",
        )

    @server.tool(name="get_team_dossier")
    async def get_team_dossier_tool(
        team_id: int, age_group_id: int | None = None, for_match_id: int | None = None
    ) -> TeamDossierResult:
        """One team at one age group this season, measured inside its own tables: per
        competition (Homegrown conference, Flex conference and Pro Player Pathway kept
        separate) its position of N, W-D-L, goals, points per game and strength
        percentile within that table; clean sheets; key wins (League or Flex wins over
        teams in the top third of their own table; never a Friendly, and a pro
        academy is no key win by itself), strongest first; last 5 League/Flex results, newest
        first; streaks. Give team_id and age_group_id (from search_teams), or
        for_match_id to use the team's age in that match: "context" then says whether
        it is playing up ("playing_up_inferred" when the match does not record it;
        "playing_down" for an older side, which is not playing up).
        Every claim must cite a fact id from "facts". Never say a team is better than
        one from another conference: two conferences share no table. Null stats mean
        no counted result yet, never 0; flags "low_sample" (under 3 games) and
        "no_results" must be stated."""
        viewer = Viewer.from_user(_caller().as_user())
        return await _run(
            lambda: get_team_dossier(deps(), team_id, age_group_id, for_match_id=for_match_id, viewer=viewer),
            "get_team_dossier",
        )

    @server.tool(name="get_matchup")
    async def get_matchup_tool(match_id: int) -> MatchupResult:
        """Both teams of one match this season, side by side, each measured inside its
        own tables: "home" and "away" each carry a team dossier (as get_team_dossier
        returns for this match, so with "context" saying whether the side is playing
        up) and "badges": stat boards for the team's league at its season age where it
        is in the top 10 and top third, "rank" of "of" teams with enough games, best first, at most
        3. Badges are stat boards, not rankings: state "badges_note". "badges" null
        means MT could not check; [] means none. "match" gives the date, bracket age,
        tournament, round and "stakes" (group, elimination, none; null outside a
        tournament). "shares_conference" says whether the teams share a table;
        "previous_meetings" lists their past results at this age, every season, home
        team's goals first. A side with "dossier.error" could not be described; say
        so, the other side still stands. Every claim must cite a fact id (dossier
        "facts" or a badge "fact_id"). Never compare the two teams across
        conferences: two conferences share no table."""
        viewer = Viewer.from_user(_caller().as_user())
        return await _run(lambda: get_matchup(deps(), match_id, viewer=viewer), "get_matchup")

    @server.tool(name="get_match_preview")
    async def get_match_preview_tool(match_id: int) -> MatchPreviewResult:
        """One match before kick-off, as the match screen previews it: "match" gives the
        kick-off, venue ("location"), competition, age group and any tournament round.
        "recent_form" has each side's last 5 results ("result" W/D/L for that side);
        "common_opponents" lists opponents both sides played this season in League or
        Flex, with each side's results against them; "head_to_head" lists the two
        sides' past meetings at this birth-year cohort, every season. Scores are home
        side first; a shootout pair is in home_penalties/away_penalties. [] means
        checked and none (e.g. the sides have never met); null means it could not be
        read (see "error"). "lineups" home/away null means no lineup has been set,
        never an empty side. Players are "#7 Tom D." at most."""
        viewer = Viewer.from_user(_caller().as_user())
        return await _run(lambda: get_match_preview(deps(), match_id, viewer=viewer), "get_match_preview")

    @server.tool(name="get_match_result")
    async def get_match_result_tool(match_id: int) -> MatchResult:
        """One match after the final whistle: the score (null until played, never 0-0),
        status, "decided_by" (regulation, shootout, draw) and "winner". "goals" lists
        scorers and assists oldest first, each with minute, side and "#7 Tom D." at
        most; goals null means not recorded (the match was not live-scored), never no
        goals; "goals_unattributed" counts goals with no named scorer. "shootout" is the
        penalty shootout in the order taken: side, taker, "scored" or "missed", and
        "saved_by" the keeper when a save was recorded. shootout null means no kick
        was logged: home_penalties/away_penalties still give the totals; never invent
        kicks from them. "error" names any part that could not be read."""
        viewer = Viewer.from_user(_caller().as_user())
        return await _run(lambda: get_match_result(deps(), match_id, viewer=viewer), "get_match_result")

    @server.tool(name="get_power_rating")
    async def get_power_rating_tool(
        age_group: str,
        league: str = "Homegrown",
        season: str | None = None,
        view: Literal["national", "conference"] | None = None,
        conference: str | None = None,
        listing: Literal["homegrown", "pro_academy"] = "homegrown",
    ) -> PowerRatingResult:
        """The MT Power Rating for one league at one age group (like "U17"), from its
        latest nightly run: an Elo rating from League, Flex and tournament results
        (a shoot-out is a draw), rounded. view "national" is served only when the run
        is national (publication.national); otherwise the result is conference lists,
        "view" says which was served and publication.reason why. National view: "rank"
        and "tier" (cut-offs in "tiers"). Conference view: "rank" is null, use
        "conference_rank", and never compare ranks across conferences. "conference"
        filters to one of "conferences". rank_change_7d (places, up positive) and
        rating_change_7d compare with the run a week earlier ("movement_since"): null
        means no such run or the team was not in it, never 0. "unranked" teams have
        under coverage.min_matches matches: say "mp of needed matches", never a rank.
        Badges: "provisional", "low_cross_conference". Always state coverage.note.
        "teams" [] with "reason" means no run yet or nothing rated; null with "error"
        means MT could not check. Pro academies (MLS club academies) are not in the
        Homegrown list: listing "pro_academy" is their own list, U16, U17 and U19 only,
        on the same rating scale; never mix the two lists' ranks."""
        _caller()
        return await _run(
            lambda: get_power_rating(
                deps(), age_group, league, season, view=view, conference=conference, listing=listing
            ),
            "get_power_rating",
        )

    @server.tool(name="get_power_rating_team")
    async def get_power_rating_team_tool(
        team_id: int, age_group: str, league: str = "Homegrown", season: str | None = None
    ) -> PowerRatingTeamResult:
        """One team in the latest MT Power Rating run at one age group (team_id from
        search_teams, age_group like "U17"): rating, national "rank" (null without a
        national list) and "conference_rank", tier, badges, "sos" (mean opponent rating
        before each match, ranked toughest first within "scope"), "biggest_movers" (the
        3 matches that moved it most: opponent, score from the team's side, "expected"
        share of the points, "delta"), every rated match in "deltas" (with "competition",
        "opponent_rating", "rating_after", "doubled" for the first matches),
        "start_rating" (start + every delta = rating), "unrated" (the team's own matches
        that moved nothing, each with "reason_text"; null means unknown, never "none";
        never report one as a 0 change), and "history" (one point per week). "in_run"
        false with "reason" means the team has no rated match (or there is no run yet):
        say so, it is not a rating of 0. An unranked team needs "needed" more matches."""
        _caller()
        return await _run(
            lambda: get_power_rating_team(deps(), team_id, age_group, league, season),
            "get_power_rating_team",
        )

    @server.tool(name="list_tournaments")
    async def list_tournaments_tool(season: str | None = None) -> TournamentsResult:
        """Tournaments in MT, newest first: id, name, season, dates, location, age
        groups and match count (null = MT could not count, not 0). season like
        "2026-2027" narrows to one; default every season. Use the id with
        get_tournament, get_tournament_matches and get_tournament_standings."""
        viewer = Viewer.from_user(_caller().as_user())
        return await _run(lambda: list_tournaments(deps(), season, viewer=viewer), "list_tournaments")

    @server.tool(name="get_tournament")
    async def get_tournament_tool(
        tournament_id: int, age_group: str | None = None, competition: str | None = None
    ) -> TournamentStructureResult:
        """How one tournament is organised: per age group, the competitions it runs
        side by side (a "competition" is a sub-tournament: Showcase, GA Cup Qualifier,
        AD Cup, Pro Player Pathway, Showcase Consolation, …), each with its "key" (what
        the other tournament tools take), "format" (groups, knockout,
        groups_and_knockout, or fixtures: one-off matches with no table), "has_table",
        its rounds in order with their keys, match and played counts, first and last
        date, and "leagues": matches by the league both sides share (Homegrown,
        Academy, "mixed", "unknown" = a side MT has not placed). With age_group (like
        "U15") each competition also lists its groups and brackets: "key" (the stored
        group, e.g. "Showcase · Group 17"), "label" ("Group 17"), "kind" (group plays
        a table, bracket is knockout), "league", teams, matches, played and rounds.
        Without age_group, "groups" is null and only "group_count" is given: a large
        tournament has a hundred groups per age group. competition narrows to one."""
        viewer = Viewer.from_user(_caller().as_user())
        return await _run(
            lambda: get_tournament(deps(), tournament_id, age_group, competition, viewer=viewer),
            "get_tournament",
        )

    @server.tool(name="get_tournament_matches")
    async def get_tournament_matches_tool(
        tournament_id: int,
        age_group: str,
        competition: str | None = None,
        group: str | None = None,
        round: str | None = None,
        team_id: int | None = None,
        on_date: str | None = None,
        limit: Annotated[int, Field(ge=1, le=TOURNAMENT_MAX_LIMIT)] = TOURNAMENT_DEFAULT_LIMIT,
        offset: Annotated[int, Field(ge=0)] = 0,
    ) -> TournamentMatchesResult:
        """One age group's matches at a tournament, nested as stored: "competitions"
        (key, label) → "groups" (a group or bracket: key, label, kind, league; key null
        for a competition's fixtures outside any group) → "matches". Each match: date,
        kick-off, status, round, home and away (team, club, league), score home side
        first (null until played: a fixture has no score, never 0-0), penalties,
        "decided_by" (regulation, shootout or draw) and "winner", and "goals" oldest
        first with minute, side, team and scorer ("#7 Tom D." at most; null scorer =
        not entered). goals null = scorers not recorded, never no goals;
        "goals_unattributed" counts the score's goals with no named scorer. Filters:
        competition (key or label from get_tournament), group (key or label, e.g.
        "Group 17"), round (a round key), team_id (from search_teams), on_date
        (YYYY-MM-DD). Paged: "total" every match the filters select; pass "next_offset"
        as offset for more."""
        viewer = Viewer.from_user(_caller().as_user())
        return await _run(
            lambda: get_tournament_matches(
                deps(),
                tournament_id,
                age_group,
                competition,
                group,
                round,
                team_id,
                on_date,
                limit,
                offset,
                viewer=viewer,
            ),
            "get_tournament_matches",
        )

    @server.tool(name="get_tournament_standings")
    async def get_tournament_standings_tool(
        tournament_id: int,
        age_group: str,
        competition: str,
        group: str | None = None,
        team_id: int | None = None,
    ) -> TournamentStandingsResult:
        """Group tables of one competition at one age group (competition key or label
        from get_tournament, e.g. "showcase", "ga_cup_qualifier"). One table per group:
        position, team (club, league), played, won, drawn, lost, shootout wins and
        losses, goals for and against, goal difference, points; ordered as MLS NEXT
        ranks (points per match, then the tiebreaks). "points_rule" says how a
        shootout scores here: state it. Each table says "played" of "scheduled"
        matches: state that too. A team with played 0 has not played yet. Narrow with
        group (key or label) or team_id (the group that team played in); at most 24
        tables come back ("table_count" is all of them). applicable false with
        "reason": the competition has no table (a knockout or fixtures) — use
        get_tournament_matches. Never merge two competitions' or two groups' tables."""
        viewer = Viewer.from_user(_caller().as_user())
        return await _run(
            lambda: get_tournament_standings(
                deps(), tournament_id, age_group, competition, group, team_id, viewer=viewer
            ),
            "get_tournament_standings",
        )

    # --- my tier --------------------------------------------------------------

    @server.tool(name="get_my_team")
    async def get_my_team_tool(include_inactive: bool = False) -> MyTeamResult:
        """The caller's own team: status "team" (their team, one entry per age
        group, or just the age group they picked as "my team" — then that one
        entry is the squad they mean), "club" (their club and its teams) or
        "no_team" when none is set —
        a normal answer, not an error. Each team carries "active": it has a match
        in the current "season". A club lists only its active teams; pass
        include_inactive=true when the user asks for all of them, including
        past ones. "inactive_hidden" is how many teams were left out — say so
        when it is not 0: "teams" [] with inactive_hidden 7 means the club has
        teams but none playing this season, while [] with 0 means none you can
        see. The caller's own team is always returned, even if inactive. Use
        team_id and age_group.id from "teams" with the other tools."""
        user = _caller().as_user()
        return await _run(
            lambda: resolve_my_team(deps(), user, Viewer.from_user(user), include_inactive=include_inactive),
            "get_my_team",
        )

    # --- admin tier -----------------------------------------------------------

    @server.tool(name="list_ingest_failures")
    async def list_ingest_failures_tool(
        since: str | None = None, limit: int = 50, conflicts: bool = False
    ) -> IngestFailuresResult:
        """Admin. Names the match ingest could not resolve (team, division, league),
        open ones only, newest first; one row per name with the matches it cost.
        `since` (ISO 8601) limits to names seen since then. `stale` means unseen for
        a while: a hint to de-emphasise, never proof it is fixed. `conflicts` lists
        instead the matches where the feed disagreed with a person's result
        (score_locked, scraped_overrode_manual), one row per match."""
        _caller()
        return await _run(
            lambda: list_ingest_failures(ingest(), since=since, limit=limit, conflicts=conflicts),
            "list_ingest_failures",
        )

    @server.tool(name="resolve_ingest_failure")
    async def resolve_ingest_failure_tool(
        failure_id: int, note: Annotated[str | None, Field(max_length=500)] = None, dry_run: bool = True
    ) -> ResolveIngestFailureResult:
        """Admin. Close one ingest failure by hand, recording who and why — for a
        name fixed at the sender, which never resolves on its own. Defaults to a dry
        run that changes nothing: call again with dry_run=false to close it. The
        note should say which: "fixed at the sender" and "not a real team" differ."""
        caller = _caller()
        return await _run(
            lambda: resolve_ingest_failure(ingest(), failure_id, caller.user_id, note=note, dry_run=dry_run),
            "resolve_ingest_failure",
        )


def _client_of(ctx: ServerRequestContext[Any, Any]) -> str | None:
    request = ctx.request
    headers = getattr(request, "headers", None)
    return headers.get(CLIENT_HEADER) if headers is not None else None


class TierGate:
    """ServerMiddleware: tools/list and tools/call see only the caller's tiers."""

    def __init__(self, tool_tiers: Mapping[str, Tier]) -> None:
        self.tool_tiers = tool_tiers

    def _allowed(self, ctx: ServerRequestContext[Any, Any]) -> frozenset[Tier]:
        principal = current_principal()
        if principal is None:
            return frozenset()
        return allowed_tiers(
            principal.role, _client_of(ctx), principal.delegated, oauth=principal.oauth_client_id is not None
        )

    def _visible(self, name: str, tiers: frozenset[Tier]) -> bool:
        tier = self.tool_tiers.get(name)
        return tier is not None and tier in tiers

    async def __call__(self, ctx: ServerRequestContext[Any, Any], call_next: CallNext) -> HandlerResult:
        if ctx.method == "tools/call":
            name = str((ctx.params or {}).get("name", ""))
            if not self._visible(name, self._allowed(ctx)):
                return CallToolResult(content=[TextContent(type="text", text=f"Unknown tool: {name}")], is_error=True)
            return await call_next(ctx)

        if ctx.method == "tools/list":
            result = await call_next(ctx)
            tiers = self._allowed(ctx)
            listed = result if isinstance(result, ListToolsResult) else ListToolsResult.model_validate(result)
            listed.tools = [t for t in listed.tools if self._visible(t.name, tiers)]
            return listed

        return await call_next(ctx)


def build_server(
    verifier: MTTokenVerifier,
    deps: DepsProvider,
    *,
    issuer_url: str,
    ingest: IngestProvider,
    resource_url: str | None = None,
) -> MCPServer:
    server = MCPServer(
        name=SERVER_NAME,
        version=SERVER_VERSION,
        instructions=INSTRUCTIONS,
        token_verifier=verifier,
        # Resource-server mode only: tokens come from MT's existing login, and the
        # verifier checks each token's audience itself. With resource_url set, a 401
        # names the protected-resource metadata (RFC 9728), which is how an OAuth
        # client such as Claude's connector finds Supabase's login (SB-1970).
        # Supabase tokens carry no RFC 8707 resource, so it is not validated.
        auth=AuthSettings(
            issuer_url=issuer_url,
            resource_server_url=resource_url,
            validate_token_resource=False,
        ),
        # Outermost first: the observer also sees calls the gate refuses.
        middleware=[ToolCallObserver(TOOL_TIERS), TierGate(TOOL_TIERS)],
    )
    register_tools(server, deps, ingest)
    return server


def build_http_app(server: MCPServer, allowed_hosts: list[str]) -> Starlette:
    """The streamable-HTTP app, served at the root of wherever it is mounted.

    Stateless and JSON-only: each request stands alone, so any replica can
    answer and there is no session to pin. DNS-rebinding protection stays on,
    with the API's real host names allowed.
    """
    return server.streamable_http_app(
        streamable_http_path="/",
        stateless_http=True,
        json_response=True,
        transport_security=TransportSecuritySettings(
            enable_dns_rebinding_protection=True,
            allowed_hosts=allowed_hosts,
            allowed_origins=[],
        ),
    )


def protected_resource_routes(resource_url: str, issuer_url: str) -> list[Route]:
    """RFC 9728 metadata at the host root (SB-1970).

    The SDK serves it inside the /mcp mount, at /mcp/.well-known/...; clients look
    for it at /.well-known/oauth-protected-resource/mcp, the URL a 401 names. The
    app adds these routes at its root.
    """
    return create_protected_resource_routes(
        resource_url=AnyHttpUrl(resource_url),
        authorization_servers=[AnyHttpUrl(issuer_url)],
        resource_name="MissingTable",
    )


class ExactMountPath:
    """Serve the bare mount path ("/mcp") as the mount's root, without a redirect.

    Starlette answers "/mcp" with a 307 to "/mcp/", and behind the ingress that
    Location says http://, so Claude's connector, which calls exactly the
    advertised resource URL, never got past it (SB-1970). Rewriting the path
    before routing serves both spellings directly.
    """

    def __init__(self, app, path: str) -> None:
        self.app = app
        self.path = path.rstrip("/")

    async def __call__(self, scope, receive, send) -> None:
        if scope["type"] == "http" and scope["path"] == self.path:
            scope = {**scope, "path": self.path + "/", "raw_path": (self.path + "/").encode()}
        await self.app(scope, receive, send)
