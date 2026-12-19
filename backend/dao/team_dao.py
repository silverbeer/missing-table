"""
Team Data Access Object.

Handles all database operations related to teams including:
- Team CRUD operations
- Team-age group mappings
- Team-match type participations
- Team queries and filters
- Team-club associations
"""

import structlog
from postgrest.exceptions import APIError

from dao.base_dao import MATCHES_READ_RELATION, BaseDAO, clear_cache, dao_cache, invalidates_cache
from dao.team_sides import (
    AMBIGUOUS,
    MISSING,
    RESOLVED,
    UNKNOWN_LEAGUE,
    Candidate,
    Resolution,
    classify,
    league_named,
    sides_at_age,
    team_sides,
    top_level_league,
)

logger = structlog.get_logger()


def like_literal(text: str) -> str:
    """`text` as a LIKE pattern that matches only itself (SB-1748).

    A feed name is data, not a pattern: unescaped, 'I%' is every name that
    starts with I, and one ending in a backslash is a database error.
    """
    return text.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")


def _same_name(left: str | None, right: str) -> bool:
    """Equal apart from letter case and runs of whitespace."""
    return " ".join((left or "").split()).casefold() == " ".join(right.split()).casefold()


def _is_unqueryable_name(exc: APIError) -> bool:
    """Whether the database refused the name itself, rather than failing.

    Postgres class 22 is a data exception (a pattern or byte it cannot read);
    PGRST100 is PostgREST failing to parse the filter. Neither will be any
    different on a retry.
    """
    code = exc.code or ""
    return code.startswith("22") or code == "PGRST100"


# Cache pattern for invalidation
TEAMS_CACHE_PATTERN = "mt:dao:teams:*"


def flatten_team_mappings(team: dict) -> None:
    """Flatten a team's embedded ``team_mappings`` rows in place (SB-1468).

    A team can be registered at one age group in several divisions — e.g.
    Homegrown Northeast plus two Flex conferences. Sets:

    - ``age_groups``: each age group once, in first-seen order.
    - ``divisions_by_age_group_all``: ``{age_group_id: [division, ...]}`` —
      every division, ordered home league first, then by division id.
    - ``divisions_by_age_group``: ``{age_group_id: division}`` — the first of
      the above. Kept for older clients; it cannot represent more than one
      division, so league-aware callers must read the ``_all`` form.
    """
    home_league_id = team.get("league_id")
    age_groups: list[dict] = []
    seen: set = set()
    all_divisions: dict = {}
    for mapping in team.get("team_mappings") or []:
        age_group = mapping.get("age_groups")
        if not age_group:
            continue
        ag_id = age_group["id"]
        if ag_id not in seen:
            seen.add(ag_id)
            age_groups.append(age_group)
        division = mapping.get("divisions")
        if division:
            if division.get("leagues"):
                division["league_name"] = division["leagues"]["name"]
                division["sport_type"] = division["leagues"].get("sport_type", "soccer")
            bucket = all_divisions.setdefault(ag_id, [])
            if all(d.get("id") != division.get("id") for d in bucket):
                bucket.append(division)

    def rank(division: dict) -> tuple:
        is_home = home_league_id is not None and division.get("league_id") == home_league_id
        return (0 if is_home else 1, division.get("id") or 0)

    for bucket in all_divisions.values():
        bucket.sort(key=rank)
    team["age_groups"] = age_groups
    team["divisions_by_age_group_all"] = all_divisions
    team["divisions_by_age_group"] = {ag_id: bucket[0] for ag_id, bucket in all_divisions.items()}


def with_club(teams: list[dict], clubs: list[dict]) -> list[dict]:
    """Copies of `teams`, each with its club's id, name and crest under `club`.

    `club` is None for a team that belongs to no club, or to one not in `clubs`.
    The input is not changed, because the DAO's lists are cached (SB-2230).
    """
    by_id = {c["id"]: {"id": c["id"], "name": c.get("name"), "logo_url": c.get("logo_url")} for c in clubs}
    return [{**team, "club": by_id.get(team.get("club_id"))} for team in teams]


