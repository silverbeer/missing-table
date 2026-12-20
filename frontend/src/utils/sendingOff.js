/**
 * Sendings-off in live scoring (SB-2118), from a match's events. Mirrors
 * backend/sending_off.py (SB-2116); change one and change the other.
 *
 * A player is sent off by a red card, or by a second yellow, in this match.
 * The backend records the red that a second yellow brings, so clients never
 * post it themselves. Rostered players only: an unrostered player has no id
 * to leave out of a picker.
 */

import { playerLabel } from './playerLabel';

const live = events => (events || []).filter(e => e && !e.is_deleted);

/** `{ yellows, reds }` this rostered player has had in the match so far. */
export function cardCounts(events, playerId) {
  let yellows = 0;
  let reds = 0;
  if (playerId == null) return { yellows, reds };
  for (const e of live(events)) {
    if (e.player_id !== playerId) continue;
    if (e.event_type === 'yellow_card') yellows += 1;
    else if (e.event_type === 'red_card') reds += 1;
  }
  return { yellows, reds };
}

/** Ids of rostered players sent off in the match so far. */
export function sentOffIds(events) {
  const ids = new Set();
  for (const e of live(events)) {
    if (e.player_id == null) continue;
    if (e.event_type !== 'yellow_card' && e.event_type !== 'red_card') continue;
    const { yellows, reds } = cardCounts(events, e.player_id);
    if (reds > 0 || yellows >= 2) ids.add(e.player_id);
  }
  return ids;
}

/**
 * Names of everyone sent off, in order. From the events alone, so it needs no
 * squad and includes a player typed by name.
 */
export const sentOffNames = events => [
  ...new Set(
    live(events)
      .filter(e => e.event_type === 'red_card' && e.player_name)
      .sort((a, b) => (a.id || 0) - (b.id || 0))
      .map(e => e.player_name)
  ),
];

/** True when a yellow now would be this player's second: a sending-off. */
export const isSecondYellow = (events, playerId) =>
  playerId != null && cardCounts(events, playerId).yellows === 1;

/** A roster without the players sent off in the match. */
export const withoutSentOff = (roster, events) => {
  const gone = sentOffIds(events);
  return (roster || []).filter(p => !gone.has(p.id));
};

/**
 * The flagged players (suspension-risk, SB-2116) who are in this lineup's
 * positions. `positions` is `[{ position, player_id }]`.
 */
export function flaggedInLineup(risk, positions) {
  const picked = new Set((positions || []).map(p => p.player_id));
  return (risk?.players || []).filter(p => picked.has(p.player_id));
}

/** The eligibility question for one flagged player, for `ask()`. */
export function eligibilityQuestion(player, previous) {
  const who = playerLabel({
    jersey_number: player.jersey_number,
    name: player.player_name,
  });
  const where = [
    previous?.opponent ? `vs ${previous.opponent}` : null,
    previous?.match_date || null,
  ]
    .filter(Boolean)
    .join(', ');
  return {
    title: 'Eligible to play?',
    message:
      `${who || 'This player'} was sent off last match${where ? ` (${where})` : ''}. ` +
      'Rules differ by competition.',
    confirmText: 'Eligible',
    cancelText: 'Not eligible',
  };
}
