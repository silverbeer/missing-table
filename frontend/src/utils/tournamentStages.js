// Stage sections of the tournament match list (SB-1749).
//
// MLS NEXT Fest has rounds that are neither a group stage nor an elimination
// tree: showcase, placement finals and consolation. Each renders as its own
// section rather than falling into the catch-all "Matches" bucket.
//
// For these rounds `tournament_group` carries a stage label rather than a
// group ("HD · Showcase", "HD · Group Play", "GA Cup Qualifier"), and one
// round can hold several of them, so a section is one (round, stage label)
// pair and is titled with the label.
//
// SB-1873: a group-stage match whose group names a competition is in that
// competition's stage ("Showcase · Group 17" is `showcase`), the stage the
// Stage chips filter on. The API sends it as `stage_key` / `stage_label` on
// every match; `matchStage` reads those and, for a row without them, works
// them out with the rule of `match_stage_key` in
// backend/dao/tournament_filters.py — change one and change the other.

import { GROUP_SEPARATOR, GROUP_WHITESPACE } from './tournamentGroups';

export const GROUP_STAGE_ROUND = 'group_stage';

// Every round key, as ROUND_SEQUENCE in tournament_filters.py.
const ROUND_KEYS = new Set([
  'group_stage',
  'round_of_32',
  'round_of_16',
  'quarterfinal',
  'semifinal',
  'final',
  'third_place',
  'wildcard',
  'silver_semifinal',
  'bronze_semifinal',
  'silver_final',
  'bronze_final',
  'showcase',
  'consolation',
  'placement_final',
]);
const DIVISION_TOKENS = new Set(['HD', 'AD']);
const COMPETITION_MERGES = new Set(['showcase']);
const COMPETITION_SUFFIX = '_groups';
const STAGE_KEY_PATTERN = /^[a-z][a-z0-9]*(_[a-z0-9]+)*$/;
const STAGE_KEY_MAX_LENGTH = 40;
const LOWER_WORDS = new Set(['of']);

const isSpace = ch => GROUP_WHITESPACE.includes(ch);

/** The competition a group-stage group names, or null (`group_competition`). */
export function groupCompetition(group) {
  if (group == null) return null;
  const text = String(group);
  let lead = 0;
  while (lead < text.length && isSpace(text[lead])) lead += 1;
  const at = text.indexOf(GROUP_SEPARATOR, lead);
  if (at < 0) return null;
  let start = lead;
  let end = at;
  while (start < end && isSpace(text[start])) start += 1;
  while (end > start && isSpace(text[end - 1])) end -= 1;
  const name = text.slice(start, end);
  if (!name || DIVISION_TOKENS.has(name.toUpperCase())) return null;
  return name;
}

/** A competition name as a stage key, or null (`competition_stage_key`). */
export function competitionStageKey(name) {
  let slug = name
    .toLowerCase()
    .replace(/[^a-z0-9]+/g, '_')
    .replace(/^_+|_+$/g, '');
  slug = slug.slice(0, STAGE_KEY_MAX_LENGTH).replace(/_+$/, '');
  if (!STAGE_KEY_PATTERN.test(slug)) return null;
  if (
    slug === 'none' ||
    (ROUND_KEYS.has(slug) && !COMPETITION_MERGES.has(slug))
  ) {
    slug =
      slug
        .slice(0, STAGE_KEY_MAX_LENGTH - COMPETITION_SUFFIX.length)
        .replace(/_+$/, '') + COMPETITION_SUFFIX;
  }
  return slug;
}

const humanize = key =>
  key
    .split('_')
    .filter(Boolean)
    .map((w, i) =>
      i && LOWER_WORDS.has(w) ? w : w.slice(0, 1).toUpperCase() + w.slice(1)
    )
    .join(' ');

/**
 * `{ key, label }` of the stage a match is in, as the Stage chips name it;
 * both null for a match with no round.
 */
