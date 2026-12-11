/**
 * The /render/card page (SB-2006): the headless card renderer's view of the
 * Instagram share cards. Pure helpers only; RenderCard.vue mounts the
 * share modal in render mode with what these return.
 *
 * Templates offered here are those that need nothing a person has to pick by
 * hand: no uploaded photo, no Match of the Week blurb. The backend keeps the
 * same list (`RENDERABLE_TEMPLATES`, SB-2008); change both together.
 */

import { isDateKey } from './tournamentDays';

export const RENDER_PATH = /^\/render\/card\/?$/;

export const RENDERABLE_TEMPLATES = [
  'fest',
  'fest-post',
  'fest-schedule',
  'fest-schedule-story',
  'fest-motd',
  'stadium',
  'tournament-round',
  'team-path',
  'team-path-story',
  // SB-2019: a club's day, and a team's conference table, as Stories.
  'club-day-story',
  'fest-conference-story',
  // SB-2088: a knockout bracket, as a Story.
  'bracket-story',
  // SB-2102: a conference's matches on a Fest day, as a Story.
  'fest-conference-day-story',
  // SB-2103: a conference table across every age group, as a Story.
  'fest-conference-all-story',
];

/**
 * Templates the render page draws itself (RenderDayCard, SB-2019) rather
 * than through the share modal: a day or a table, keyed by one match.
 */
export const DAY_TEMPLATES = [
  'club-day-story',
  'fest-conference-story',
  'bracket-story',
  'fest-conference-day-story',
  'fest-conference-all-story',
];

/** True on the render page's path. */
export function isRenderPath(pathname) {
  return RENDER_PATH.test(String(pathname || ''));
}

const positiveInt = value => {
  const n = Number(value);
  return Number.isInteger(n) && n > 0 ? n : null;
};

/**
 * `?match=&template=&mode=&side=&goal=&through=` → `{ matchId, template,
 * mode, side, goal, through }`, or `{ error }` naming the first thing wrong.
 * `mode`, `side`, `goal` and `through` are optional: the card's own default
 * mode, the home side, no goal, and the table as it stands now. `goal`
 * (SB-2097) is the goal event a live goal Story is about; `through`
 * (SB-2112, YYYY-MM-DD) cuts a conference table off after that day.
 */
export function parseRenderQuery(search) {
  const q = new URLSearchParams(search || '');
  const matchId = positiveInt(q.get('match'));
  if (!matchId) return { error: 'bad-match' };
  const template = q.get('template');
  if (!RENDERABLE_TEMPLATES.includes(template))
    return { error: 'bad-template' };
  const mode = q.get('mode');
  if (mode != null && !['preview', 'result'].includes(mode))
    return { error: 'bad-mode' };
  const side = q.get('side') ?? 'home';
  if (!['home', 'away'].includes(side)) return { error: 'bad-side' };
  const goalRaw = q.get('goal');
  const goal = goalRaw == null ? null : positiveInt(goalRaw);
  if (goalRaw != null && !goal) return { error: 'bad-goal' };
  const through = q.get('through');
  if (through != null && !isDateKey(through)) return { error: 'bad-through' };
  return { matchId, template, mode: mode || null, side, goal, through };
}

/**
 * Whether every image inside `root` has finished (loaded or failed): a card
 * captured before its crests arrive draws empty circles.
 */
export function imagesSettled(root) {
  if (!root) return false;
  return Array.from(root.querySelectorAll('img')).every(img => img.complete);
}

/**
 * Every CSS background-image URL inside `root` (root included). The cards
 * draw crests and photos as backgrounds, not <img> (SB-2015).
 */
export function backgroundImageUrls(
  root,
  getStyle = el => getComputedStyle(el)
) {
  if (!root) return [];
  const urls = new Set();
  for (const el of [root, ...root.querySelectorAll('*')]) {
    const bg = getStyle(el).backgroundImage || '';
    for (const m of bg.matchAll(/url\(\s*(['"]?)(.*?)\1\s*\)/g)) {
      if (m[2] && !m[2].startsWith('data:')) urls.add(m[2]);
    }
  }
  return [...urls];
}

/** Resolves once `url` has loaded or failed, never rejects. */
export function preloadImage(url, ImageCtor = Image) {
  return new Promise(resolve => {
    const img = new ImageCtor();
    img.onload = () => resolve(true);
    img.onerror = () => resolve(false);
    img.src = url;
  });
}
