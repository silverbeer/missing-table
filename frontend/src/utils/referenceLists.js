/**
 * Seasons, age groups and leagues as the filters show them (SB-2268). Plain
 * functions: loading lives in composables/useFilterLists.js.
 *
 * Each takes the list as the API sent it, or null while it has not arrived.
 */

/** A copy sorted by name, as the age group chips show them. */
export const byName = list =>
  [...(list || [])].sort((a, b) => (a.name || '').localeCompare(b.name || ''));

/** A copy with the newest season first. */
export const newestFirst = seasons =>
  [...(seasons || [])].sort(
    (a, b) => new Date(b.start_date) - new Date(a.start_date)
  );

/** The season an admin marked current, else the newest; null when none. */
export const currentSeason = seasons =>
  (seasons || []).find(s => s.is_current) || newestFirst(seasons)[0] || null;

/** "2026-2027", or '' for a season without both dates. */
export const seasonYears = season => {
  if (!season?.start_date || !season?.end_date) return '';
  const start = new Date(season.start_date).getFullYear();
  const end = new Date(season.end_date).getFullYear();
  return `${start}-${end}`;
};

/**
 * The leagues offered as choices. A league with a parent is one of its
 * parent's competitions (Flex → Homegrown, SB-1039), not a league of its own.
 * The API sends them in the admin's display order (SB-1035); kept.
 */
export const topLeagues = leagues =>
  (leagues || []).filter(l => !l.parent_league_id);

/**
 * Which league to show: the current one while it is still offered, so a
 * season change does not move the viewer, else Homegrown, else the first.
 */
export const defaultLeagueId = (offered, currentId = null) => {
  const list = offered || [];
  if (currentId != null && list.some(l => l.id === currentId)) return currentId;
  return list.find(l => l.name === 'Homegrown')?.id ?? list[0]?.id ?? null;
};
