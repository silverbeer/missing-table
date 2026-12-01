/**
 * The Ranking tab's URL (SB-1933).
 *
 * There is no router. `/ranking` opens the Ranking tab on its Leaderboards,
 * and `?age=U17&league=Homegrown` preselects that board, so the Fest Match
 * of the Day can link to the cross-conference leaders for its age group.
 * App.vue opens the tab; LeaderboardsPanel decides which values it offers
 * and ignores the rest.
 *
 * Pure: no window, no history — callers pass the pathname and query in.
 */

const RANKING_RE = /^\/ranking\/?$/;

/** True for `/ranking` (with or without a trailing slash). */
export function isRankingPath(pathname) {
  return typeof pathname === 'string' && RANKING_RE.test(pathname);
}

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

/** `/ranking`, or `/ranking?age=..&league=..` for whichever are given. */
export function rankingPath({ ageGroup = null, league = null } = {}) {
  const params = new URLSearchParams();
  if (ageGroup) params.set('age', ageGroup);
  if (league) params.set('league', league);
  const query = params.toString();
  return query ? `/ranking?${query}` : '/ranking';
}

/** A same-site `/ranking` path, optionally with a query, and nothing else. */
export function isRankingReturnPath(path) {
  if (typeof path !== 'string') return false;
  const q = path.indexOf('?');
  const pathname = q === -1 ? path : path.slice(0, q);
  return isRankingPath(pathname) && !path.includes('#');
}
