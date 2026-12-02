/**
 * Day-by-day navigation for a tournament (SB-1865 / SB-1753).
 *
 * A multi-day event (MLS NEXT Fest runs twelve days) is read one day at a
 * time: which day is open, what the chip for it says, what the address bar
 * carries so a shared link opens the same view, and what time a match kicks
 * off where it is played.
 *
 * Pure: no window, no Vue — callers pass in what they have.
 */

import { splitGroup } from './tournamentGroups';

const DATE_RE = /^\d{4}-\d{2}-\d{2}$/;

/** True for a `YYYY-MM-DD` string. */
export const isDateKey = value =>
  typeof value === 'string' && DATE_RE.test(value);

/**
 * The day a tournament opens on: the asked-for day when the tournament plays
 * on it, else today when it is a tournament day, else the first day. Null when
 * there are no days to choose from.
 */
export function pickDefaultDay(days, today = null, wanted = null) {
  const list = (days || []).map(d => d.date).filter(isDateKey);
  if (list.length === 0) return null;
  if (wanted && list.includes(wanted)) return wanted;
  if (today && list.includes(today)) return today;
  return list[0];
}

/**
 * The day before (`step` -1) or after (`step` 1) `current`, or null at
 * either end — the arrows stop, they do not wrap.
 */
export function adjacentDay(days, current, step) {
  const list = (days || []).map(d => d.date);
  const i = list.indexOf(current);
  if (i === -1) return null;
  return list[i + step] ?? null;
}

const parseKey = key => new Date(`${key}T00:00:00`);

/** `{ weekday: 'Wed', day: '2', month: 'Dec' }` for a day chip. */
export function dayChipParts(key) {
  if (!isDateKey(key)) return { weekday: '', day: '', month: '' };
  const d = parseKey(key);
  return {
    weekday: d.toLocaleDateString('en-US', { weekday: 'short' }),
    day: String(d.getDate()),
    month: d.toLocaleDateString('en-US', { month: 'short' }),
  };
}

/** "Wednesday, December 2" — the long form, for labels and empty states. */
export function formatDayLong(key) {
  if (!isDateKey(key)) return '';
  return parseKey(key).toLocaleDateString('en-US', {
    weekday: 'long',
    month: 'long',
    day: 'numeric',
  });
}

// ── address bar ─────────────────────────────────────────────────────────────

const positiveInt = value => {
  if (typeof value !== 'string' || !/^\d+$/.test(value)) return null;
  const n = Number(value);
  return Number.isSafeInteger(n) && n > 0 ? n : null;
};

/**
 * The view a tournament URL's query asks for:
 * `?day=2026-12-02&age=3&league=homegrown&conf=12&stage=showcase&group=HD%20·%20A`
 * (plus `gstage=<stage>` when the group is an option of several stages),
 * or one team's schedule, `?age=3&team=88`, or one club's day,
 * `?day=2026-12-02&club=44` (SB-1953). Anything malformed is dropped
 * rather than guessed at, so a hand-edited link still opens.
 */
export function readTournamentQuery(search) {
  const params = new URLSearchParams(search || '');
  const day = params.get('day');
  const group = params.get('group');
  const stage = params.get('stage');
  const groupStage = params.get('gstage');
  return {
    day: isDateKey(day) ? day : null,
    ageGroupId: positiveInt(params.get('age')),
    conferenceId: positiveInt(params.get('conf')),
    group: group ? group : null,
    // The stage of the group's option, when the group is an option of more
    // than one stage (SB-1875); meaningless without a group.
    groupStage:
      group && groupStage && /^[a-z][a-z0-9_]{0,39}$/.test(groupStage)
        ? groupStage
        : null,
    league: leagueFromParam(params.get('league')),
    stage: stage ? stage : null,
    teamId: positiveInt(params.get('team')),
    clubId: positiveInt(params.get('club')),
  };
}

/** `?day=…&age=…` for a view, or '' when nothing is selected. */
export function tournamentQueryString({
  day = null,
  ageGroupId = null,
  conferenceId = null,
  group = null,
  groupStage = null,
  league = null,
  stage = null,
  teamId = null,
  clubId = null,
} = {}) {
  const params = new URLSearchParams();
  if (day) params.set('day', day);
  if (ageGroupId != null) params.set('age', ageGroupId);
  if (LEAGUE_PARAMS[league]) params.set('league', LEAGUE_PARAMS[league]);
  if (conferenceId != null) params.set('conf', conferenceId);
  if (stage) params.set('stage', stage);
  if (group) params.set('group', group);
  if (group && groupStage) params.set('gstage', groupStage);
  if (teamId != null) params.set('team', teamId);
  if (clubId != null) params.set('club', clubId);
  const s = params.toString();
  return s ? `?${s}` : '';
}