export function matchStage(match) {
  if (match?.stage_key !== undefined) {
    return { key: match.stage_key ?? null, label: match.stage_label ?? null };
  }
  const round = match?.tournament_round;
  if (round == null || !String(round).trim()) return { key: null, label: null };
  if (round !== GROUP_STAGE_ROUND)
    return { key: round, label: humanize(round) };
  const name = groupCompetition(match.tournament_group);
  const key = (name && competitionStageKey(name)) || GROUP_STAGE_ROUND;
  return {
    key,
    label: key === GROUP_STAGE_ROUND ? humanize(key) : name,
  };
}

/**
 * The group-stage matches split by stage: `group_stage` itself, and one
 * entry per competition stage (`{ key, label, matches }`), in label order.
 * `showcase` is left out — it is the Showcase round's stage and is drawn
 * with it (see `buildShowcaseSections`).
 */
export function groupStageSections(matches) {
  const plain = [];
  const byKey = new Map();
  for (const m of matches || []) {
    if (m.tournament_round !== GROUP_STAGE_ROUND) continue;
    const { key, label } = matchStage(m);
    if (key === GROUP_STAGE_ROUND) {
      plain.push(m);
      continue;
    }
    if (COMPETITION_MERGES.has(key)) continue;
    if (!byKey.has(key)) byKey.set(key, { key, label, matches: [] });
    byKey.get(key).matches.push(m);
  }
  const competitions = [...byKey.values()].sort(
    (a, b) =>
      (a.label || a.key).localeCompare(b.label || b.key) ||
      (a.key < b.key ? -1 : 1)
  );
  return { plain, competitions };
}

/**
 * The Showcase stage's sections. Legacy rows (`tournament_round=showcase`)
 * are one section per stage label, as before; once any of the stage's
 * matches is a re-sent group-stage row ("Showcase · Group 17") the stage is
 * one section, so the list reads the same before, during and after the
 * re-send. `groups` says the rows carry groups worth a chip.
 */
export function buildShowcaseSections(matches, section) {
  const all = (matches || []).filter(m => matchStage(m).key === section.round);
  const grouped = all.find(m => m.tournament_round === GROUP_STAGE_ROUND);
  if (!grouped) {
    return buildStageSections(all, section).map(s => ({ ...s, groups: false }));
  }
  return [
    {
      key: `${section.round}:stage`,
      title: matchStage(grouped).label || section.title,
      matches: all,
      groups: true,
    },
  ];
}

// In playing order within a list. `title` is the section heading when the
// matches carry no stage label.
export const STAGE_ROUND_SECTIONS = [
  { round: 'showcase', title: 'Showcase' },
  { round: 'placement_final', title: 'Placement Finals' },
  { round: 'consolation', title: 'Consolation' },
];

export const STAGE_ROUNDS = new Set(STAGE_ROUND_SECTIONS.map(s => s.round));

/**
 * Heading for one stage section. A label that already names the round stands
 * alone ("HD · Showcase"); otherwise the round leads so two rounds sharing a
 * label stay distinguishable ("Placement Finals — HD · Group Play" vs
 * "Consolation — HD · Group Play").
 */
export function stageSectionTitle(roundTitle, stageLabel) {
  const label = (stageLabel ?? '').trim();
  if (!label) return roundTitle;
  if (label.toLowerCase().includes(roundTitle.toLowerCase())) return label;
  return `${roundTitle} — ${label}`;
}

/**
 * Split matches of one stage round into sections, one per stage label, in
 * label order with unlabelled matches last. Returns [] when the round has no
 * matches. Match order within a section is the order given.
 */
export function buildStageSections(matches, { round, title }) {
  const byLabel = new Map();
  for (const m of matches || []) {
    if (m.tournament_round !== round) continue;
    const label = (m.tournament_group ?? '').trim();
    if (!byLabel.has(label)) byLabel.set(label, []);
    byLabel.get(label).push(m);
  }
  return [...byLabel.keys()]
    .sort((a, b) => {
      if (!a || !b) return a ? -1 : b ? 1 : 0;
      return a.localeCompare(b);
    })
    .map(label => ({
      key: `${round}:${label}`,
      title: stageSectionTitle(title, label),
      matches: byLabel.get(label),
    }));
}
