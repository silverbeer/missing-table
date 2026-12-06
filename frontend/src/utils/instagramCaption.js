/**
 * The final-score Instagram caption as the preview sheet shows it (SB-2038).
 * Mirrors the backend: models/instagram.normalize_hashtags for the rules,
 * notifications/instagram_posts.build_caption for the layout. Change both
 * together, or the preview stops being what posts.
 */

const HASHTAG = /^[A-Za-z0-9_]{1,100}$/;

/**
 * "#ifa, MLSNext ifa" -> { tags: ['ifa', 'MLSNext'], error: null }.
 * Split on commas and spaces, # optional, duplicates dropped
 * case-insensitively keeping the first spelling.
 */
export function parseHashtags(text, max = 30) {
  const tags = [];
  const seen = new Set();
  for (const raw of String(text || '').split(/[,\s]+/)) {
    const tag = raw.replace(/^#+/, '').trim();
    if (!tag) continue;
    if (!HASHTAG.test(tag)) {
      return {
        tags,
        error: `#${tag}: letters, digits and _ only.`,
      };
    }
    if (seen.has(tag.toLowerCase())) continue;
    seen.add(tag.toLowerCase());
    tags.push(tag);
  }
  if (tags.length > max) {
    return { tags, error: `At most ${max} hashtags.` };
  }
  return { tags, error: null };
}

/** The caption, then a blank line, the mentions (only if on) and the hashtags. */
export function finalCaption(draft, tags) {
  const body = draft?.caption || '';
  const tail = [];
  if (draft?.mentions?.length)
    tail.push(draft.mentions.map(h => `@${h}`).join(' '));
  if (tags?.length) tail.push(tags.map(t => `#${t}`).join(' '));
  return tail.length ? `${body}\n\n${tail.join('\n')}` : body;
}