// ── league (SB-1870) ────────────────────────────────────────────────────────

// The two leagues a Fest match can be narrowed to, as the API names them, and
// as the address bar carries them.
export const LEAGUES = ['Homegrown', 'Academy'];
const LEAGUE_PARAMS = { Homegrown: 'homegrown', Academy: 'academy' };

/** `homegrown` / `Academy` → the API's league name; anything else → null. */
export function leagueFromParam(value) {
  if (typeof value !== 'string') return null;
  const v = value.trim().toLowerCase();
  return LEAGUES.find(l => l.toLowerCase() === v) ?? null;
}

/** "HG" / "AD" for a league badge, '' for none. */
export function leagueBadge(league) {
  if (league === 'Homegrown') return 'HG';
  if (league === 'Academy') return 'AD';
  return '';
}

// ── venue time ──────────────────────────────────────────────────────────────

// US states by name and postal code → IANA zone. Only consulted when the API
// gives the tournament no zone of its own; a state that spans two zones takes
// the one most of it is in.
const STATE_ZONES = {
  'America/New_York': [
    'connecticut',
    'ct',
    'delaware',
    'de',
    'district of columbia',
    'dc',
    'washington, dc',
    'florida',
    'fl',
    'georgia',
    'ga',
    'maine',
    'me',
    'maryland',
    'md',
    'massachusetts',
    'ma',
    'michigan',
    'mi',
    'new hampshire',
    'nh',
    'new jersey',
    'nj',
    'new york',
    'ny',
    'north carolina',
    'nc',
    'ohio',
    'oh',
    'pennsylvania',
    'pa',
    'rhode island',
    'ri',
    'south carolina',
    'sc',
    'vermont',
    'vt',
    'virginia',
    'va',
    'west virginia',
    'wv',
    'indiana',
    'in',
    'kentucky',
    'ky',
  ],
  'America/Chicago': [
    'alabama',
    'al',
    'arkansas',
    'ar',
    'illinois',
    'il',
    'iowa',
    'ia',
    'kansas',
    'ks',
    'louisiana',
    'la',
    'minnesota',
    'mn',
    'mississippi',
    'ms',
    'missouri',
    'mo',
    'nebraska',
    'ne',
    'north dakota',
    'nd',
    'oklahoma',
    'ok',
    'south dakota',
    'sd',
    'tennessee',
    'tn',
    'texas',
    'tx',
    'wisconsin',
    'wi',
  ],
  'America/Denver': [
    'colorado',
    'co',
    'idaho',
    'id',
    'montana',
    'mt',
    'new mexico',
    'nm',
    'utah',
    'ut',
    'wyoming',
    'wy',
  ],
  'America/Phoenix': ['arizona', 'az'],
  'America/Los_Angeles': [
    'california',
    'ca',
    'nevada',
    'nv',
    'oregon',
    'or',
    'washington',
    'wa',
  ],
};
const ZONE_BY_STATE = Object.fromEntries(
  Object.entries(STATE_ZONES).flatMap(([zone, names]) =>
    names.map(n => [n, zone])
  )
);

const isValidZone = zone => {
  try {
    new Intl.DateTimeFormat('en-US', { timeZone: zone });
    return true;
  } catch {
    return false;
  }
};

/**
 * The IANA zone a tournament is played in: the API's own field when it has
 * one, else read off the state at the end of `location` ("Mesa, Arizona").
 * Null when neither says — callers then show the viewer's local time.
 */
export function venueTimeZone(tournament) {
  const own = tournament?.timezone ?? tournament?.time_zone;
  if (typeof own === 'string' && own && isValidZone(own)) return own;
  const location = String(tournament?.location ?? '')
    .trim()
    .toLowerCase();
  if (!location) return null;
  if (ZONE_BY_STATE[location]) return ZONE_BY_STATE[location];
  const parts = location.split(',').map(p => p.trim());
  for (let i = parts.length - 1; i >= 0; i -= 1) {
    if (ZONE_BY_STATE[parts[i]]) return ZONE_BY_STATE[parts[i]];
  }
  return null;
}

