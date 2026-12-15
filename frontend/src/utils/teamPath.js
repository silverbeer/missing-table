/**
 * The Team's Path share card (SB-1918): one team's road through a knockout
 * tournament — its group, then each knockout round to the final. Built from
 * the team's own matches only, because for most tournaments (the GA Cup) MT
 * holds the matches of the teams it follows, not the whole bracket.
 * Pure functions; the share modal fetches, the card draws.
 */
import { festKickoff } from './festCard';
import { fieldOf, opponentInitials, teamResult } from './festSchedule';
import { BRACKET_ROUND_ORDER, roundLabel } from './tournamentRounds';

const sideOf = (m, teamId) =>
  m?.home_team?.id === teamId
    ? 'home'
    : m?.away_team?.id === teamId
      ? 'away'
      : null;

const kickoffTime = m => {
  const t = Date.parse(m?.scheduled_kickoff || '');
  if (!Number.isNaN(t)) return t;
  const d = Date.parse(`${m?.match_date || ''}T12:00:00Z`);
  return Number.isNaN(d) ? Infinity : d;
};

const isGroupGame = m =>
  m?.tournament_round === 'group_stage' ||
  (!m?.tournament_round && !!m?.tournament_group);

/** Short round names for the ladder's left column. */
const RUNG_LABELS = {
  round_of_32: 'R32',
  round_of_16: 'R16',
  quarterfinal: 'QF',
  semifinal: 'SF',
  third_place: '3RD',
  final: 'FINAL',
};

/** How far a team got, for the banner. */
const REACHED = {
  round_of_32: 'ROUND OF 32',
  round_of_16: 'ROUND OF 16',
  quarterfinal: 'QUARTER-FINALS',
  semifinal: 'SEMI-FINALS',
  final: 'FINAL',
};

const opponentOf = (m, teamId) => {
  const home = sideOf(m, teamId) === 'home';
  const team = home ? m.away_team : m.home_team;
  const club = home ? m.away_team_club : m.home_team_club;
  return {
    name: team?.name || 'TBD',
    logoUrl: club?.logo_url || null,
    initials: opponentInitials(team?.name),
    vs: home ? 'VS' : '@',
  };
};

/** The group block: its name, the W-D-L record, each game. Null if none. */
export function groupBlock(matches, teamId) {
  const games = (matches || [])
    .filter(m => sideOf(m, teamId) && isGroupGame(m))
    .sort((a, b) => kickoffTime(a) - kickoffTime(b));
  if (!games.length) return null;
  const record = { w: 0, d: 0, l: 0 };
  const rows = games.map(m => {
    const result = teamResult(m, teamId);
    if (result && !result.live) record[result.letter.toLowerCase()] += 1;
    const opp = opponentOf(m, teamId);
    return {
      id: m.id,
      vs: opp.vs,
      opponent: opp,
      result: result && !result.live ? result : null,
    };
  });
  return {
    name: games.find(m => m.tournament_group)?.tournament_group || 'Group',
    record: `${record.w}-${record.d}-${record.l}`,
    games: rows,
  };
}

/**
 * One rung per bracket round, from the team's first knockout round to the
 * final. A third-place match, when the team played one, sits before the
 * final. Each rung: `state` is 'won' | 'lost' | 'live' | 'next' |
 * 'upcoming' | 'future' (not reached yet, still possible) | 'dead' (after
 * the team went out).
 */
