/**
 * Row-level formatting for the desktop match tables (SB-1121).
 *
 * Both sub-tabs render the same row through MatchTableRow, so the rules that
 * decide what a row *says* live here rather than in the template — one place
 * for a spec to pin, and no way for All Matches and My Club to drift apart
 * again.
 */

/**
 * The calendar date as written, never shifted by a timezone.
 *
 * `match_date` arrives as `2026-09-06` or `2026-09-06T04:00:00.000Z`. Handing
 * either to `new Date()` and formatting locally renders the previous day for
 * every viewer west of Greenwich — which is all of them. Reading the
 * year/month/day out of the string and building a local date keeps Sep 6 on
 * Sep 6.
 */
export const parseMatchDate = value => {
  if (!value) return null;
  const parts = String(value).match(/^(\d{4})-(\d{2})-(\d{2})/);
  if (!parts) return null;
  const date = new Date(
    Number(parts[1]),
    Number(parts[2]) - 1,
    Number(parts[3])
  );
  return Number.isNaN(date.getTime()) ? null : date;
};

/**
 * The two lines of the date cell: `Sun 6` over `Sep`.
 *
 * `2026-09-06` tells a parent nothing they can act on; the weekday is the
 * thing they are actually looking for on a fixture list.
 */
export const formatRowDate = value => {
  const date = parseMatchDate(value);
  if (!date) return null;
  // Composed rather than asked for as one pattern: en-US renders
  // weekday+day as "6 Sun", and the weekday is the part being led with here.
  const weekday = date.toLocaleDateString('en-US', { weekday: 'short' });
  return {
    day: `${weekday} ${date.getDate()}`,
    month: date.toLocaleDateString('en-US', { month: 'short' }),
  };
};

/**
 * The divider label, carrying the year.
 *
 * A season runs September to May, so a list holds two calendar years and
 * "March" alone is ambiguous about which one.
 */
export const monthLabel = value => {
  const date = parseMatchDate(value);
  if (!date) return null;
  return date.toLocaleDateString('en-US', { month: 'long', year: 'numeric' });
};

/**
 * Interleave month dividers into a chronological list.
 *
 * Returns a flat array of `{ type: 'month' }` and `{ type: 'match' }` rows.
 * A divider is only ever emitted immediately before a match, so an empty
 * month cannot produce a heading with nothing under it. Matches whose date
 * will not parse keep their place in the order and get no divider, rather
 * than being dropped from a schedule.
 */
export const withMonthDividers = (matches, { dividers = true } = {}) => {
  const rows = [];
  let current = null;

  for (const match of matches || []) {
    if (dividers) {
      const label = monthLabel(match?.match_date);
      if (label && label !== current) {
        current = label;
        rows.push({ type: 'month', key: `month-${label}`, label });
      }
    }
    rows.push({ type: 'match', key: `match-${match?.id}`, match });
  }

  return rows;
};

/** Statuses under which a scoreline is a real result. Mirrors MatchListRow. */
export const SCORABLE = ['completed', 'live', 'in_progress', 'forfeit'];

/**
 * What the score cell says, and which of the four things it means.
 *
 * A single dash used to cover all of them. The distinction that matters most
 * is the one CLAUDE.md calls out: a fixture still to come and a fixture
 * played with nobody entering a score are opposite problems, and only the
 * second is something an admin has to chase.
 *
 * `mode` picks the reading order so the numbers line up with how the teams
 * are named: All Matches says "Away @ Home", My Club says home first.
 */
export const scoreCell = (match, mode = 'myclub') => {
  const status = match?.match_status;
  const scorable = SCORABLE.includes(status);
  const hasScore =
    scorable && match?.home_score != null && match?.away_score != null;

  if (hasScore) {
    const [first, second] =
      mode === 'all'
        ? [match.away_score, match.home_score]
        : [match.home_score, match.away_score];
    return { kind: 'score', text: `${first} - ${second}` };
  }

  // Played, and nobody reported it — what `mt coverage` exists to find.
  if (scorable) return { kind: 'unreported', text: 'No score' };

  if (status === 'scheduled' || status === 'tbd') {
    return { kind: 'upcoming', text: 'Not played' };
  }

  // Postponed, cancelled, or a status this build does not know: the status
  // chip is already saying it, so the score cell stays quiet.
  return { kind: 'none', text: '—' };
};

/** Oldest first, then by kick-off. No kick-off sorts first on its day. */
export const byDateThenKickoff = (a, b) => {
  const days = new Date(a.match_date) - new Date(b.match_date);
  if (days !== 0) return days;
  return (
    new Date(a.scheduled_kickoff || 0) - new Date(b.scheduled_kickoff || 0)
  );
};

/** Matches under way first, then by date and kick-off. */
export const liveFirst = (a, b) =>
  (b.match_status === 'live') - (a.match_status === 'live') ||
  byDateThenKickoff(a, b);

/** An ISO instant as the viewer's local time, or null. */
export const localTime = iso =>
  iso
    ? new Date(iso).toLocaleTimeString('en-US', {
        hour: 'numeric',
        minute: '2-digit',
        hour12: true,
      })
    : null;

const side = (match, key) => ({
  name: match[`${key}_team_name`],
  logoUrl: match[`${key}_team_club`]?.logo_url || '',
});

/**
 * Who the row names: both clubs with no `teamId`, else that team's opponent
 * with "vs" at home and "@" away.
 */
export const matchTeams = (match, teamId = null) => {
  if (teamId != null) {
    const atHome = match.home_team_id === teamId;
    return {
      mode: 'myclub',
      prefix: atHome ? 'vs' : '@',
      opponent: side(match, atHome ? 'away' : 'home'),
    };
  }

  const away = { ...side(match, 'away'), icon: '', bold: false };
  const home = { ...side(match, 'home'), icon: '', bold: false };
  const finished =
    match.match_status === 'completed' &&
    match.home_score != null &&
    match.away_score != null;
  if (finished && match.home_score === match.away_score) {
    for (const team of [away, home]) {
      team.icon = '=';
      team.iconClass = 'text-fg-muted';
    }
  } else if (finished) {
    const [winner, loser] =
      match.away_score > match.home_score ? [away, home] : [home, away];
    winner.bold = true;
    winner.icon = '✓';
    winner.iconClass = 'text-success font-bold';
    loser.icon = '✗';
    loser.iconClass = 'text-danger font-bold';
  }
  return { mode: 'all', away, home };
};

/** 'W', 'D' or 'L' for `teamId`; '-' until a result is in. */
export const matchResult = (match, teamId) => {
  if (!['completed', 'forfeit'].includes(match.match_status)) return '-';
  if (match.home_score == null || match.away_score == null) return '-';
  const isHome = match.home_team_id === teamId;
  if (!isHome && match.away_team_id !== teamId) return '';
  const margin = (match.home_score - match.away_score) * (isHome ? 1 : -1);
  return margin > 0 ? 'W' : margin < 0 ? 'L' : 'D';
};

/**
 * The status chip. A match can be under way in two ways (SB-910): someone is
 * live-scoring it with a clock and an event feed, or it is marked in progress
 * so the score can be typed in. Both are match_status 'live'; scoring_mode
 * tells them apart, and only the first earns the pulsing badge.
 */
export const matchRowStatus = match => {
  const inProgress = match.match_status === 'live';
  const live = inProgress && match.scoring_mode === 'live';
  const status = match.match_status || 'scheduled';
  const label = inProgress
    ? live
      ? '🔴 LIVE'
      : 'In Progress'
    : status === 'completed'
      ? 'FT'
      : status.charAt(0).toUpperCase() + status.slice(1);
  return { label, live, inProgress };
};
