// One past match read from one team's side (SB-892): its result, its score
// first, and who it played.

const scores = (m, teamId) => {
  if (m.home_score == null || m.away_score == null) return null;
  const isHome = m.home_team_id === teamId;
  return isHome
    ? { own: m.home_score, opp: m.away_score }
    : { own: m.away_score, opp: m.home_score };
};

/** W, D or L for this team; "?" when the score was never reported. */
export function matchOutcome(m, teamId) {
  const s = scores(m, teamId);
  if (!s) return '?';
  if (s.own === s.opp) return 'D';
  return s.own > s.opp ? 'W' : 'L';
}

/**
 * This team's goals first, so a win never reads "1–3". Null without a score:
 * the caller shows a dash, not a bare separator.
 */
export function teamScoreline(m, teamId) {
  const s = scores(m, teamId);
  return s && `${s.own}\u2013${s.opp}`;
}

/** H or A, so "3–1" can only be read one way. */
export const venueFor = (m, teamId) => (m.home_team_id === teamId ? 'H' : 'A');

export const opponentName = (m, teamId) =>
  m.home_team_id === teamId ? m.away_team_name : m.home_team_name;

/** Wins for each side and draws, from the first team's point of view. */
export function headToHeadTotals(matches, homeTeamId) {
  const totals = { homeWins: 0, awayWins: 0, draws: 0 };
  const key = { W: 'homeWins', L: 'awayWins', D: 'draws' };
  for (const m of matches) {
    const k = key[matchOutcome(m, homeTeamId)];
    if (k) totals[k]++;
  }
  return totals;
}

/**
 * One team's results so far. Only finished matches with a score count.
 */
export function teamRecord(matches, teamId) {
  const record = { played: 0, wins: 0, draws: 0, losses: 0, goalsFor: 0 };
  const key = { W: 'wins', D: 'draws', L: 'losses' };
  for (const m of matches) {
    const s = scores(m, teamId);
    const status = m.match_status;
    if (!s || (status && !['completed', 'forfeit'].includes(status))) continue;
    record.played++;
    record[key[matchOutcome(m, teamId)]]++;
    record.goalsFor += s.own;
  }
  return record;
}

const localDay = (day, options) =>
  day
    ? new Date(`${day}T00:00:00`).toLocaleDateString('en-US', {
        month: 'short',
        day: 'numeric',
        ...options,
      })
    : '';

/** "2026-11-21" -> "Nov 21", on the day it names in any time zone. */
export const shortDate = day => localDay(day);
/** The same with the year. */
export const longDate = day => localDay(day, { year: 'numeric' });

/** "Nov 2026", from a timestamp. */
export const monthYear = at =>
  at
    ? new Date(at).toLocaleDateString('en-US', {
        month: 'short',
        year: 'numeric',
      })
    : '';