/** "8:00 AM" in `timeZone` (viewer local when null), or '' if unknown. */
export function formatKickoff(iso, timeZone = null) {
  if (!iso) return '';
  const d = new Date(iso);
  if (Number.isNaN(d.getTime())) return '';
  return d.toLocaleTimeString('en-US', {
    hour: 'numeric',
    minute: '2-digit',
    hour12: true,
    ...(timeZone ? { timeZone } : {}),
  });
}

/** "MST" for a zone on a given instant, or '' when it cannot be named. */
export function zoneAbbreviation(timeZone, at = new Date()) {
  if (!timeZone) return '';
  try {
    const part = new Intl.DateTimeFormat('en-US', {
      timeZone,
      timeZoneName: 'short',
    })
      .formatToParts(at)
      .find(p => p.type === 'timeZoneName');
    return part?.value ?? '';
  } catch {
    return '';
  }
}

/**
 * Matches grouped under kickoff time-slot headers, in kickoff order. Matches
 * with no kickoff collect last under a `null` slot ("Time TBD") rather than
 * vanishing.
 */
export function groupByTimeSlot(matches = [], timeZone = null) {
  const sorted = matches.slice().sort((a, b) => {
    const ka = a.scheduled_kickoff || '￿';
    const kb = b.scheduled_kickoff || '￿';
    if (ka !== kb) return ka < kb ? -1 : 1;
    return (a.id || 0) - (b.id || 0);
  });
  const slots = new Map();
  for (const m of sorted) {
    const label = formatKickoff(m.scheduled_kickoff, timeZone) || null;
    if (!slots.has(label)) slots.set(label, []);
    slots.get(label).push(m);
  }
  return [...slots.entries()].map(([label, slotMatches]) => ({
    key: label ?? 'tbd',
    label,
    matches: slotMatches,
  }));
}

// ── conference → group side (SB-1753) ───────────────────────────────────────

// A Fest group key carries its division side (`HD · A`, `AD · A` — see
// docs/features/TOURNAMENTS.md "Group format"). A Homegrown conference plays
// in HD groups and an Academy one in AD groups.
const LEAGUE_GROUP_DIVISION = { Homegrown: 'HD', Academy: 'AD' };
const SIDES = new Set(Object.values(LEAGUE_GROUP_DIVISION));

/**
 * The groups worth offering once a conference is chosen: its side's only,
 * when the groups say which side they are. Otherwise every group — a guess
 * that hid the visitor's group would be worse than a long list.
 */
export function groupsForConference(groups, conference) {
  return groupsForLeague(groups, conference?.league);
}

/**
 * The same narrowing for a league on its own (the league toggle). A group
 * has a side when its division is HD or AD — a pool ("HD · A"), a side's
 * bracket ("HD · Bracket A") or a side's competition ("AD · Cup Bracket A");
 * a group namespaced by a competition ("Showcase · Group 17", SB-1873) is
 * played by both leagues' teams, so it is always kept.
 */
export function groupsForLeague(groups, league) {
  if (!Array.isArray(groups)) return groups;
  const side = LEAGUE_GROUP_DIVISION[league];
  if (!side) return groups;
  const sided = g => SIDES.has(g.division);
  if (!groups.some(g => sided(g) && g.division === side)) return groups;
  return groups.filter(g => !sided(g) || g.division === side);
}

/**
 * The groups worth offering once a stage is chosen. Groups that say which
 * stage they are in (`stage`) keep only that stage's; otherwise a stage that
 * names a division side ("AD · Cup", or a `division` field) keeps that side's
 * groups when the groups are namespaced. Anything else is left alone, for the
 * same reason as above.
 */
export function groupsForStage(groups, stage) {
  if (!Array.isArray(groups) || !stage) return groups;
  if (groups.some(g => g.stage != null)) {
    return groups.filter(g => g.stage === stage.key);
  }
  const side = stage.division ?? splitGroup(stage.label).division;
  if (!side || !groups.some(g => g.division === side)) return groups;
  return groups.filter(g => g.division === side);
}

/**
 * The groups the Group control offers for the whole selection: a conference
 * narrows to its side (a league toggle does the same when no conference is
 * chosen), then a stage to its own groups.
 *
 * Groups that say their stage (SB-1873: "Showcase · Group 17" is in
 * `showcase`, "GA Cup Qualifier · Group A" in `ga_cup_qualifier`) are offered
 * under it, whatever the stage's key. Groups that do not are group-stage
 * pools, so another stage has none of them to offer.
 */
