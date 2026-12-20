/**
 * A squad player on one line (SB-2256): "#32 Declan M", just "#32" when the
 * number is all we know, '' when we know neither.
 */
export const playerLabel = player => {
  const number =
    player?.jersey_number != null ? `#${player.jersey_number}` : '';
  const name = player?.display_name || player?.name || '';
  if (!name || name === number || name === String(player.jersey_number)) {
    return number;
  }
  return `${number} ${name}`.trim();
};