export function ladder(matches, teamId, tournamentLocation = null) {
  const ko = (matches || []).filter(
    m =>
      sideOf(m, teamId) &&
      (BRACKET_ROUND_ORDER.includes(m.tournament_round) ||
        m.tournament_round === 'third_place')
  );
  if (!ko.length) return [];
  const byRound = new Map();
  for (const m of ko.sort((a, b) => kickoffTime(a) - kickoffTime(b))) {
    if (!byRound.has(m.tournament_round)) byRound.set(m.tournament_round, m);
  }
  const first = Math.min(
    ...ko
      .map(m => BRACKET_ROUND_ORDER.indexOf(m.tournament_round))
      .filter(i => i >= 0)
  );
  const keys = BRACKET_ROUND_ORDER.slice(Number.isFinite(first) ? first : 0);
  if (byRound.has('third_place')) {
    keys.splice(keys.indexOf('final'), 0, 'third_place');
  }

  let out = false;
  let nextMarked = false;
  return keys.map(key => {
    const m = byRound.get(key);
    const base = {
      key,
      label: RUNG_LABELS[key],
      longLabel: roundLabel(key),
    };
    if (!m) {
      return { ...base, state: out ? 'dead' : 'future', opponent: null };
    }
    const k = festKickoff({ ...m, tournament_location: tournamentLocation });
    const result = teamResult(m, teamId);
    let state;
    if (result?.live) state = 'live';
    else if (result) state = result.letter === 'L' ? 'lost' : 'won';
    else if (!nextMarked) {
      state = 'next';
      nextMarked = true;
    } else state = 'upcoming';
    // A third-place game is played after going out; the final after it is dead.
    if (state === 'lost' && key !== 'third_place') out = true;
    if (key === 'third_place') out = true;
    return {
      ...base,
      state,
      matchId: m.id,
      opponent: opponentOf(m, teamId),
      result,
      day: k.day,
      date: k.date,
      time: k.time,
      field: fieldOf(m.location),
    };
  });
}

/** The knockout bracket's name ("Championship Playoff"), if it has one. */
export function bracketName(matches, teamId) {
  const m = (matches || []).find(
    x =>
      sideOf(x, teamId) &&
      BRACKET_ROUND_ORDER.includes(x.tournament_round) &&
      x.tournament_group
  );
  return m?.tournament_group || null;
}

/**
 * Where the run stands: { outcome, banner }. outcome is 'champion' |
 * 'runner_up' | 'third' | 'out' | 'alive' | 'group'.
 */
export function pathOutcome(rungs, group) {
  const played = rungs.filter(r => r.state === 'won' || r.state === 'lost');
  const final = rungs.find(r => r.key === 'final');
  const third = rungs.find(r => r.key === 'third_place');
  if (final?.state === 'won')
    return { outcome: 'champion', banner: 'CHAMPIONS' };
  if (final?.state === 'lost')
    return { outcome: 'runner_up', banner: 'RUNNERS-UP' };
  if (third?.state === 'won')
    return { outcome: 'third', banner: 'THIRD PLACE' };
  const lost = played.find(r => r.state === 'lost' && r.key !== 'third_place');
  if (lost) {
    return { outcome: 'out', banner: `OUT IN THE ${REACHED[lost.key]}` };
  }
  const ahead = rungs.find(r =>
    ['next', 'live', 'upcoming', 'future'].includes(r.state)
  );
  if (ahead && rungs.length) {
    const reached = REACHED[ahead.key] || roundLabel(ahead.key)?.toUpperCase();
    return {
      outcome: 'alive',
      banner: ahead.key === 'final' ? 'INTO THE FINAL' : `INTO THE ${reached}`,
    };
  }
  return {
    outcome: 'group',
    banner: group ? `GROUP STAGE · ${group.record}` : 'GROUP STAGE',
  };
}

const EYEBROWS = {
  champion: 'CHAMPIONS',
  runner_up: 'RUNNERS-UP',
  third: 'THIRD PLACE',
  out: 'KNOCKED OUT',
  alive: 'STILL ALIVE',
  group: 'GROUP STAGE',
};

/** Everything the card draws, from the team's matches in the tournament. */
export function teamPath(matches, teamId, tournamentLocation = null) {
  const group = groupBlock(matches, teamId);
  const rungs = ladder(matches, teamId, tournamentLocation);
  const { outcome, banner } = pathOutcome(rungs, group);
  return {
    group,
    rungs,
    bracket: bracketName(matches, teamId),
    outcome,
    banner,
    eyebrow: EYEBROWS[outcome],
  };
}
