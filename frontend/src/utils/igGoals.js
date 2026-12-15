// Who scored, on the live Instagram cards (SB-2097). Pure: goal events in,
// lines out. A goal may be recorded with no scorer and no assist; then the
// card names neither and says only the minute (or just that it was a goal).

/** "22'", or "90+5'" with stoppage time; "" when the minute is unknown. */
export function goalMinute(event) {
  if (!event?.match_minute) return '';
  return event.extra_time
    ? `${event.match_minute}+${event.extra_time}'`
    : `${event.match_minute}'`;
}

const clean = v => (typeof v === 'string' && v.trim() ? v.trim() : null);

/**
 * The goal a Story is about: `{ side, minute, scorer, assist }`, or null when
 * `goalId` is not a goal of this match (undone, or another match's). `scorer`
 * and `assist` are null when they were not recorded.
 */
export function goalHighlight(events, goalId, match) {
  if (goalId == null || !match) return null;
  const e = (events || []).find(
    ev => ev?.id === goalId && ev?.event_type === 'goal'
  );
  if (!e) return null;
  const side =
    e.team_id === match.home_team_id
      ? 'home'
      : e.team_id === match.away_team_id
        ? 'away'
        : null;
  if (!side) return null;
  return {
    side,
    minute: goalMinute(e),
    scorer: clean(e.player_name),
    assist: clean(e.assist_player_name),
  };
}

/**
 * One side's goals as a short line: "Smith 12', Jones 40'". A goal with no
 * scorer is its minute alone ("31'"); one with neither is left out. Empty
 * when nothing can be said.
 */
export function scorerLine(scorers) {
  return (scorers || [])
    .map(s =>
      [s.named ? s.name : null, s.minute || null].filter(Boolean).join(' ')
    )
    .filter(Boolean)
    .join(', ');
}

/**
 * One side's shootout kicks on a line (SB-2130): "Pens 48 ✓ · 46 ✓", the
 * kicker or "—" when nobody recorded who. Empty with no kicks.
 */
export function kickLine(kicks) {
  if (!kicks?.length) return '';
  return `Pens ${kicks.map(k => `${k.name || '—'} ${k.scored ? '✓' : '✕'}`).join(' · ')}`;
}

/**
 * The card's eyebrow for a result: a goal, half-time, full time, or live.
 * Reads the match's clock stamps, as the scoreboard does.
 */
export function resultLabel(match, isGoal) {
  if (isGoal) return 'Goal';
  if (match?.match_status === 'completed') return 'Full-time';
  if (match?.halftime_start && !match?.second_half_start) return 'Half-time';
  return 'Live';
}
