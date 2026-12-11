/**
 * Draw an Instagram card for a preview sheet (SB-2038, SB-2039): every IG post
 * is seen before it goes. Uses GET /api/matches/{id}/share-card, the same
 * renderer and parameters the post itself uses, so the preview is the post.
 *
 * Resolves to one of:
 *   { status: 'ok', url, template }   an object URL; revoke it when done
 *   { status: 'none' }                every template refused (422): no card
 *   { status: 'error' }               could not draw it right now
 */
import { getApiBaseUrl } from '@/config/api';

export async function fetchCardPreview(
  matchId,
  {
    templates,
    side = null,
    mode = null,
    through = null,
    fetchImpl = fetch,
  } = {}
) {
  const token = localStorage.getItem('auth_token');
  let refused = false;
  for (const template of templates || []) {
    const q = new URLSearchParams({ template });
    if (side) q.set('side', side);
    if (mode) q.set('mode', mode);
    // A conference table as it stood after this day (SB-2112).
    if (through) q.set('through', through);
    try {
      const res = await fetchImpl(
        `${getApiBaseUrl()}/api/matches/${matchId}/share-card?${q}`,
        { headers: { Authorization: `Bearer ${token}` } }
      );
      if (res.status === 422) {
        refused = true;
        continue;
      }
      if (!res.ok) return { status: 'error' };
      return {
        status: 'ok',
        url: URL.createObjectURL(await res.blob()),
        template,
      };
    } catch {
      return { status: 'error' };
    }
  }
  return { status: refused ? 'none' : 'error' };
}