export function offeredGroupsFor({
  groups,
  conference = null,
  league = null,
  stage = null,
}) {
  const staged = Array.isArray(groups) && groups.some(g => g.stage != null);
  if (
    stage &&
    !staged &&
    stage.key !== GROUP_STAGE_KEY &&
    Array.isArray(groups)
  ) {
    return [];
  }
  const side = conference
    ? groupsForConference(groups, conference)
    : groupsForLeague(groups, league);
  return groupsForStage(side, stage);
}

// The stage (round) key of group-stage groups that name no competition.
export const GROUP_STAGE_KEY = 'group_stage';

/**
 * How a group is named in the Group control. Inside its own stage it is its
 * short `label`: the competition is already said by the stage, so
 * "Showcase · Group 17" is "Group 17" and "GA Cup Qualifier Bracket A" is
 * "Bracket A" (SB-1875), while a side's bracket on a round stage keeps its
 * side ("HD · Bracket A" is its own label). In the group stage, and with no
 * stage chosen, it is the stored key, which keeps "HD · A" and "AD · A" apart.
 */
export function groupDisplayLabel(group, stageKey = null) {
  if (!group) return '';
  if (
    stageKey &&
    group.stage === stageKey &&
    stageKey !== GROUP_STAGE_KEY &&
    group.label
  ) {
    return group.label;
  }
  return group.key;
}

/**
 * One Group option's identity: a stored group can be a group of two stages
 * ("Final · Group A" on the group stage and on the final), so the stage is
 * part of it (SB-1875).
 */
export const groupOptionId = g => `${g?.stage ?? ''}|${g?.key ?? ''}`;

/**
 * The option a selected group is, among `groups`: the one of `stage` when
 * there is one, else the first with that key; null when there is none.
 */
export function findGroupOption(groups, key, stage = null) {
  const options = (groups || []).filter(g => g.key === key);
  return options.find(g => g.stage === stage) ?? options[0] ?? null;
}

/**
 * A conference's name, with its league added when another conference has
 * the same name ("Northeast" is both Homegrown and Academy).
 */
export function conferenceDisplayName(conference, all = []) {
  if (!conference) return '';
  const shared = (all || []).some(
    c => c.id !== conference.id && c.name === conference.name
  );
  return shared && conference.league
    ? `${conference.name} (${conference.league})`
    : conference.name;
}

/** `YYYY-MM-DD` for `now` in `timeZone`, or null when there is no zone. */
export function dateKeyInZone(timeZone, now = new Date()) {
  if (!timeZone) return null;
  try {
    // en-CA formats a date as YYYY-MM-DD.
    const key = new Intl.DateTimeFormat('en-CA', {
      timeZone,
      year: 'numeric',
      month: '2-digit',
      day: '2-digit',
    }).format(now);
    return isDateKey(key) ? key : null;
  } catch {
    return null;
  }
}

// ── remembered view (SB-1905) ───────────────────────────────────────────────

// What a return visit restores. The day is left out on purpose: a viewer back
// tomorrow wants today's matches, not yesterday's.
const REMEMBERED = [
  'ageGroupId',
  'conferenceId',
  'group',
  'groupStage',
  'league',
  'stage',
  'teamId',
];

/** True when a view from the address bar asks for anything at all. */
export function hasTournamentView(view) {
  return Object.values(view || {}).some(v => v != null);
}

/**
 * The filter-memory entry for a view (`readTournamentQuery` shape) of
 * tournament `tournamentId`. Every field is written, `null` included, so a
 * cleared filter overwrites the one remembered before it.
 */
export function tournamentViewToRemember(view, tournamentId) {
  const entry = { v: 1, tournamentId };
  for (const key of REMEMBERED) entry[key] = view?.[key] ?? null;
  return entry;
}

/**
 * The view to restore from a filter-memory entry, or `{}` when it is for
 * another tournament or holds nothing. Round-tripped through the address-bar
 * format, so it is checked exactly as a link is; `load` then drops whatever
 * the tournament no longer offers.
 */
export function rememberedTournamentView(saved, tournamentId) {
  if (!saved || Number(saved.tournamentId) !== tournamentId) return {};
  const picked = {};
  for (const key of REMEMBERED) picked[key] = saved[key] ?? null;
  const view = readTournamentQuery(tournamentQueryString(picked));
  view.day = null;
  return hasTournamentView(view) ? view : {};
}
