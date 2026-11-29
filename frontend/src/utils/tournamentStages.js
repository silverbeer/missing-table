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
// SB-1873, SB-1875: a match is in the stage its group's competition names, on
// every round ("GA Cup Qualifier · Group A" on the group stage and "GA Cup
// Qualifier Bracket A" on the round of 16 are both `ga_cup_qualifier`), else
// in its round's stage — the stage the Stage chips filter on. The API sends
// it on every match (`stage_key`, `stage_label`, `stage_group`,
// `stage_competition`); `matchStage` reads those and, for a row without them,
// works them out with `match_stage_of` in backend/dao/tournament_filters.py —
// change one and change the other.

import { GROUP_SEPARATOR, GROUP_WHITESPACE } from './tournamentGroups';
import {
  KNOCKOUT_ROUNDS,
  ROUND_LABELS_LONG,
  ROUND_LABELS_SHORT,
} from './tournamentRounds';

export const GROUP_STAGE_ROUND = 'group_stage';

// Every round key in playing order, as ROUND_SEQUENCE in tournament_filters.py.
export const ROUND_SEQUENCE = [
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
];
const ROUND_KEYS = new Set(ROUND_SEQUENCE);
const DIVISION_TOKENS = new Set(['HD', 'AD']);
const COMPETITION_MERGES = new Set(['showcase']);
const COMPETITION_SUFFIX = '_groups';
const STAGE_KEY_PATTERN = /^[a-z][a-z0-9]*(_[a-z0-9]+)*$/;
const STAGE_KEY_MAX_LENGTH = 40;
const LOWER_WORDS = new Set(['of']);
// The same three patterns as tournament_filters.py.
const POOL = '(?:[A-Z]|[0-9]{1,3}|[A-Z][0-9]{1,2})';
const SUB_TOKEN =
  /^(?:(.*[^ ]) +)?((?:Group|Bracket) +(?:[A-Za-z]|[0-9]{1,3}))$/;
const POOL_LABEL = new RegExp(`^${POOL}$`);
const DASH_POOL = new RegExp(`^(.*[^ ]) - (${POOL})$`);
const EVENT_SEPARATOR = ' - ';

const isSpace = ch => GROUP_WHITESPACE.includes(ch);
const trimSpace = text => {
  let start = 0;
  let end = text.length;
  while (start < end && isSpace(text[start])) start += 1;
  while (end > start && isSpace(text[end - 1])) end -= 1;
  return text.slice(start, end);
};

/**
 * A stored group read as `{ name, base, sub }` (`_parse_group`): the
 * competition, the name without its HD / AD side, and the group or bracket
 * inside it.
 */
export function parseGroup(group) {
  const none = { name: null, base: null, sub: null };
  if (group == null) return none;
  const text = String(group);
  let lead = 0;
  while (lead < text.length && isSpace(text[lead])) lead += 1;
  const at = text.indexOf(GROUP_SEPARATOR, lead);
  let division = null;
  let rest;
  if (at >= 0) {
    const head = trimSpace(text.slice(lead, at));
    rest = trimSpace(text.slice(at + GROUP_SEPARATOR.length));
    if (head && !DIVISION_TOKENS.has(head.toUpperCase())) {
      return { name: head, base: head, sub: rest || null };
    }
    division = head || null;
  } else {
    rest = trimSpace(text);
  }
  if (!rest) return none;
  if (POOL_LABEL.test(rest)) return { ...none, sub: rest };
  const token = SUB_TOKEN.exec(rest) || DASH_POOL.exec(rest);
  const base = token ? token[1] || null : rest;
  const sub = token ? token[2] : null;
  if (!base) return { ...none, sub };
  return { name: division ? `${division} ${base}` : base, base, sub };
}

const slugOf = name => {
  if (!name) return null;
  const slug = name
    .toLowerCase()
    .replace(/[^a-z0-9]+/g, '_')
    .replace(/^_+|_+$/g, '')
    .slice(0, STAGE_KEY_MAX_LENGTH)
    .replace(/_+$/, '');
  return STAGE_KEY_PATTERN.test(slug) ? slug : null;
};

