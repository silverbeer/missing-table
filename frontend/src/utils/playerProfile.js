/** Facts about a player, read from their profile (SB-2250). */

const NETWORKS = [
  ['instagram', 'Instagram', h => `https://instagram.com/${h}`],
  ['snapchat', 'Snapchat', h => `https://snapchat.com/add/${h}`],
  ['tiktok', 'TikTok', h => `https://tiktok.com/@${h}`],
];

/** The networks this player gave a name for: [{ name, label, handle, href }]. */
export const socialLinks = profile =>
  NETWORKS.map(([name, label, href]) => {
    const handle = profile?.[`${name}_handle`];
    return handle ? { name, label, handle, href: href(handle) } : null;
  }).filter(Boolean);

/** Positions as a list. Older rows hold them as a JSON string. */
export function parsePositions(positions) {
  if (Array.isArray(positions)) return positions;
  if (typeof positions !== 'string') return [];
  try {
    const parsed = JSON.parse(positions);
    return Array.isArray(parsed) ? parsed : [];
  } catch {
    return [];
  }
}

export const playerPhotos = profile =>
  [1, 2, 3].map(slot => profile?.[`photo_${slot}_url`]).filter(Boolean);

/** The photo the player chose, else the first one they have. */
export const profilePhoto = profile =>
  profile?.[`photo_${profile?.profile_photo_slot}_url`] ||
  playerPhotos(profile)[0] ||
  null;
