/**
 * Live penalty shootout helpers (SB-2127). Pure, no I/O.
 *
 * A kick is a `penalty_kick` match event: `team_id`, `penalty_scored`
 * (true/false), optional `player_name`. Kicks arrive oldest first.
 */

// Kicks per side before sudden death when none was chosen. Mirrors
// DEFAULT_SHOOTOUT_BEST_OF in backend/dao/live_shootout.py.
export const DEFAULT_BEST_OF = 5;

/** Each side's kicks in order, as `{ id, scored, playerName }`. */
export function shootoutRows(kicks, homeTeamId, awayTeamId) {
  const rows = { home: [], away: [] };
  for (const kick of kicks || []) {
    if (kick?.event_type !== 'penalty_kick' || kick.is_deleted) continue;
    const entry = {
      id: kick.id,
      scored: !!kick.penalty_scored,
      // Absent kicker stays absent (null), never a made-up name.
      playerName: kick.player_name || null,
      // SB-2134: the keeper who saved a missed kick, when recorded.
      savedBy: kick.saved_by_player_name || null,
    };
    if (kick.team_id === homeTeamId) rows.home.push(entry);
    else if (kick.team_id === awayTeamId) rows.away.push(entry);
  }
  return rows;
}

/** Kicks scored per side. */
export function shootoutScore(rows) {
  return {
    home: rows.home.filter(k => k.scored).length,
    away: rows.away.filter(k => k.scored).length,
  };
}

/** 'home' | 'away' when the shootout has a leader, else null (level). */
export function shootoutLeader(rows) {
  const { home, away } = shootoutScore(rows);
  if (home === away) return null;
  return home > away ? 'home' : 'away';
}

/**
 * 'home' | 'away' once the shootout is decided, else null. Mirrors
 * shootout_winner in backend/dao/live_shootout.py: within the first
 * `bestOf` kicks each, decided as soon as one side cannot catch up (best of
 * 3, 3-1 after five kicks); after that, sudden death — decided when both
 * have taken the same number of kicks and the score is not level.
 */
export function shootoutWinner(rows, bestOf) {
  const n = bestOf || DEFAULT_BEST_OF;
  const { home, away } = shootoutScore(rows);
  const homeTaken = rows.home.length;
  const awayTaken = rows.away.length;
  if (homeTaken <= n && awayTaken <= n) {
    if (home > away + (n - awayTaken)) return 'home';
    if (away > home + (n - homeTaken)) return 'away';
    return null;
  }
  if (homeTaken === awayTaken && home !== away) {
    return home > away ? 'home' : 'away';
  }
  return null;
}

/** True once either side has kicked past the best-of kicks. */
export function inSuddenDeath(rows, bestOf) {
  const n = bestOf || DEFAULT_BEST_OF;
  return rows.home.length > n || rows.away.length > n;
}
