/**
 * What a featured match (Match of the Week, Match of the Day) says about
 * itself. Plain functions: no component, no clock of their own.
 */

const DAY = 24 * 60 * 60 * 1000;
const HOUR = 60 * 60 * 1000;

/** 'live' | 'final' | 'upcoming'. */
export function featuredState(status) {
  if (['live', 'in_progress'].includes(status)) return 'live';
  if (['completed', 'forfeit'].includes(status)) return 'final';
  return 'upcoming';
}

/**
 * Asks the status before the numbers: a scheduled match never shows a score.
 * Both must be there, because a half-entered result is not a 0.
 */
export function featuredHasScore(match) {
  return (
    featuredState(match.match_status) !== 'upcoming' &&
    match.home_score != null &&
    match.away_score != null
  );
}

/** 'home' | 'away' | 'draw', or null until there is a result. */
export function featuredWinner(match) {
  if (!featuredHasScore(match)) return null;
  if (match.home_score === match.away_score) return 'draw';
  return match.home_score > match.away_score ? 'home' : 'away';
}

/** "IFA won 3–1", "Drew 2–2", or null. */
export function featuredResultLine(match) {
  const winner = featuredWinner(match);
  if (!winner) return null;
  const { home_score: home, away_score: away } = match;
  if (winner === 'draw') return `Drew ${home}–${away}`;
  const name = winner === 'home' ? match.home_team_name : match.away_team_name;
  return `${name} won ${Math.max(home, away)}–${Math.min(home, away)}`;
}

/** The kick-off as a Date, or null when there is none worth reading. */
export function featuredKickoff(match) {
  if (!match.scheduled_kickoff) return null;
  const parsed = new Date(match.scheduled_kickoff);
  return Number.isNaN(parsed.getTime()) ? null : parsed;
}

const plural = (n, word) => `${n} ${word}${n === 1 ? '' : 's'}`;

/** "Live now", "Full-time", "Kicks off in 2 days". Never counts down to a match already played. */
export function featuredStatusLabel(match, now = Date.now()) {
  const state = featuredState(match.match_status);
  if (state === 'live') return 'Live now';
  if (state === 'final') return 'Full-time';
  const kickoff = featuredKickoff(match);
  if (!kickoff) return 'Time TBC';

  const delta = kickoff.getTime() - now;
  if (delta <= 0) return 'Kicking off';
  return delta >= DAY
    ? `Kicks off in ${plural(Math.round(delta / DAY), 'day')}`
    : `Kicks off in ${plural(Math.max(1, Math.round(delta / HOUR)), 'hour')}`;
}

/** "U15 · Northeast · Sat, Oct 24, 1:15 PM". A missing part is left out, never "Unknown". */
export function featuredMetaLine(match) {
  const kickoff = featuredKickoff(match);
  return [
    match.age_group_name,
    match.division_name,
    kickoff
      ? kickoff.toLocaleString(undefined, {
          weekday: 'short',
          month: 'short',
          day: 'numeric',
          hour: 'numeric',
          minute: '2-digit',
        })
      : match.match_date,
  ]
    .filter(part => part && part !== 'Unknown')
    .join(' · ');
}
