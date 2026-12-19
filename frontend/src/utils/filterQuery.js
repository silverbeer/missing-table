/**
 * The Table and Fixtures filters as an address (SB-2172).
 *
 *   /?age=&season=&league=&division=&type=
 *   /fixtures?team=&club=&age=&season=&division=&type=&view=
 *
 * Fixtures also reads `league=`, never writes it: a link from a profile that
 * names a league (and no team) picks the viewer's club's team in it.
 *
 * Ids are numbers. Fixtures' `division` is a comma list (its chips are
 * multi-select); `type` is a match-type id, `qualifying`, `rating` (League +
 * Flex + rated tournaments, SB-2186), or `all`. The
 * Table's `type` is a competition name or `qualifying`. A value that does
 * not parse reads as absent, never as zero.
 *
 * My Club is `/my-club[/golden-boot|/pitch]?team=&age=` (SB-2222, SB-2223).
 *
 * Pure: the views never see this. App.vue reads a query into their initial
 * filters and writes their `filters-changed` back.
 */

const positiveInt = value => {
  if (typeof value !== 'string' || !/^\d+$/.test(value)) return null;
  const n = Number(value);
  return Number.isSafeInteger(n) && n > 0 ? n : null;
};

const text = value =>
  typeof value === 'string' && value.trim() ? value.trim() : null;

const idList = value =>
  typeof value === 'string'
    ? value
        .split(',')
        .map(positiveInt)
        .filter(n => n !== null)
    : [];

/** What a Fixtures address asks for; `null` for each field it does not name. */
export function readFixturesQuery(query = {}) {
  const type = text(query.type);
  return {
    teamId: positiveInt(query.team),
    clubId: positiveInt(query.club),
    leagueId: positiveInt(query.league),
    ageGroupId: positiveInt(query.age),
    seasonId: positiveInt(query.season),
    divisionIds: query.division == null ? null : idList(query.division),
    // undefined: not named. null: every competition. Else an id, 'qualifying' or 'rating'.
    matchTypeId:
      type === null
        ? undefined
        : type === 'all'
          ? null
          : type === 'qualifying' || type === 'rating'
            ? type
            : (positiveInt(type) ?? undefined),
    viewTab: ['myclub', 'all'].includes(query.view) ? query.view : null,
  };
}

/** True when the address names at least one Fixtures filter. */
export function namesFixtures(link) {
  return Object.entries(link).some(([key, value]) =>
    key === 'matchTypeId' ? value !== undefined : value != null
  );
}

/** The Fixtures filters on screen, as a query. */
export function fixturesQuery({
  teamId = null,
  clubId = null,
  ageGroupId = null,
  seasonId = null,
  divisionIds = [],
  matchTypeId = null,
  viewTab = null,
} = {}) {
  const query = {};
  if (teamId) query.team = String(teamId);
  if (clubId) query.club = String(clubId);
  if (ageGroupId) query.age = String(ageGroupId);
  if (seasonId) query.season = String(seasonId);
  if (divisionIds?.length) query.division = divisionIds.join(',');
  query.type = matchTypeId == null ? 'all' : String(matchTypeId);
  if (viewTab) query.view = viewTab;
  return query;
}

/** What a Table address asks for; `null` for each field it does not name. */
export function readTableQuery(query = {}) {
  return {
    ageGroupId: positiveInt(query.age),
    seasonId: positiveInt(query.season),
    leagueId: positiveInt(query.league),
    divisionId: positiveInt(query.division),
    matchType: text(query.type),
  };
}

/** True when the address names at least one Table filter. */
export const namesTable = link => Object.values(link).some(v => v != null);

/** The Table filters on screen, as a query. */
export function tableQuery({
  ageGroupId = null,
  seasonId = null,
  leagueId = null,
  divisionId = null,
  matchType = null,
} = {}) {
  const query = {};
  if (ageGroupId) query.age = String(ageGroupId);
  if (seasonId) query.season = String(seasonId);
  if (leagueId) query.league = String(leagueId);
  if (divisionId) query.division = String(divisionId);
  if (matchType) query.type = matchType;
  return query;
}

/**
 * A team's fixtures, from the Table, Leaderboards or Power Rating
 * (SB-2154, SB-2172). Team, club, age group and season; never a conference,
 * which would hide some of that team's fixtures (SB-1116).
 *
 * `matchTypeId` (SB-2187): the Table's competition, so League + Flex there
 * opens League + Flex here — the viewer chose it. A match-type id or
 * 'qualifying'. Fixtures shows All instead when the team has no chip for it,
 * so it never hides fixtures behind an unlit filter (SB-849).
 */
export function teamFixturesQuery({
  teamId = null,
  clubId = null,
  ageGroupId = null,
  seasonId = null,
  matchTypeId = null,
} = {}) {
  const query = {};
  if (teamId) query.team = String(teamId);
  if (clubId) query.club = String(clubId);
  if (ageGroupId) query.age = String(ageGroupId);
  if (seasonId) query.season = String(seasonId);
  if (matchTypeId) query.type = String(matchTypeId);
  return query;
}

/** What a My Club address shows; `null` for a team or age it does not name. */
export const readMyClubRoute = route => ({
  view: route.params?.view || 'squad',
  teamId: positiveInt(route.query?.team),
  ageGroupId: positiveInt(route.query?.age),
});

export const myClubLocation = ({ view, teamId, ageGroupId }) => ({
  path: view && view !== 'squad' ? `/my-club/${view}` : '/my-club',
  query: {
    ...(teamId ? { team: String(teamId) } : {}),
    ...(ageGroupId ? { age: String(ageGroupId) } : {}),
  },
});
