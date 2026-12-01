/**
 * Pure helpers for the Fest Match of the Day share card (SB-1930).
 *
 * A pick is one entry of `GET /api/tournaments/{id}/motd?date=` — `{
 * age_group, age_group_id, stage, stage_label, match_date, blurb, reasons,
 * match }`. Its blurb and reasons are optional: a pick with neither is still
 * the Match of the Day, and the card draws the fixture without a "why".
 */

import { festKickoff, ordinal } from './festCard';
import { splitGroup } from './tournamentGroups';

// The card has room for three reasons; the banner may list more.
export const MOTD_MAX_REASONS = 3;
// Past these the copy is cut at a word and given an ellipsis, so a long
// blurb never pushes the reasons off the card.
export const MOTD_BLURB_MAX = 180;
export const MOTD_REASON_MAX = 90;

/** The pick whose match is `matchId`, or null. */
export function motdPickFor(picks, matchId) {
  if (!Array.isArray(picks) || matchId == null) return null;
  return picks.find(p => p?.match?.id === matchId) || null;
}

/** `text` cut at a word boundary to `max` characters, with an ellipsis. */
export function clampCopy(text, max) {
  const s = String(text ?? '')
    .replace(/\s+/g, ' ')
    .trim();
  if (!s) return null;
  if (s.length <= max) return s;
  const cut = s.slice(0, max - 1);
  const space = cut.lastIndexOf(' ');
  const head = space > max * 0.6 ? cut.slice(0, space) : cut;
  return `${head.replace(/[\s,;:.–—-]+$/, '')}…`;
}

/** The pick's blurb, trimmed and clamped; null when there is none. */
export function motdBlurb(pick) {
  return clampCopy(pick?.blurb, MOTD_BLURB_MAX);
}

/** Up to three reason texts, trimmed and clamped; [] when there are none. */
export function motdReasons(pick) {
  if (!Array.isArray(pick?.reasons)) return [];
  return pick.reasons
    .map(r => clampCopy(typeof r === 'string' ? r : r?.text, MOTD_REASON_MAX))
    .filter(Boolean)
    .slice(0, MOTD_MAX_REASONS);
}

/**
 * "U17 · Pro Player Pathway": the slot the pick is for. The stage label is
 * the pick's own; a pick without one falls back to the division half of the
 * match's group ("Showcase · Group 17" → "Showcase"). Either half may be
 * missing; '' when both are.
 */
export function motdSlotLabel(pick, match = pick?.match) {
  const rawAge = pick?.age_group || match?.age_group_name || null;
  const age = rawAge && rawAge !== 'Unknown' ? rawAge : null;
  const stage =
    pick?.stage_label || splitGroup(match?.tournament_group).division || null;
  return [age, stage].filter(Boolean).join(' · ');
}

/**
 * "WED DEC 2": the day the pick is for, in the venue's time zone. Falls back
 * to the pick's own date when the match has no kickoff.
 */
export function motdDayLabel(pick, match = pick?.match) {
  const k = festKickoff({
    ...(match || {}),
    match_date: match?.match_date || pick?.match_date,
  });
  return [k.day, k.date].filter(Boolean).join(' ');
}

/**
 * One team's line under its name: "Northeast · 9th of 20" from
 * `sideStats()`. Conference alone when the table place is unknown; null when
 * there is no conference.
 */
export function motdTeamLine(stats) {
  if (!stats?.conference) return null;
  if (!stats.position) return stats.conference;
  const place = stats.tableSize
    ? `${ordinal(stats.position)} of ${stats.tableSize}`
    : ordinal(stats.position);
  return `${stats.conference} · ${place}`;
}

/**
 * Body sizes for the "why" panel: the less there is to say, the bigger it
 * is set, so a blurb on its own does not sit tiny in an empty panel.
 */
export function motdCopySizes(blurb, reasons = []) {
  const chars =
    String(blurb || '').length +
    reasons.reduce((n, r) => n + String(r).length, 0);
  if (chars <= 120) return { blurb: 46, reason: 38 };
  if (chars <= 260) return { blurb: 40, reason: 34 };
  return { blurb: 36, reason: 31 };
}