/** A competition name as a stage key, or null (`competition_stage_key`). */
export function competitionStageKey(name) {
  let slug = slugOf(name);
  if (slug == null) return null;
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
 * `{ key, label, group, competition }` of the stage a match is in, as the
 * Stage chips name it; all null for a match with no round.
 */
export function matchStage(match) {
  if (match?.stage_key !== undefined) {
    return {
      key: match.stage_key ?? null,
      label: match.stage_label ?? null,
      group: match.stage_group ?? null,
      competition: match.stage_competition ?? false,
    };
  }
  const round = match?.tournament_round;
  if (round == null || round === '') {
    return { key: null, label: null, group: null, competition: null };
  }
  const parts = parseGroup(match.tournament_group);
  const key = parts.name ? competitionStageKey(parts.name) : null;
  if (key != null) {
    const own = [
      slugOf(parts.name),
      slugOf(parts.base),
      slugOf(parts.name.split(EVENT_SEPARATOR).pop()),
    ];
    const competition = !own.includes(round);
    return {
      key: competition ? key : round,
      label: competition ? parts.name : humanize(round),
      group: parts.sub,
      competition,
    };
  }
  return {
    key: round,
    label: humanize(round),
    group: parts.sub,
    competition: false,
  };
}

export const roundRank = round => {
  const i = ROUND_SEQUENCE.indexOf(round);
  return i === -1 ? ROUND_SEQUENCE.length : i;
};
const roundName = round => ROUND_LABELS_LONG[round] ?? humanize(round ?? '');
const roundShort = round => ROUND_LABELS_SHORT[round] ?? roundName(round);
const natural = (a, b) =>
  String(a).localeCompare(String(b), undefined, { numeric: true });

/**
 * "GA Cup Qualifier — Round of 16 · Bracket A"; the stage alone when the
 * round is its name or is not worth saying (`roundLabel` null).
 */
export function competitionSectionTitle(stageLabel, roundLabel, sub = null) {
  const head =
    !roundLabel || stageLabel.toLowerCase() === roundLabel.toLowerCase()
      ? stageLabel
      : `${stageLabel} — ${roundLabel}`;
  return sub ? `${head} · ${sub}` : head;
}

/**
 * The list's sections for competition stages (SB-1875), and the matches left
 * for the round sections. A stage is a competition when any of its matches is
 * named by its group. Its sections are by round in playing order — the group
 * stage as one section with group chips, any other round one section per
 * bracket ("GA Cup Qualifier — Round of 16 · Bracket A"). A stage that
 * plays one round, not a knockout, does not name it: "Pro Player Pathway",
 * "GA Cup Showcase · Bracket A", "Showcase". Stages are in the
 * order of the earliest round they play (`rank`, a ROUND_SEQUENCE index),
 * then by label. `shortTitle` is the phone heading, with the short round
 * label, when it differs.
 */
export function competitionSections(matches) {
  const all = (matches || []).map(m => ({ m, st: matchStage(m) }));
  const stages = new Map();
  for (const { st } of all) {
    if (st.key && st.competition && !stages.has(st.key)) {
      stages.set(st.key, { key: st.key, label: st.label, rows: [] });
    }
  }
  const rest = [];
  for (const { m, st } of all) {
    if (st.key && stages.has(st.key)) stages.get(st.key).rows.push(m);
    else rest.push(m);
  }
  const first = s =>
    Math.min(...s.rows.map(m => roundRank(m.tournament_round)));
  const sections = [];
  for (const stage of [...stages.values()].sort(
    (a, b) => first(a) - first(b) || natural(a.label, b.label)
  )) {
    const byRound = new Map();
    for (const m of stage.rows) {
      const round = m.tournament_round;
      if (!byRound.has(round)) byRound.set(round, []);
      byRound.get(round).push(m);
    }
    const rounds = [...byRound.keys()].sort(
      (a, b) => roundRank(a) - roundRank(b) || natural(a, b)
    );
    const oneRound = rounds.length === 1 && !KNOCKOUT_ROUNDS.has(rounds[0]);
    for (const round of rounds) {
      const rows = byRound.get(round);
      const groupStage = round === GROUP_STAGE_ROUND;
      const bySub = new Map();
      for (const m of rows) {
        const sub = groupStage ? null : matchStage(m).group;
        if (!bySub.has(sub)) bySub.set(sub, []);
        bySub.get(sub).push(m);
      }
      const subs = [...bySub.keys()].sort((a, b) =>
        a == null ? -1 : b == null ? 1 : natural(a, b)
      );
      for (const sub of subs) {
        const title = competitionSectionTitle(
          stage.label,
          oneRound ? null : roundName(round),
          sub
        );
        const short = competitionSectionTitle(
          stage.label,
          oneRound ? null : roundShort(round),
          sub
        );
        sections.push({
          key: `stage:${stage.key}:${round}:${sub ?? ''}`,
          stage: stage.key,
          rank: first(stage),
          title,
          shortTitle: short !== title ? short : null,
          matches: bySub.get(sub),
          showRoundChip: false,
          showGroupChip: groupStage,
        });
      }
    }
  }
  return { sections, rest };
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
