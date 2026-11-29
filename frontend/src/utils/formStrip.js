/**
 * "Last N" form strips (SB-1869). Every W/D/L strip in the UI reads oldest to
 * newest, latest result on the right — the football convention, and the order
 * the league table's Form column already uses. Kept pure so the order and the
 * labels are tested without mounting anything.
 */

const RESULT_WORDS = { W: 'Win', D: 'Draw', L: 'Loss' };

/** "Win" / "Draw" / "Loss"; anything else passes through unchanged. */
export const resultWord = r => RESULT_WORDS[r] || r;

/**
 * Oldest-first copy of a newest-first list (the dossier's `form`). The API
 * order stays newest first — MT AI facts read it that way.
 */
export const oldestFirst = newestFirst => [...(newestFirst || [])].reverse();

/**
 * Screen-reader label for a strip; `results` already oldest first. Undefined
 * for an empty strip, so the attribute is dropped rather than "Last 0".
 */
export const formStripLabel = results =>
  results?.length
    ? `Last ${results.length} results, oldest to newest: ${results.map(resultWord).join(', ')}`
    : undefined;

// "2026-11-21" -> "Nov 21", without the UTC shift `new Date(iso)` would add.
const shortDate = iso => {
  const [y, m, d] = String(iso).slice(0, 10).split('-').map(Number);
  if (!y || !m || !d) return null;
  return new Date(y, m - 1, d).toLocaleDateString('en-US', {
    month: 'short',
    day: 'numeric',
  });
};

/**
 * Chip tooltip, e.g. "Draw 1-1 v AC River, Nov 21"; missing parts are skipped,
 * and a forfeit says so.
 */
export const formChipTitle = ({
  result,
  score,
  opponent,
  date,
  forfeit,
} = {}) => {
  let out = resultWord(result);
  if (score) out += ` ${score}`;
  if (opponent?.name) out += ` v ${opponent.name}`;
  const when = date ? shortDate(date) : null;
  if (when) out += `, ${when}`;
  if (forfeit) out += ' (forfeit)';
  return out;
};
