/**
 * A tournament's match list, cut into the headings the page shows.
 */
import { groupMatchesByDay } from './tournamentStatus';
import { KNOCKOUT_ROUNDS, KNOCKOUT_ROUND_ORDER } from './tournamentRounds';
import {
  STAGE_ROUNDS,
  STAGE_ROUND_SECTIONS,
  buildStageSections,
  competitionSections,
  roundRank,
} from './tournamentStages';

/** By date, then kick-off, then id. No kick-off yet: still under its own day. */
export function byKickoffAsc(a, b) {
  const da = a.match_date || '';
  const db = b.match_date || '';
  if (da !== db) return da < db ? -1 : 1;
  const ka = a.scheduled_kickoff || '';
  const kb = b.scheduled_kickoff || '';
  if (ka !== kb) return ka < kb ? -1 : 1;
  return (a.id || 0) - (b.id || 0);
}

// Round first (R32 → … → Final), then in order within the round.
const byRound = (a, b) =>
  KNOCKOUT_ROUND_ORDER.indexOf(a.tournament_round) -
    KNOCKOUT_ROUND_ORDER.indexOf(b.tournament_round) || byKickoffAsc(a, b);

// SB-1875: competition stages sit at the earliest round they play (`rank`);
// the round sections keep their own order, each just after the competitions of
// the round it starts at, so a tournament with no competition reads as before.
const RANK = {
  group: roundRank('group_stage') + 0.5,
  showcase: roundRank('group_stage') + 0.6,
  knockout: roundRank('round_of_32') + 0.5,
  placement_final: roundRank('consolation') + 0.4,
  consolation: roundRank('consolation') + 0.5,
  untagged: Infinity,
};

const isUntagged = m =>
  !m.tournament_round ||
  (!KNOCKOUT_ROUNDS.has(m.tournament_round) &&
    !STAGE_ROUNDS.has(m.tournament_round) &&
    m.tournament_round !== 'group_stage');

/**
 * Sections in the order they are played, each with its matches grouped into
 * days. A section with no matches is left out: no heading over nothing.
 */
export function tournamentListSections(matches) {
  const split = competitionSections(matches.slice().sort(byKickoffAsc));
  const rest = split.rest;
  const stage = round =>
    buildStageSections(
      rest,
      STAGE_ROUND_SECTIONS.find(s => s.round === round)
    ).map(section => ({
      ...section,
      rank: RANK[round],
      showRoundChip: false,
      showGroupChip: false,
    }));

  return (
    [
      // A competition played on the showcase round sits with the Showcase
      // sections, where its rows were drawn before SB-1875.
      ...split.sections.map(s =>
        s.rank === roundRank('showcase') ? { ...s, rank: RANK.showcase } : s
      ),
      {
        key: 'group',
        rank: RANK.group,
        title: 'Group Stage',
        matches: rest.filter(m => m.tournament_round === 'group_stage'),
        showRoundChip: false,
        showGroupChip: true,
      },
      ...stage('showcase'),
      {
        key: 'knockout',
        rank: RANK.knockout,
        title: 'Knockout Rounds',
        matches: rest
          .filter(m => KNOCKOUT_ROUNDS.has(m.tournament_round))
          .sort(byRound),
        showRoundChip: true,
        showGroupChip: true,
      },
      ...stage('placement_final'),
      ...stage('consolation'),
      {
        key: 'untagged',
        rank: RANK.untagged,
        title: 'Matches',
        matches: rest.filter(isUntagged),
        showRoundChip: false,
        showGroupChip: false,
      },
    ]
      // Stable: sections of one rank keep the order they were built in.
      .sort((a, b) => a.rank - b.rank)
      .filter(section => section.matches.length > 0)
      .map(section => ({
        ...section,
        days: groupMatchesByDay(section.matches),
      }))
  );
}

/**
 * The part of the tournament that is happening, for the status ribbon: that of
 * the live matches when there are any. Null when it is a mix, or nothing.
 */
export function currentStageLabel(matches) {
  // 'in_progress' is an alias kept for older payloads (SB-910).
  const live = matches.filter(m =>
    ['live', 'in_progress'].includes(m.match_status)
  );
  const pool = live.length > 0 ? live : matches;
  const knockout = pool.some(m => KNOCKOUT_ROUNDS.has(m.tournament_round));
  const group = pool.some(m => m.tournament_round === 'group_stage');
  if (knockout === group) return null;
  return knockout ? 'Knockout rounds' : 'Group stage';
}

/** "Sat, 29 Aug" for a day's heading; "Date TBD" with no date. */
export function formatDayBand(date) {
  if (!date) return 'Date TBD';
  return new Date(`${String(date).slice(0, 10)}T00:00:00`).toLocaleDateString(
    'en-US',
    { weekday: 'short', day: 'numeric', month: 'short' }
  );
}

/**
 * What an empty list says: by what it was narrowed, so the way out is plain.
 * `narrowed` is the other filters' names; missing ones are skipped.
 */
export function emptyListText({ team, ageName, day, narrowed = [] }) {
  if (team) return `No ${team} matches in this tournament yet.`;
  const by = narrowed.filter(Boolean);
  const who = [ageName, ...by].filter(Boolean).join(' ');
  if (day) return `No ${who ? `${who} ` : ''}matches on ${day}.`;
  if (by.length) return `No ${who} matches.`;
  return ageName
    ? `No ${ageName} matches entered yet.`
    : 'No matches entered yet.';
}
