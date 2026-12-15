/**
 * The Rating tab's URL (SB-1933; renamed from Ranking in SB-2152).
 *
 * `/rating` opens the Rating tab on its Leaderboards, and
 * `?age=U17&league=Homegrown` preselects that board, so the Fest Match of the
 * Day can link to the cross-conference leaders for its age group. The router
 * owns the path (and redirects the old `/ranking`, SB-2168); LeaderboardsPanel
 * decides which values it offers and ignores the rest.
 *
 * `/rating/power` is the Power Rating (SB-2173), with `?age=U17` and
 * `&team=<id>`, which opens that team's "why" panel.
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
    return { ageGroup: null, league: null, team: null };
  }
  const value = key => (params.get(key) || '').trim() || null;
  const team = value('team');
  return {
    ageGroup: value('age'),
    league: value('league'),
    // A team id, or null: junk is absent, never 0.
    team: team && /^\d+$/.test(team) && Number(team) > 0 ? Number(team) : null,
  };
}

/**
 * `/rating` (Leaderboards) or `/rating/power` (Power Rating), with
 * `?age=..&league=..&team=..` for whichever are given.
 */
export function rankingPath({
  ageGroup = null,
  league = null,
  team = null,
  view = null,
} = {}) {
  const params = new URLSearchParams();
  if (ageGroup) params.set('age', ageGroup);
  if (league) params.set('league', league);
  if (team) params.set('team', String(team));
  const query = params.toString();
  const path = view === 'power' ? '/rating/power' : '/rating';
  return query ? `${path}?${query}` : path;
}
