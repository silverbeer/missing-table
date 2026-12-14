/**
 * Cards as a match summary shows them (SB-2135).
 *
 * A second yellow is a sending-off: it shows as one "second yellow" card
 * (yellow + red), and the red recorded for it — automatically since SB-2116,
 * by hand before that — is folded in rather than listed again. A straight
 * red, with no second yellow before it, stays a red. Display only: the
 * events themselves are untouched.
 */

const CARD_TYPES = new Set(['yellow_card', 'red_card']);

/** Minute, then stoppage time, then the order recorded. */
export function byCardTime(a, b) {
  return (
    (a.match_minute || 0) - (b.match_minute || 0) ||
    (a.extra_time || 0) - (b.extra_time || 0) ||
    String(a.created_at || '').localeCompare(String(b.created_at || '')) ||
    (a.id ?? 0) - (b.id ?? 0)
  );
}

// One player's cards: by roster id, else by name. A card with neither is
// nobody in particular and is never merged with another.
const playerKey = e =>
  e.player_id != null
    ? `id:${e.player_id}`
    : e.player_name
      ? `name:${e.player_name}`
      : `event:${e.id}`;

/**
 * One team's card rows, oldest first: the event plus `kind`, one of
 * 'yellow', 'second_yellow' or 'red'.
 */
export function cardRows(events, teamId) {
  const yellows = new Map();
  const sentOff = new Set();
  const rows = [];
  (events || [])
    .filter(e => CARD_TYPES.has(e?.event_type) && e.team_id === teamId)
    .slice()
    .sort(byCardTime)
    .forEach(e => {
      const key = playerKey(e);
      if (e.event_type === 'yellow_card') {
        const count = (yellows.get(key) || 0) + 1;
        yellows.set(key, count);
        if (count === 2) {
          sentOff.add(key);
          rows.push({ ...e, kind: 'second_yellow' });
        } else {
          rows.push({ ...e, kind: 'yellow' });
        }
        return;
      }
      // The red a second yellow brings is that same sending-off.
      if (sentOff.has(key)) return;
      sentOff.add(key);
      rows.push({ ...e, kind: 'red' });
    });
  return rows;
}
