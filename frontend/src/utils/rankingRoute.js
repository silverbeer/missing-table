/**
 * The Rating tab's URL (SB-1933; renamed from Ranking in SB-2152).
 *
 * There is no router. `/rating` opens the Rating tab on its Leaderboards,
 * and `?age=U17&league=Homegrown` preselects that board, so the Fest Match
 * of the Day can link to the cross-conference leaders for its age group.
 * App.vue opens the tab; LeaderboardsPanel decides which values it offers
 * and ignores the rest.
 *
 * Pure: no window, no history — callers pass the pathname and query in.
 */

// `/ranking` is the tab's old address: links already shared (Fest MOTD cards,
// Instagram) keep working, and App.vue rewrites the address bar to `/rating`.
const RANKING_RE = /^\/(rating|ranking)\/?$/;

/** True for `/rating` or the old `/ranking` (with or without a trailing slash). */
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

/** `/rating`, or `/rating?age=..&league=..` for whichever are given. */
export function rankingPath({ ageGroup = null, league = null } = {}) {
  const params = new URLSearchParams();
  if (ageGroup) params.set('age', ageGroup);
  if (league) params.set('league', league);
  const query = params.toString();
  return query ? `/rating?${query}` : '/rating';
}

/** A same-site `/rating` (or `/ranking`) path, optionally with a query, and nothing else. */
export function isRankingReturnPath(path) {
  if (typeof path !== 'string') return false;
  const q = path.indexOf('?');
  const pathname = q === -1 ? path : path.slice(0, q);
  return isRankingPath(pathname) && !path.includes('#');
}
