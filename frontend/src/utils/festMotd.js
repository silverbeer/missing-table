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

// --- The banner's stats panel and copy (SB-1943) -----------------------------

const isFiniteNum = v => typeof v === 'number' && Number.isFinite(v);

/** "Homegrown Southeast (Pro Player Pathway)" → "Southeast" (the league word
 * goes too: both teams' tables are named in the same league here). */
export function shortConference(name) {
  return (
    String(name ?? '')
      .replace(/\s*\([^)]*\)\s*$/, '')
      .replace(/^(Homegrown|Academy)\s+/, '')
      .trim() || null
  );
}

/**
 * The conference table a MOTD side is judged in: for a Pro Player Pathway
 * pick the pathway table, else the league table — whichever has results,
 * so a pro academy's empty league row never hides its pathway record.
 */
function motdConference(conferences, stage) {
  const withResults = (conferences || []).filter(
    c => c && !c.no_results && (c.kind === 'league' || c.kind === 'pathway')
  );
  const order =
    stage === 'pro_player_pathway'
      ? ['pathway', 'league']
      : ['league', 'pathway'];
  for (const kind of order) {
    const hit = withResults.find(c => c.kind === kind);
    if (hit) return hit;
  }
  return null;
}

/**
 * One side of `/api/matches/{id}/matchup` reduced to the banner's stats
 * panel. Absent is null, never 0: a team with no table has no rank, record
 * or points per game, and an empty form is [].
 */
export function motdTapeSide(side, stage) {
  const dossier = side && !side.error ? side.dossier : null;
  const usable = dossier && !dossier.error ? dossier : null;
  const conf = motdConference(usable?.conferences, stage);
  const record =
    conf && [conf.wins, conf.draws, conf.losses].every(isFiniteNum)
      ? `${conf.wins}-${conf.draws}-${conf.losses}`
      : null;
  return {
    conference: conf ? shortConference(conf.division?.name) : null,
    position: conf && isFiniteNum(conf.position) ? conf.position : null,
    tableSize: conf && isFiniteNum(conf.table_size) ? conf.table_size : null,
    record,
    ppg: conf && isFiniteNum(conf.ppg) ? conf.ppg.toFixed(2) : null,
    // Newest first, as the API sends it; ScoutingFormStrip flips it.
    form: (usable?.form || [])
      .filter(f => ['W', 'D', 'L'].includes(f?.result))
      .slice(0, 5),
  };
}

/** Both sides, or null when the matchup has neither (nothing to draw). */
export function motdTape(matchup, stage) {
  if (!matchup || matchup.error) return null;
  const home = motdTapeSide(matchup.home, stage);
  const away = motdTapeSide(matchup.away, stage);
  const empty = s => !s.conference && !s.form.length;
  return empty(home) && empty(away) ? null : { home, away };
}

/** Drop the conference "(Pro Player Pathway)" tails and a "<Stage> MOTD: "
 * prefix: the banner's header already names the stage. */
export function tidyMotdCopy(text, stageLabel = '') {
  let s = String(text ?? '').replace(/\s*\((?:Pro Player Pathway)\)/g, '');
  if (stageLabel) {
    const esc = stageLabel.replace(/[.*+?^${}()|[\]\\]/g, '\\$&');
    s = s.replace(new RegExp(`^${esc}\\s+MOTD:\\s*`, 'i'), '');
  }
  return s
    .replace(/^MOTD:\s*/i, '')
    .replace(/\s+/g, ' ')
    .trim();
}

const POSITION_LINE = /:\s*\d+(?:st|nd|rd|th) of \d+ in /i;
const FORM_LINE = /'s last \d+ results:/i;

/**
 * The reasons worth a line beside the header and the stats panel: a reason
 * that only names the slot ("U17 Pro Player Pathway") goes, and, when the
 * panel is drawn, so do table-place and last-N lines it already shows.
 * Returns tidied texts.
 */
export function motdBannerReasons(
  reasons,
  { ageGroup = '', stageLabel = '', tapeShown = false } = {}
) {
  if (!Array.isArray(reasons)) return [];
  const slot = `${ageGroup} ${stageLabel}`.trim().toLowerCase();
  return reasons
    .map(r => tidyMotdCopy(typeof r === 'string' ? r : r?.text, stageLabel))
    .filter(Boolean)
    .filter(
      t =>
        t.toLowerCase() !== slot && t.toLowerCase() !== stageLabel.toLowerCase()
    )
    .filter(t => !tapeShown || !(POSITION_LINE.test(t) || FORM_LINE.test(t)));
}

/**
 * The line over the stats panel that says why the pair stands out, from the
 * tables alone: "Both lead their conference" / "Both top 3 in their
 * conference". Null when either place is unknown or either is outside the top
 * three — never a guess.
 */
export function motdTapeHeadline(tape) {
  const a = tape?.home?.position;
  const b = tape?.away?.position;
  if (!a || !b) return null;
  if (a === 1 && b === 1) return 'Both lead their conference';
  if (a <= 3 && b <= 3) return 'Both top 3 in their conference';
  return null;
}