class TeamDAO(BaseDAO):
    """Data access object for team operations."""

    # === Team Query Methods ===

    @dao_cache("teams:all")
    def get_all_teams(self) -> list[dict]:
        """Get all teams with their age groups."""
        response = (
            self.client.table("teams")
            .select("""
            *,
            leagues!teams_league_id_fkey (
                id,
                name,
                sport_type
            ),
            team_mappings (
                age_groups (
                    id,
                    name
                ),
                divisions (
                    id,
                    name,
                    league_id,
                    leagues!divisions_league_id_fkey (
                        id,
                        name,
                        sport_type
                    )
                )
            )
        """)
            .order("name")
            .execute()
        )

        # Flatten the age groups and divisions for each team
        teams = []
        for team in response.data:
            # Extract league_name from the joined leagues table
            if team.get("leagues"):
                team["league_name"] = team["leagues"]["name"]

            flatten_team_mappings(team)
            teams.append(team)

        return teams

    @dao_cache("teams:by_match_type:{match_type_id}:{age_group_id}:{division_id}")
    def get_teams_by_match_type_and_age_group(
        self, match_type_id: int, age_group_id: int, division_id: int | None = None
    ) -> list[dict]:
        """Get teams that can participate in a specific match type and age group.

        Args:
            match_type_id: Filter by match type (e.g., League, Cup)
            age_group_id: Filter by age group (e.g., U14, U15)
            division_id: Optional - Filter by division (e.g., Bracket A for Futsal)

        Note: Due to PostgREST limitations with multiple inner joins, we query
        junction tables directly and intersect results when filtering by division.
        """
        # Get team IDs that have the required match type
        mt_response = (
            self.client.table("team_match_types")
            .select("team_id")
            .eq("match_type_id", match_type_id)
            .eq("age_group_id", age_group_id)
            .eq("is_active", True)
            .execute()
        )
        match_type_team_ids = {r["team_id"] for r in mt_response.data}

        if not match_type_team_ids:
            return []

        # If division filter is specified, intersect with division teams
        if division_id:
            div_response = (
                self.client.table("team_mappings")
                .select("team_id")
                .eq("age_group_id", age_group_id)
                .eq("division_id", division_id)
                .execute()
            )
            division_team_ids = {r["team_id"] for r in div_response.data}
            final_team_ids = match_type_team_ids & division_team_ids
        else:
            final_team_ids = match_type_team_ids

        if not final_team_ids:
            return []

        # Fetch full team data for the filtered IDs
        response = (
            self.client.table("teams")
            .select("""
                *,
                team_mappings (
                    age_groups (
                        id,
                        name
                    ),
                    divisions (
                        id,
                        name
                    )
                )
            """)
            .in_("id", list(final_team_ids))
            .order("name")
            .execute()
        )

        # Flatten the age groups and divisions for each team
        teams = []
        for team in response.data:
            flatten_team_mappings(team)
            teams.append(team)

        return teams

    @dao_cache("teams:by_age_group_mapping:{age_group_id}")
    def get_teams_by_age_group_mapping(self, age_group_id: int) -> list[dict]:
        """Get every team that has a team_mappings row for this age group.

        This is the lookup used for tournament match editing: tournament-only
        opponents (created via get_or_create_opponent_team) have a
        team_mappings row for the age group but no team_match_types row, so
        the stricter get_teams_by_match_type_and_age_group filter excludes
        them. Use this to widen the candidate set when editing a tournament
        match.
        """
        mapping_response = (
            self.client.table("team_mappings").select("team_id").eq("age_group_id", age_group_id).execute()
        )
        team_ids = list({r["team_id"] for r in mapping_response.data})
        if not team_ids:
            return []

        response = (
            self.client.table("teams")
            .select("""
                *,
                team_mappings (
                    age_groups (
                        id,
                        name
                    ),
                    divisions (
                        id,
                        name
                    )
                )
            """)
            .in_("id", team_ids)
            .order("name")
            .execute()
        )

        teams = []
        for team in response.data:
            flatten_team_mappings(team)
            teams.append(team)

        return teams

    @dao_cache("teams:by_name:{name}")
    def get_team_by_name(self, name: str) -> dict | None:
        """Get a team by name (case-insensitive exact match).

        Returns the first matching team with basic info (id, name, city).
        For match-scraper integration, this helps look up teams by name.
        """
        response = (
            self.client.table("teams").select("id, name, city, academy_team").ilike("name", name).limit(1).execute()
        )

        if response.data and len(response.data) > 0:
            return response.data[0]
        return None

    def resolve_team_by_name(self, name: str, league_id: int | None = None) -> dict | None:
        """Resolve any string a source might use for a team to the team row.

        Checks teams.name first, then team_aliases.external_name (SB-822).
        Returns None only when the name is genuinely unknown.

        This is the single resolution point every name-based lookup should use.
        Before it existed, a feed spelling a team differently did not match —
        and on the tournament path it did not fail either, it created a second
        team. 'Intercontinental Football Academy of New England' produced a
        duplicate IFA exactly that way.

        Matching is case-insensitive and whitespace-normalised on both sides,
        mirroring the unique index on lower(external_name).

        Alias rows are scoped by (external_name, league_id, source), so the same
        string CAN legitimately point at different teams in different leagues.
        Pass `league_id` when the caller knows it (match ingest does) and the
        ambiguity resolves; league-agnostic aliases (league_id IS NULL) still
        match, so scoping never loses a hit. Without it — or when the name is
        still ambiguous after scoping — this returns None rather than guessing,
        because picking the wrong team silently is worse than reporting the
        name as unresolved.

        An alias scoped to `league_id` is checked BEFORE the exact team name
        (SB-1652). Team names are globally unique, so a club's Homegrown team
        holds the bare club name ('FC Greater Boston Bolts') that the Academy
        feed also sends for the club's separate Academy team. With the exact
        name first, Academy fixtures landed on the Homegrown row and no alias
        could redirect them. A league-scoped alias is a deliberate statement
        about that league, so it wins; with none, resolution is unchanged.
        """
        normalized = " ".join((name or "").strip().split())
        if not normalized:
            return None

        rows: list[dict] | None = None
        if league_id is not None:
            rows = self._alias_rows(normalized)
            in_league = [r for r in rows if r.get("league_id") == league_id]
            if in_league:
                return self._resolve_alias_rows(normalized, in_league, league_id)

        direct = self.get_team_by_name(normalized)
        if direct:
            return direct

        if rows is None:
            rows = self._alias_rows(normalized)
        if league_id is not None:
            # A row with no league applies everywhere; a row with one applies
            # only to that league. Narrow before checking for ambiguity.
            scoped = [r for r in rows if r.get("league_id") in (None, league_id)]
            if scoped:
                rows = scoped
        if not rows:
            return None
        return self._resolve_alias_rows(normalized, rows, league_id)

    # What resolve_tournament_team reads for each candidate: the row the ingest
    # task uses, plus where the team is registered to play.
    _SIDE_COLUMNS = "id, name, city, club_id, league_id, team_mappings(age_group_id, divisions(league_id))"

    def league_rows(self) -> list[dict]:
        """Every league with its parent: what a team's side is folded with (SB-1748).

        Six rows that change a few times a year, so the ingest worker reads
        them once and hands them to resolve_tournament_team. Raises on a
        database error.
        """
        return self.client.table("leagues").select("id, name, parent_league_id").execute().data or []

    def resolve_tournament_team(
        self, name: str, age_group_id: int | None, league: str | None, leagues: list[dict] | None = None
    ) -> tuple[dict | None, Resolution]:
        """The team a tournament message's name refers to, on the right side (SB-1748).

        A tournament puts Homegrown and Academy in one event, and a club's two
        teams share a name. resolve_team_by_name takes an exact teams.name hit
        without asking which side it is on, which files an Academy fixture on
        the Homegrown team's history. Here `league` — the side as the message
        names it — decides, and a name that cannot be placed fails:

        0. A `league` that names no league MT has is UNKNOWN_LEAGUE, and no
           team is looked up: every name would otherwise fail as "wrong side",
           one misleading row per team for one wrong string.
        1. An alias scoped to the message's league (SB-1652). A deliberate
           statement about that league, so it is trusted as it stands.
        2. Every team whose name matches exactly — all of them, not the first.
        3. Aliases with no league.
        4. The side guard (dao.team_sides), on the first of 2 and 3 that found
           anything: the candidate on the hinted side at this age group, or a
           failure. With no hint, a single candidate.

        `leagues` is the rows of league_rows(), for a caller that keeps them;
        left out, they are read here when there is a hint to compare.

        Returns `(team, resolution)`; `team` is None unless the resolution is
        RESOLVED. No fuzzy matching, and nothing is created or guessed. The
        name is matched as text, never as a pattern, and one the database
        cannot be asked about at all is MISSING. Any other database error is
        raised, so a blip is retried rather than recorded as an unknown name.
        """
        normalized = " ".join((name or "").strip().split())
        if not normalized:
            return None, Resolution(MISSING)

        hint = (league or "").strip() or None
        by_id: dict[int, dict] = {}
        hint_league_id = None
        if hint:
            by_id = {row["id"]: row for row in (self.league_rows() if leagues is None else leagues)}
            hint_league_id = league_named(hint, by_id)
            if hint_league_id is None:
                return None, Resolution(UNKNOWN_LEAGUE, reason=f"unknown league '{hint}'")

        try:
            return self._place_tournament_team(normalized, age_group_id, hint, hint_league_id, by_id)
        except APIError as exc:
            if not _is_unqueryable_name(exc):
                raise
            logger.warning("Tournament team name could not be queried", team_name=normalized, code=exc.code)
            return None, Resolution(MISSING)

    def _place_tournament_team(
        self,
        normalized: str,
        age_group_id: int | None,
        hint: str | None,
        hint_league_id: int | None,
        leagues: dict[int, dict],
    ) -> tuple[dict | None, Resolution]:
        """Steps 1 to 4 of resolve_tournament_team."""
        alias_rows: list[dict] | None = None
        if hint_league_id is not None:
            alias_rows = self._exact_alias_rows(normalized)
            in_league = sorted({r["team_id"] for r in alias_rows if r.get("league_id") == hint_league_id})
            if len(in_league) > 1:
                ids = ", ".join(str(team_id) for team_id in in_league)
                return None, Resolution(AMBIGUOUS, reason=f"ambiguous: team ids {ids}")
            if in_league:
                rows = self._side_rows(ids=in_league)
                if rows:
                    return self._without_mappings(rows[0]), Resolution(RESOLVED, team_id=rows[0]["id"])

        rows = self._side_rows(name=normalized)
        if not rows:
            if alias_rows is None:
                alias_rows = self._exact_alias_rows(normalized)
            agnostic = sorted({r["team_id"] for r in alias_rows if r.get("league_id") is None})
            if agnostic:
                rows = self._side_rows(ids=agnostic)

        candidates = []
        for row in rows:
            mappings = [
                (mapping.get("age_group_id"), (mapping.get("divisions") or {}).get("league_id"))
                for mapping in row.get("team_mappings") or []
            ]
            candidates.append(
                Candidate(
                    team_id=row["id"],
                    sides=team_sides(mappings, row.get("league_id"), age_group_id, leagues),
                    sides_at_age=sides_at_age(mappings, age_group_id, leagues),
                )
            )
        # The hint is compared as its top-level league, as a team's sides are.
        resolution = classify(candidates, top_level_league(hint_league_id, leagues) or hint)
        if resolution.status != RESOLVED:
            self._log_unresolved(normalized, hint, age_group_id, resolution)
            return None, resolution
        team = next(row for row in rows if row["id"] == resolution.team_id)
        return self._without_mappings(team), resolution

    def _log_unresolved(self, normalized: str, hint: str | None, age_group_id: int | None, resolution) -> None:
        """Warn that a tournament name was not placed.

        Its own method so that a caller classifying a whole event's names at
        once (dao.ingest_plan_dao, SB-1763) can report them itself instead of
        logging fifteen hundred lines. Ingest logs every one, as it did.
        """
        logger.warning(
            "Tournament team name not resolved",
            team_name=normalized,
            league=hint,
            age_group_id=age_group_id,
            status=resolution.status,
            reason=resolution.reason,
        )

    def _side_rows(self, *, name: str | None = None, ids: list[int] | None = None) -> list[dict]:
        """Teams by exact name or by id, each with its mappings' leagues."""
        query = self.client.table("teams").select(self._SIDE_COLUMNS)
        if ids is not None:
            return query.in_("id", ids).execute().data or []
        rows = query.ilike("name", like_literal(name)).execute().data or []
        # PostgREST still reads * as a wildcard; keep exact hits only.
        return [row for row in rows if _same_name(row.get("name"), name)]

    def _exact_alias_rows(self, normalized: str) -> list[dict]:
        """team_aliases rows whose external_name is this name, any league.

        _alias_rows, which league messages keep, hands the name to ilike as a
        pattern. A tournament name is matched as text: escaped, then checked.
        """
        rows = (
            self.client.table("team_aliases")
            .select("team_id, league_id, source, external_name")
            .ilike("external_name", like_literal(normalized))
            .execute()
        ).data or []
        return [row for row in rows if _same_name(row.get("external_name"), normalized)]

    @staticmethod
    def _without_mappings(row: dict) -> dict:
        return {key: value for key, value in row.items() if key != "team_mappings"}

    def alias_conflict(self, name: str, team_id: int, league_id: int | None = None) -> dict | None:
        """The team an alias for `team_id` would collide with, or None.

        Without a league, any other team the string already resolves to is a
        collision. With one, only a team the string reaches *inside that
        league* is: an Academy-scoped 'FC Greater Boston Bolts' pointing at
        the club's Academy team does not collide with the Homegrown team that
        owns the bare name (SB-1652). That case is the reason league-scoped
        aliases exist.
        """
        normalized = " ".join((name or "").strip().split())
        if league_id is None:
            existing = self.resolve_team_by_name(normalized)
            return existing if existing and existing["id"] != team_id else None

        for row in self._alias_rows(normalized):
            if row["team_id"] == team_id:
                continue
            if row.get("league_id") == league_id or (
                row.get("league_id") is None and self._team_league_id(row["team_id"]) == league_id
            ):
                return self.get_team_by_id(row["team_id"])

        direct = self.get_team_by_name(normalized)
        if direct and direct["id"] != team_id and self._team_league_id(direct["id"]) == league_id:
            return direct
        return None

    def _team_league_id(self, team_id: int) -> int | None:
        response = self.client.table("teams").select("league_id").eq("id", team_id).limit(1).execute()
        return response.data[0].get("league_id") if response.data else None

    def _alias_rows(self, normalized: str) -> list[dict]:
        """Every team_aliases row whose external_name matches, any league."""
        alias_resp = (
            self.client.table("team_aliases")
            .select("team_id, league_id, source")
            .ilike("external_name", normalized)
            .execute()
        )
        return alias_resp.data or []

    def _resolve_alias_rows(self, normalized: str, rows: list[dict], league_id: int | None) -> dict | None:
        """The team the alias rows point at, or None if they disagree."""
        team_ids = {r["team_id"] for r in rows}
        if len(team_ids) > 1:
            logger.warning(
                "Alias is ambiguous across leagues — refusing to guess",
                alias=normalized,
                league_id=league_id,
                team_ids=sorted(team_ids),
            )
            return None

        team_id = rows[0]["team_id"]
        resolved = self.get_team_by_id(team_id)
        if resolved:
            logger.info(
                "Resolved team via alias",
                alias=normalized,
                team_id=team_id,
                team_name=resolved.get("name"),
                source=rows[0].get("source"),
            )
        return resolved

    # Words too generic to be a useful near-match signal — every other club is
    # a "Soccer Club" and matching on that returns noise, not candidates.
    _SIMILAR_STOPWORDS = frozenset({"city", "club", "team", "boys", "girls", "academy", "united", "soccer", "football"})

    def reconcile_names(self, names: list[str], league_id: int | None = None, similar_limit: int = 5) -> list[dict]:
        """Report which of these names MT already knows. Creates nothing (SB-823).

        The point is to let a load be dry-run before it writes. The failure this
        prevents is not a crash — it is `get_or_create_opponent_team` quietly
        inventing a lightweight team on a miss, which is how a duplicate IFA
        appeared and had to be merged back by hand.

        Each result carries a status:
          known    the name matches teams.name outright
          alias    it resolved through team_aliases to a different canonical name
          unknown  MT has never seen it

        `alias` is reported separately from `known` on purpose. Both mean "will
        resolve", but an alias hit tells the reader the feed and the database
        disagree on spelling, which is worth seeing even when nothing is broken.

        For unknown names, near-matches are returned. A name one word away from
        an existing team is the signal a human needs — and this endpoint
        deliberately does NOT guess from it. Whether "Red Bull New York" is a
        rename of "New York Red Bulls" or a new club is a human judgement; the
        evidence that settled it was the crest still being served from
        kitman.imgix.net/newyorkredbulls/, which no string comparison would
        think to look at.
        """
        results: list[dict] = []
        for raw in names:
            normalized = " ".join((raw or "").strip().split())
            if not normalized:
                results.append({"name": raw, "status": "unknown", "similar": []})
                continue

            direct = self.get_team_by_name(normalized)
            if direct:
                results.append({"name": raw, "status": "known", "team_id": direct["id"], "team_name": direct["name"]})
                continue

            resolved = self.resolve_team_by_name(normalized, league_id=league_id)
            if resolved:
                results.append(
                    {"name": raw, "status": "alias", "team_id": resolved["id"], "team_name": resolved.get("name")}
                )
                continue

            results.append(
                {"name": raw, "status": "unknown", "similar": self._similar_teams(normalized, similar_limit)}
            )

        return results

    def _similar_teams(self, normalized: str, limit: int) -> list[dict]:
        """Teams whose name shares a significant word with this one."""
        words = [w for w in normalized.split() if len(w) >= 4 and w.lower() not in self._SIMILAR_STOPWORDS]
        seen: set[int] = set()
        out: list[dict] = []
        for word in words:
            try:
                rows = (
                    self.client.table("teams")
                    .select("id, name, club_id, division_id")
                    .ilike("name", f"%{word}%")
                    .limit(limit)
                    .execute()
                ).data or []
            except Exception:
                logger.exception("Near-match lookup failed", word=word)
                continue
            for row in rows:
                if row["id"] not in seen:
                    seen.add(row["id"])
                    out.append(row)
            if len(out) >= limit:
                break
        return out[:limit]

    @invalidates_cache(TEAMS_CACHE_PATTERN)
    def add_team_alias(
        self,
        team_id: int,
        external_name: str,
        source: str = "mlssoccer.com",
        kind: str = "feed_variant",
        league_id: int | None = None,
    ) -> dict:
        """Record a string that should resolve to this team.

        league_id is optional: a former name belongs to the club, not to a
        league. source records which external system uses the spelling, which
        matters now that MLS Next has moved from mlssoccer.com to kitman.
        """
        row = {
            "team_id": team_id,
            "external_name": " ".join(external_name.strip().split()),
            "source": source,
            "kind": kind,
            "league_id": league_id,
        }
        response = self.client.table("team_aliases").insert(row).execute()
        return response.data[0] if response.data else {}

    def get_team_aliases(self, team_id: int) -> list[dict]:
        """Every alias recorded for a team."""
        response = (
            self.client.table("team_aliases")
            .select("id, external_name, source, kind, league_id, created_at")
            .eq("team_id", team_id)
            .order("external_name")
            .execute()
        )
        return response.data or []

    def merge_team(self, from_id: int, into_id: int, dry_run: bool = True) -> dict:
        """Fold a duplicate team into its canonical row (SB-1822).

        One transaction in the database (merge_team RPC): matches, mappings,
        rosters, follows and every other team reference move to `into_id`,
        collisions are dropped, the source name is kept as a former_name alias
        so the feed still resolves it, and the source team is deleted. A dry
        run reports the same per-table counts and changes nothing. A real run
        raises while the dry run lists blockers.
        """
        response = self.client.rpc("merge_team", {"p_from": from_id, "p_into": into_id, "p_dry_run": dry_run}).execute()
        if not dry_run:
            # Matches, standings, stats and rosters all moved, not just teams.
            clear_cache("mt:dao:*")
        return response.data or {}

    def get_team_by_name_and_division(self, name: str, division_id: int | None) -> dict | None:
        """Get a team by name (exact match, case-sensitive) within a specific division.

        Matches the teams_name_division_unique DB constraint exactly: team
        names are unique within a division (and within the (name, NULL) slot
        for guest/tournament teams with no division). The constraint is
        case-sensitive, so this lookup is too — anything else risks returning
        the wrong row when two rows differ only by case. Used by the
        create-team endpoint to recover the existing row when the DB raises
        that unique violation, so the endpoint becomes idempotent.

        Returns the full team row if found, None otherwise.
        """
        query = self.client.table("teams").select("*").eq("name", name)
        query = query.is_("division_id", "null") if division_id is None else query.eq("division_id", division_id)
        response = query.limit(1).execute()
        if response.data and len(response.data) > 0:
            return response.data[0]
        return None

    @dao_cache("teams:by_id:{team_id}")
    def get_team_by_id(self, team_id: int) -> dict | None:
        """Get a team by ID.

        Returns team info (id, name, city, club_id).
        """
        response = self.client.table("teams").select("id, name, city, club_id").eq("id", team_id).limit(1).execute()

        if response.data and len(response.data) > 0:
            return response.data[0]
        return None

    @dao_cache("teams:with_details:{team_id}")
    def get_team_with_details(self, team_id: int) -> dict | None:
        """Get a team with club, league, division, and age group details.

        Returns enriched team info for the team roster page header.
        """
        response = (
            self.client.table("teams")
            .select("""
                id, name, city, academy_team, league_id, instagram_handle, instagram_hashtags,
                club:clubs(id, name, logo_url, primary_color, secondary_color, instagram_handle, instagram_hashtags),
                division:divisions(id, name),
                age_group:age_groups(id, name)
            """)
            .eq("id", team_id)
            .limit(1)
            .execute()
        )

        if not response.data or len(response.data) == 0:
            return None

        team = response.data[0]
        result = {
            "id": team.get("id"),
            "name": team.get("name"),
            "city": team.get("city"),
            "academy_team": team.get("academy_team"),
            "club": team.get("club"),
            "league": None,
            "division": team.get("division"),
            "age_group": team.get("age_group"),
            # SB-2037. The team's own; a null handle falls back to the club's.
            "instagram_handle": team.get("instagram_handle"),
            "instagram_hashtags": team.get("instagram_hashtags"),
        }

        # Fetch league separately (no FK relationship)
        league_id = team.get("league_id")
        if league_id:
            league_response = self.client.table("match_types").select("id, name").eq("id", league_id).limit(1).execute()
            if league_response.data and len(league_response.data) > 0:
                result["league"] = league_response.data[0]

        return result

    def get_my_club(self, club_id: int) -> dict | None:
        """The club header for My Club (SB-2222). Raises on a failed read."""
        rows = (
            self.client.table("clubs")
            .select("id, name, logo_url, primary_color, secondary_color")
            .eq("id", club_id)
            .limit(1)
            .execute()
            .data
        )
        return rows[0] if rows else None

    def get_my_club_rows(self, club_id: int, season_id: int | None) -> dict[str, list[dict]]:
        """Everything My Club's team picker is built from (SB-2222).

        Raises on a failed read: an empty picker would say the club has no
        teams. Rows only; ``my_club.team_options`` holds the rules.
        """
        teams = (
            self.client.table("teams")
            .select("id, name, league_id, team_mappings(age_group_id, divisions(id, name, league_id))")
            .eq("club_id", club_id)
            .execute()
            .data
            or []
        )
        leagues = (
            self.client.table("leagues").select("id, name, parent_league_id, display_order, is_active").execute().data
            or []
        )
        age_groups = self.client.table("age_groups").select("id, name").execute().data or []

        team_ids = [t["id"] for t in teams]
        matches: list[dict] = []
        squad_rows: list[dict] = []
        if team_ids and season_id is not None:
            # One read per team keeps each far under PostgREST's
            # 1,000-row page, which would drop rows without an error.
            columns = "home_team_id, away_team_id, age_group_id, home_age_group_id, away_age_group_id"
            for team_id in team_ids:
                matches += (
                    self.client.table("matches")
                    .select(columns)
                    .eq("season_id", season_id)
                    .or_(f"home_team_id.eq.{team_id},away_team_id.eq.{team_id}")
                    .execute()
                    .data
                    or []
                )
            squad_rows = (
                self.client.table("players")
                .select("team_id, age_group_id")
                .in_("team_id", team_ids)
                .eq("season_id", season_id)
                .eq("is_active", True)
                .execute()
                .data
                or []
            )
        return {
            "teams": teams,
            "leagues": leagues,
            "age_groups": age_groups,
            "matches": matches,
            "squad_rows": squad_rows,
        }

    @dao_cache("teams:club_basic:{club_id}")
    def get_club_teams_basic(self, club_id: int) -> list[dict]:
        """Get teams for a club without match/player counts."""
        response = (
            self.client.table("teams_with_league_badges")
            .select("id,name,club_id,league_id,league_name,mapping_league_names")
            .eq("club_id", club_id)
            .order("name")
            .execute()
        )
        return [*response.data]

    @dao_cache("teams:club:{club_id}:test{include_test}")
    def get_club_teams(self, club_id: int, include_test: bool = False) -> list[dict]:
        """Get all teams for a club across all leagues.

        Args:
            club_id: The club ID from the clubs table
            include_test: SB-591 test partition gate for the match counts

        Returns:
            List of teams belonging to this club with team_mappings included,
            plus match_count, player_count, age_group_name, and division_name
        """
        response = (
            self.client.table("teams")
            .select("""
            *,
            leagues!teams_league_id_fkey (
                id,
                name
            ),
            team_mappings (
                age_groups (
                    id,
                    name
                ),
                divisions (
                    id,
                    name,
                    league_id,
                    leagues!divisions_league_id_fkey (
                        id,
                        name
                    )
                )
            )
        """)
            .eq("club_id", club_id)
            .order("name")
            .execute()
        )

        # Get team IDs for batch counting
        team_ids = [team["id"] for team in response.data]

        # Get match counts for all teams in one query
        match_counts: dict[int, int] = {}
        if team_ids:
            # SB-591: count through the test-partition view so a test fixture
            # never inflates a real team's match count.
            home_q = self.client.table(MATCHES_READ_RELATION).select("home_team_id").in_("home_team_id", team_ids)
            away_q = self.client.table(MATCHES_READ_RELATION).select("away_team_id").in_("away_team_id", team_ids)
            if not include_test:
                home_q = home_q.eq("is_test", False)
                away_q = away_q.eq("is_test", False)
            home_matches = home_q.execute()
            away_matches = away_q.execute()
            for match in home_matches.data:
                tid = match["home_team_id"]
                match_counts[tid] = match_counts.get(tid, 0) + 1
            for match in away_matches.data:
                tid = match["away_team_id"]
                match_counts[tid] = match_counts.get(tid, 0) + 1

        # Get player counts for all teams in one query
        player_counts: dict[int, int] = {}
        if team_ids:
            players = self.client.table("user_profiles").select("team_id").in_("team_id", team_ids).execute()
            for player in players.data:
                tid = player["team_id"]
                player_counts[tid] = player_counts.get(tid, 0) + 1

        # Process teams to add league_name and age_groups
        teams = []
        for team in response.data:
            team_data = {**team}
            if team.get("leagues"):
                team_data["league_name"] = team["leagues"].get("name")
            else:
                team_data["league_name"] = None

            age_groups = []
            first_division_name = None
            if team.get("team_mappings"):
                seen_age_groups = set()
                for mapping in team["team_mappings"]:
                    if mapping.get("age_groups"):
                        ag_id = mapping["age_groups"]["id"]
                        if ag_id not in seen_age_groups:
                            age_groups.append(mapping["age_groups"])
                            seen_age_groups.add(ag_id)
                    if first_division_name is None and mapping.get("divisions"):
                        first_division_name = mapping["divisions"].get("name")
            team_data["age_groups"] = age_groups
            team_data["age_group_name"] = age_groups[0]["name"] if age_groups else None
            team_data["division_name"] = first_division_name
            team_data["match_count"] = match_counts.get(team["id"], 0)
            team_data["player_count"] = player_counts.get(team["id"], 0)

            teams.append(team_data)

        return teams

    # === Team CRUD Methods ===

    @invalidates_cache(TEAMS_CACHE_PATTERN)
    def add_team(
        self,
        name: str,
        city: str,
        age_group_ids: list[int],
        match_type_ids: list[int] | None = None,
        division_id: int | None = None,
        club_id: int | None = None,
        academy_team: bool = False,
    ) -> dict | None:
        """Add a new team with age groups, division, and optional club.

        Args:
            name: Team name
            city: Team city
            age_group_ids: List of age group IDs (required, at least one)
            match_type_ids: List of match type IDs (optional)
            division_id: Division ID (optional, only required for league teams)
            club_id: Optional club ID
            academy_team: Whether this is an academy team

        Returns:
            The created team row dict on success, None on failure. Callers
            that previously checked truthiness (`if add_team(...)`) keep working.
        """
        logger.info(
            "Creating team",
            team_name=name,
            city=city,
            age_group_count=len(age_group_ids),
            match_type_count=len(match_type_ids) if match_type_ids else 0,
            division_id=division_id,
            club_id=club_id,
            academy_team=academy_team,
        )

        # Validate required fields
        if not age_group_ids or len(age_group_ids) == 0:
            raise ValueError("Team must have at least one age group")

        # Get league_id from division (if division provided)
        league_id = None
        if division_id is not None:
            division_response = self.client.table("divisions").select("league_id").eq("id", division_id).execute()
            if not division_response.data:
                raise ValueError(f"Division {division_id} not found")
            league_id = division_response.data[0]["league_id"]

        # Insert team
        team_data = {
            "name": name,
            "city": city,
            "academy_team": academy_team,
            "club_id": club_id,
            "league_id": league_id,
            "division_id": division_id,
        }
        team_response = self.client.table("teams").insert(team_data).execute()

        if not team_response.data:
            return None

        created_team = team_response.data[0]
        team_id = created_team["id"]
        logger.info("Team record created", team_id=team_id, team_name=name)

        # Add age group associations
        for age_group_id in age_group_ids:
            data = {
                "team_id": team_id,
                "age_group_id": age_group_id,
                "division_id": division_id,
            }
            self.client.table("team_mappings").insert(data).execute()

        # Add game type participations
        if match_type_ids:
            for match_type_id in match_type_ids:
                for age_group_id in age_group_ids:
                    match_type_data = {
                        "team_id": team_id,
                        "match_type_id": match_type_id,
                        "age_group_id": age_group_id,
                        "is_active": True,
                    }
                    self.client.table("team_match_types").insert(match_type_data).execute()

        logger.info(
            "Team creation completed",
            team_id=team_id,
            team_name=name,
            age_groups=len(age_group_ids),
            match_types=len(match_type_ids) if match_type_ids else 0,
        )
        return created_team

    @invalidates_cache(TEAMS_CACHE_PATTERN)
    def update_team(
        self,
        team_id: int,
        name: str,
        city: str,
        academy_team: bool = False,
        club_id: int | None = None,
    ) -> dict | None:
        """Update a team."""
        update_data = {
            "name": name,
            "city": city,
            "academy_team": academy_team,
            "club_id": club_id,
        }
        logger.debug("DAO update_team", team_id=team_id, update_data=update_data)

        result = self.client.table("teams").update(update_data).eq("id", team_id).execute()

        return result.data[0] if result.data else None

    @invalidates_cache(TEAMS_CACHE_PATTERN)
    def delete_team(self, team_id: int) -> bool:
        """Delete a team and its related data.

        Cascades deletion of:
        - team_mappings (FK constraint)
        - team_match_types (FK constraint)
        - matches where team is home or away (FK constraint)
        """
        # Delete team_mappings first (FK constraint)
        self.client.table("team_mappings").delete().eq("team_id", team_id).execute()

        # Delete team_match_types (FK constraint)
        self.client.table("team_match_types").delete().eq("team_id", team_id).execute()

        # Delete matches where this team participates (FK constraint)
        self.client.table("matches").delete().eq("home_team_id", team_id).execute()
        self.client.table("matches").delete().eq("away_team_id", team_id).execute()

        # Now delete the team
        result = self.client.table("teams").delete().eq("id", team_id).execute()
        return len(result.data) > 0

    # === Team Mapping Methods ===

    @invalidates_cache(TEAMS_CACHE_PATTERN)
    def update_team_division(self, team_id: int, age_group_id: int, division_id: int) -> bool:
        """Update the division for a team in a specific age group."""
        response = (
            self.client.table("team_mappings")
            .update({"division_id": division_id})
            .eq("team_id", team_id)
            .eq("age_group_id", age_group_id)
            .execute()
        )
        return bool(response.data)

    @invalidates_cache(TEAMS_CACHE_PATTERN)
    def ensure_team_mapping(self, team_id: int, age_group_id: int, division_id: int) -> bool:
        """Register a team in an age group and division if it is not already.

        Idempotent, and deliberately narrower than create_team_mapping: it
        writes the team_mappings row and nothing else. The ingest path calls
        this per match, and create_team_mapping also rewrites
        teams.league_id/division_id — which SB-835 showed cannot represent a
        club that plays different divisions at different age groups, so having
        a match ingest churn them would make that worse.

        Returns True when a row was created.

        Never raises: a match landing matters more than its registration row,
        and this runs inside match ingest.
        """
        try:
            existing = (
                self.client.table("team_mappings")
                .select("id")
                .eq("team_id", team_id)
                .eq("age_group_id", age_group_id)
                .eq("division_id", division_id)
                .limit(1)
                .execute()
            )
            if existing.data:
                return False

            self.client.table("team_mappings").insert(
                {"team_id": team_id, "age_group_id": age_group_id, "division_id": division_id}
            ).execute()
            return True
        except Exception:
            logger.exception(
                "Could not ensure team mapping",
                team_id=team_id,
                age_group_id=age_group_id,
                division_id=division_id,
            )
            return False

    @invalidates_cache(TEAMS_CACHE_PATTERN)
    def create_team_mapping(self, team_id: int, age_group_id: int, division_id: int) -> dict:
        """Create a team mapping, update team's league_id, and enable League match participation.

        When assigning a team to a division (which belongs to a league), this method:
        1. Updates the team's league_id to match the division's league
        2. Creates the team_mapping entry
        3. Auto-creates a team_match_types entry for League matches (match_type_id=1)
        """
        # Get the league_id from the division
        division_response = self.client.table("divisions").select("league_id").eq("id", division_id).execute()
        if division_response.data:
            league_id = division_response.data[0]["league_id"]
            self.client.table("teams").update(
                {
                    "league_id": league_id,
                    "division_id": division_id,
                }
            ).eq("id", team_id).execute()

        # Create the team mapping
        result = (
            self.client.table("team_mappings")
            .insert(
                {
                    "team_id": team_id,
                    "age_group_id": age_group_id,
                    "division_id": division_id,
                }
            )
            .execute()
        )

        # Auto-create team_match_types entry for League matches
        LEAGUE_MATCH_TYPE_ID = 1
        existing = (
            self.client.table("team_match_types")
            .select("id")
            .eq("team_id", team_id)
            .eq("match_type_id", LEAGUE_MATCH_TYPE_ID)
            .eq("age_group_id", age_group_id)
            .execute()
        )
        if not existing.data:
            self.client.table("team_match_types").insert(
                {
                    "team_id": team_id,
                    "match_type_id": LEAGUE_MATCH_TYPE_ID,
                    "age_group_id": age_group_id,
                    "is_active": True,
                }
            ).execute()
            logger.info(
                "Auto-created team_match_types entry for League",
                team_id=team_id,
                age_group_id=age_group_id,
            )

        return result.data[0]

    @invalidates_cache(TEAMS_CACHE_PATTERN)
    def delete_team_mapping(self, team_id: int, age_group_id: int, division_id: int) -> bool:
        """Delete a team mapping."""
        result = (
            self.client.table("team_mappings")
            .delete()
            .eq("team_id", team_id)
            .eq("age_group_id", age_group_id)
            .eq("division_id", division_id)
            .execute()
        )
        return len(result.data) > 0

    @invalidates_cache(TEAMS_CACHE_PATTERN)
    def update_team_club(self, team_id: int, club_id: int | None) -> dict:
        """Update the club for a team.

        Args:
            team_id: The team ID to update
            club_id: The club ID to assign (or None to remove club association)

        Returns:
            Updated team dict
        """
        result = self.client.table("teams").update({"club_id": club_id}).eq("id", team_id).execute()
        if not result.data or len(result.data) == 0:
            raise ValueError(f"Failed to update club for team {team_id}")
        return result.data[0]

    # === Team Match Type Participation Methods ===

    def get_team_match_type_participation(self, team_id: int) -> list[dict]:
        """Get a team's active per-age-group match-type participation rows.

        Returns [{match_type_id, age_group_id}] for rows with is_active=True.
        Used by the admin per-age participation matrix to render current state.
        """
        response = (
            self.client.table("team_match_types")
            .select("match_type_id, age_group_id")
            .eq("team_id", team_id)
            .eq("is_active", True)
            .execute()
        )
        return response.data

    def add_team_match_type_participation(self, team_id: int, match_type_id: int, age_group_id: int) -> bool:
        """Add (or reactivate) a team's participation in a match type + age group.

        remove_team_match_type_participation soft-deletes (is_active=False), so a
        prior removal leaves a row that a blind insert would collide with on the
        (team, match_type, age_group) unique key. Reactivate it when present;
        otherwise insert a fresh row.
        """
        try:
            existing = (
                self.client.table("team_match_types")
                .select("id")
                .eq("team_id", team_id)
                .eq("match_type_id", match_type_id)
                .eq("age_group_id", age_group_id)
                .execute()
            )
            if existing.data:
                self.client.table("team_match_types").update({"is_active": True}).eq(
                    "id", existing.data[0]["id"]
                ).execute()
            else:
                self.client.table("team_match_types").insert(
                    {
                        "team_id": team_id,
                        "match_type_id": match_type_id,
                        "age_group_id": age_group_id,
                        "is_active": True,
                    }
                ).execute()
            return True
        except Exception:
            logger.exception("Error adding team match type participation")
            return False

    def remove_team_match_type_participation(self, team_id: int, match_type_id: int, age_group_id: int) -> bool:
        """Remove a team's participation in a specific match type and age group."""
        try:
            self.client.table("team_match_types").update({"is_active": False}).eq("team_id", team_id).eq(
                "match_type_id", match_type_id
            ).eq("age_group_id", age_group_id).execute()
            return True
        except Exception:
            logger.exception("Error removing team match type participation")
            return False

    # === Other Query Methods (not cached) ===

    def get_teams_by_club_ids(self, club_ids: list[int]) -> list[dict]:
        """Get teams for multiple clubs without match/player counts.

        This is optimized for admin club listings that only need team details.
        """
        if not club_ids:
            return []

        response = (
            self.client.table("teams_with_league_badges")
            .select("id,name,club_id,league_id,league_name,mapping_league_names")
            .in_("club_id", club_ids)
            .order("name")
            .execute()
        )

        return [{**team} for team in response.data]

    def get_club_for_team(self, team_id: int) -> dict | None:
        """Get the club for a team.

        Args:
            team_id: The team ID

        Returns:
            Club dict if team belongs to a club, None otherwise
        """
        team_response = self.client.table("teams").select("club_id").eq("id", team_id).execute()
        if not team_response.data or len(team_response.data) == 0:
            return None

        club_id = team_response.data[0].get("club_id")
        if not club_id:
            return None

        club_response = self.client.table("clubs").select("*").eq("id", club_id).execute()
        if club_response.data and len(club_response.data) > 0:
            return club_response.data[0]
        return None

    def get_team_game_counts(self, include_test: bool = False) -> dict[int, int]:
        """Get game counts for all teams in a single optimized query.

        Returns a dictionary mapping team_id -> game_count.

        include_test gates the SB-591 test partition. The RPC applies the same
        rule server-side; the Python fallback below mirrors it.
        """
        try:
            response = self.client.rpc("get_team_game_counts", {"p_include_test": include_test}).execute()

            if not response.data:
                # Fallback to Python aggregation
                fallback = self.client.table(MATCHES_READ_RELATION).select("home_team_id,away_team_id")
                if not include_test:
                    fallback = fallback.eq("is_test", False)
                matches = fallback.execute()
                counts: dict[int, int] = {}
                for match in matches.data:
                    home_id = match["home_team_id"]
                    away_id = match["away_team_id"]
                    counts[home_id] = counts.get(home_id, 0) + 1
                    counts[away_id] = counts.get(away_id, 0) + 1
                return counts

            return {row["team_id"]: row["game_count"] for row in response.data}
        except Exception:
            logger.exception("Error getting team game counts")
            return {}
