/**
 * The Rating tab's URL (SB-1933; renamed from Ranking in SB-2152).
 *
 * `/rating` opens the Rating tab on its Leaderboards, and
 * `?age=U17&league=Homegrown` preselects that board, so the Fest Match of the
 * Day can link to the cross-conference leaders for its age group. The router
 * owns the path (and redirects the old `/ranking`, SB-2168); LeaderboardsPanel
 * decides which values it offers and ignores the rest.
 *
 * Pure: no window, no history — callers pass the pathname and query in.
 */

/**
 * The board a query string asks for, as raw names: `{ ageGroup, league }`,
 * each null when absent or empty.
 */
export function parseRankingQuery(search) {
  let params;
  try {
    params = new URLSearchParams(search || '');
  } catch {
    return { ageGroup: null, league: null };
  }
  const value = key => (params.get(key) || '').trim() || null;
  return { ageGroup: value('age'), league: value('league') };
}

/** `/rating`, or `/rating?age=..&league=..` for whichever are given. */
export function rankingPath({ ageGroup = null, league = null } = {}) {
  const params = new URLSearchParams();
  if (ageGroup) params.set('age', ageGroup);
  if (league) params.set('league', league);
  const query = params.toString();
  return query ? `/rating?${query}` : '/rating';
}
