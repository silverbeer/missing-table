/** What the live scorer's controls work out (SB-2256). No state, no requests. */

/** The choice in a player list that means "type the name". */
export const OTHER = 'other';

/**
 * Who was picked or typed: `{ playerId, playerName }`, one of them null.
 * Null while it is neither. A name only counts while its box is on screen.
 */
export const chosenPlayer = (squad, picked, typed) => {
  if (picked && picked !== OTHER) return { playerId: picked, playerName: null };
  const name = (typed || '').trim();
  const typing = picked === OTHER || !squad.length;
  return typing && name ? { playerId: null, playerName: name } : null;
};

/** 754 -> "12:34". */
export const formatClock = seconds => {
  const total = Math.max(0, Math.floor(seconds));
  return `${Math.floor(total / 60)}:${String(total % 60).padStart(2, '0')}`;
};

/** Seconds since kick-off; 0 before it. */
export const secondsPlayed = (kickoffTime, now = Date.now()) =>
  kickoffTime ? Math.max(0, (now - new Date(kickoffTime).getTime()) / 1000) : 0;

const EARLY_GRACE_SECONDS = 120;

/** Half-time pressed with more than two minutes of the half left. */
export const isEarlyHalftime = (played, halfMinutes) =>
  played < (halfMinutes ?? 45) * 60 - EARLY_GRACE_SECONDS;

/**
 * Minutes in a half for an age group: U13 35, U14 40, U15 and up 45 (SB-646).
 * Only where the scorer starts from; tournaments play what they like.
 */
export const halfMinutesFor = ageGroupName => {
  const name = (ageGroupName || '').toLowerCase();
  if (/u-?13/.test(name)) return 35;
  if (/u-?14/.test(name)) return 40;
  return 45;
};

/**
 * Level at full time in a competition that settles draws on penalties (Flex,
 * Fest, a knockout): offer them (SB-2127). League play never does.
 */
export const offersPens = (match, period) =>
  period === '2nd Half' &&
  !!match?.shootout_eligible &&
  (match.home_score ?? 0) === (match.away_score ?? 0);
