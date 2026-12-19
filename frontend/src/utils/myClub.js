/**
 * My Club's rules (SB-2222), kept apart from the components: which team and
 * age group to open, how a squad is grouped, what the header says about form
 * and the next match. Pure functions.
 */
import { FORMATIONS, FUTSAL_FORMATIONS } from '@/config/formations';
import { groupForPosition, parsePositions } from '@/constants/positions';

const largest = (items, size) =>
  items.reduce(
    (best, item) => (size(item) > (best ? size(best) : 0) ? item : best),
    null
  );

const squadSize = team =>
  team.age_groups.reduce((sum, a) => sum + a.squad_size, 0);

/**
 * The team and age group to show. `asked` is the address, `own` the viewer's
 * own teams (`[{ team_id, age_group_id }]`), newest first. What the address
 * names wins, then the viewer's own team, then wherever there is a squad to
 * see, then the first in league order.
 */
export function chooseTeam(teams, asked = {}, own = []) {
  if (!teams?.length) return { team: null, ageGroup: null };
  const byId = id => teams.find(t => t.id === id);
  const mine = own.map(o => o.team_id).find(byId);
  const team =
    byId(asked.teamId) || byId(mine) || largest(teams, squadSize) || teams[0];
  const ages = team.age_groups;
  const ownAge = own.find(o => o.team_id === team.id)?.age_group_id;
  const ageGroup =
    ages.find(a => a.id === asked.ageGroupId) ||
    ages.find(a => a.id === ownAge) ||
    largest(ages, a => a.squad_size) ||
    ages[0] ||
    null;
  return { team, ageGroup };
}

const LINES = [
  ['GK', 'Goalkeepers'],
  ['DEF', 'Defenders'],
  ['MID', 'Midfielders'],
  ['FWD', 'Forwards'],
];

/**
 * The squad by line, from each player's first position. Players with no
 * position go last under their own heading, or under no heading when nobody
 * has one.
 */
export function squadByLine(squad) {
  const rows = (squad || []).map(p => ({
    ...p,
    positions: parsePositions(p.positions),
  }));
  const lineOf = p => groupForPosition(p.positions[0]);
  const groups = LINES.map(([key, title]) => ({
    key,
    title,
    players: rows.filter(p => lineOf(p) === key),
  }));
  const rest = rows.filter(p => !lineOf(p));
  const named = groups.filter(g => g.players.length);
  if (rest.length) {
    named.push({
      key: 'other',
      title: named.length ? 'Position not set' : null,
      players: rest,
    });
  }
  return named;
}

const CARD_STATS = [
  ['Apps', 'games_played'],
  ['Starts', 'games_started'],
  ['Goals', 'total_goals'],
  ['Assists', 'total_assists'],
];

/**
 * One player's season for the back of their card, from the team's stats rows;
 * null when there is nothing to say. A number nobody on the team has is not
 * being recorded, so it is null and never 0.
 */
export function cardStats(rows, playerId) {
  const row = (rows || []).find(r => r.player_id === playerId);
  if (!row) return null;
  const stats = CARD_STATS.map(([label, field]) => ({
    label,
    value: rows.some(r => r[field] > 0) ? (row[field] ?? null) : null,
  }));
  return stats.some(s => s.value != null) ? stats : null;
}

/**
 * The usual lineup on a pitch: every position of the formation, with its
 * player from the squad or null. Null when fewer than half are known, because
 * a nearly empty pitch is not a lineup.
 */
export function pitchSlots(lineup, squad) {
  const formation =
    FORMATIONS[lineup?.formation] || FUTSAL_FORMATIONS[lineup?.formation];
  if (!formation) return null;
  const slots = formation.positions.map(slot => {
    const start = lineup.positions.find(p => p.position === slot.position);
    const player = start && squad?.find(p => p.player_id === start.player_id);
    return { ...slot, player: player || null, starts: player && start.starts };
  });
  const known = slots.filter(s => s.player).length;
  return known * 2 >= slots.length ? slots : null;
}

const dayOf = date =>
  [
    date.getFullYear(),
    String(date.getMonth() + 1).padStart(2, '0'),
    String(date.getDate()).padStart(2, '0'),
  ].join('-');

const order = (a, b) =>
  a.match_date.localeCompare(b.match_date) ||
  (a.scheduled_kickoff || '').localeCompare(b.scheduled_kickoff || '');

const side = (match, teamId) => {
  const home = match.home_team_id === teamId;
  const [us, them] = home ? ['home', 'away'] : ['away', 'home'];
  return {
    home,
    opponent: {
      name: match[`${them}_team_name`],
      logoUrl: match[`${them}_team_club`]?.logo_url || null,
    },
    own: match[`${us}_score`],
    other: match[`${them}_score`],
  };
};

/** The match being played, else the next one still to play; null if neither. */
export function nextMatch(matches, teamId, now = new Date()) {
  const today = dayOf(now);
  const sorted = [...(matches || [])].sort(order);
  const match =
    sorted.find(m => m.match_status === 'live') ||
    sorted.find(m => m.match_status === 'scheduled' && m.match_date >= today);
  if (!match) return null;
  const { home, opponent } = side(match, teamId);
  return {
    id: match.id,
    live: match.match_status === 'live',
    date: match.match_date,
    kickoff: match.scheduled_kickoff || null,
    tournament: match.tournament_id != null,
    home,
    opponent,
    match,
  };
}

/**
 * The last five results, oldest first (`formStrip.js`). Counted as Fixtures
 * counts them: completed matches with a score, and level after play is a draw
 * even when it went to penalties.
 */
export function lastFive(matches, teamId) {
  return [...(matches || [])]
    .filter(
      m =>
        m.match_status === 'completed' &&
        m.home_score != null &&
        m.away_score != null
    )
    .sort(order)
    .slice(-5)
    .map(m => {
      const { opponent, own, other } = side(m, teamId);
      return {
        id: m.id,
        result: own > other ? 'W' : own < other ? 'L' : 'D',
        score: `${own}-${other}`,
        opponent,
        date: m.match_date,
      };
    });
}

/** "Next match, today" / "tomorrow" / "in 3 days"; plain beyond two weeks. */
export function nextMatchLabel(next, now = new Date()) {
  if (next.live) return 'Live now';
  const at = iso => {
    const [y, m, d] = iso.split('-').map(Number);
    return Date.UTC(y, m - 1, d);
  };
  const days = Math.round((at(next.date) - at(dayOf(now))) / 86400000);
  if (days === 0) return 'Next match, today';
  if (days === 1) return 'Next match, tomorrow';
  return days <= 14 ? `Next match, in ${days} days` : 'Next match';
}
