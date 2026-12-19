/**
 * A club's kit colours for My Club (SB-2222): the shirts, the header and the
 * podium are drawn in them.
 *
 * Most clubs have never been branded: 313 of 338 still hold the seeded grey.
 * Those are read from the crest instead, and MT's own navy and yellow stand in
 * when the crest cannot be read. Grey shirts for everyone is the one result
 * this must not give.
 */
import {
  contrastRatio,
  isPlaceholderClubColor,
  relativeLuminance,
} from '@/composables/useIgShareData';

export const MT_KIT = { base: '#15235E', trim: '#FFC400' };

const HEX = /^#?[0-9a-f]{6}$/i;
// Below this the trim disappears into the shirt.
const MIN_TRIM_CONTRAST = 1.6;

const withHash = hex => (hex.startsWith('#') ? hex : `#${hex}`);

const usable = hex =>
  typeof hex === 'string' &&
  HEX.test(hex.trim()) &&
  !isPlaceholderClubColor(hex);

/** White or near-black, whichever reads better on `hex`. */
export const inkOn = hex =>
  contrastRatio('#FFFFFF', hex) >= contrastRatio('#0F172A', hex)
    ? '#FFFFFF'
    : '#0F172A';

/** `{ base, trim, ink }` from two colours: the darker one is the shirt. */
export function kitFrom(first, second) {
  const a = withHash(first.trim());
  const b = second ? withHash(second.trim()) : null;
  const [base, other] =
    b && relativeLuminance(b) < relativeLuminance(a) ? [b, a] : [a, b];
  const ink = inkOn(base);
  const trim =
    other && contrastRatio(base, other) >= MIN_TRIM_CONTRAST ? other : ink;
  return { base, trim, ink };
}

/** The kit a club's own colours give, or null when it has none set. */
export function brandedKit(club) {
  const colours = [club?.primary_color, club?.secondary_color].filter(usable);
  return colours.length ? kitFrom(...colours) : null;
}

const toHex = rgb =>
  `#${rgb.map(v => v.toString(16).padStart(2, '0')).join('')}`.toUpperCase();

/**
 * The kit in a crest's pixels (RGBA bytes), or null when it has no colour to
 * offer. Colours are grouped coarsely and weighted by how strong they are, so
 * a small red badge on a large white ground is still a red club. White is
 * never the shirt, only the trim.
 */
export function kitFromPixels(data) {
  const groups = new Map();
  for (let i = 0; i < data.length; i += 4) {
    if (data[i + 3] < 200) continue;
    const rgb = [data[i], data[i + 1], data[i + 2]];
    const hi = Math.max(...rgb);
    const lo = Math.min(...rgb);
    const strength = hi ? (hi - lo) / hi : 0;
    if (lo > 215 || strength < 0.25) continue; // white, grey and black
    const key = rgb.map(v => v >> 5).join();
    const g = groups.get(key) || { n: 0, sum: [0, 0, 0], score: 0 };
    g.n += 1;
    g.score += strength;
    rgb.forEach((v, c) => (g.sum[c] += v));
    groups.set(key, g);
  }
  const ranked = [...groups.values()]
    .sort((a, b) => b.score - a.score)
    .map(g => toHex(g.sum.map(v => Math.round(v / g.n))));
  if (!ranked.length) return null;
  const partner = ranked
    .slice(1, 6)
    .find(c => contrastRatio(ranked[0], c) >= MIN_TRIM_CONTRAST);
  return kitFrom(ranked[0], partner);
}

const SAMPLE = 48;

/** Read a crest's kit. Resolves null on every failure, never rejects. */
export function kitFromCrest(url) {
  return new Promise(resolve => {
    if (!url || typeof window === 'undefined' || !window.Image) {
      resolve(null);
      return;
    }
    const img = new Image();
    // Without this the canvas is tainted and cannot be read.
    img.crossOrigin = 'anonymous';
    img.onload = () => {
      try {
        const canvas = document.createElement('canvas');
        canvas.width = SAMPLE;
        canvas.height = SAMPLE;
        const ctx = canvas.getContext('2d', { willReadFrequently: true });
        ctx.drawImage(img, 0, 0, SAMPLE, SAMPLE);
        resolve(kitFromPixels(ctx.getImageData(0, 0, SAMPLE, SAMPLE).data));
      } catch {
        resolve(null);
      }
    };
    img.onerror = () => resolve(null);
    img.src = url;
  });
}

export const defaultKit = () => kitFrom(MT_KIT.base, MT_KIT.trim);
