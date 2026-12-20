import { getFormations } from '@/config/formations';
import {
  GROUP_NAMES,
  SLOT_TO_GROUP,
  groupForPosition,
  parsePositions,
  primaryPosition,
} from '@/constants/positions';

/**
 * A starting lineup being picked (SB-2254). An assignment is
 * { player_id, position, jersey_number, display_name }, where `position` is a
 * slot of the formation, such as LCB.
 */

const byId = (roster, id) => roster.find(p => p.id === id);
const nameOf = player =>
  player?.display_name ||
  `${player?.first_name || ''} ${player?.last_name || ''}`.trim();

/** 2: the player's first position is in the group. 1: another one is. 0: none. */
const fit = (player, group) => {
  const codes = parsePositions(player.positions);
  if (!group || !codes.length) return 0;
  if (groupForPosition(primaryPosition(codes)) === group) return 2;
  return codes.some(code => groupForPosition(code) === group) ? 1 : 0;
};

export const slotsOf = (formation, sportType) =>
  getFormations(sportType)[formation]?.positions || [];

export const assignmentFor = (player, position) => ({
  player_id: player.id,
  position,
  jersey_number: player.jersey_number,
  display_name: nameOf(player),
});

/**
 * A shirt number typed in. One the squad has is that player; any other gets a
 * negative id, which useMatchLineup turns into a squad entry on save.
 */
export const assignmentForNumber = (roster, number, position) => {
  const player = roster.find(p => p.jersey_number === number);
  return player
    ? assignmentFor(player, position)
    : {
        player_id: -number,
        position,
        jersey_number: number,
        display_name: `#${number}`,
      };
};

/** Put someone in a slot. They leave the one they had: nobody plays twice. */
export const place = (assignments, next) => [
  ...assignments.filter(
    a => a.position !== next.position && a.player_id !== next.player_id
  ),
  next,
];

export const unplaced = (roster, assignments) => {
  const placed = new Set(assignments.map(a => a.player_id));
  return roster.filter(p => !placed.has(p.id));
};

/**
 * Who can take a slot (SB-288): the players whose positions fit it, the best
 * fit first, or everyone when nobody does, so the picker is never a dead end.
 */
export const playersForSlot = (roster, assignments, slot) => {
  const free = unplaced(
    roster,
    assignments.filter(a => a.position !== slot)
  );
  const group = SLOT_TO_GROUP[slot];
  const fitting = free
    .filter(p => fit(p, group))
    .sort(
      (a, b) =>
        fit(b, group) - fit(a, group) || a.jersey_number - b.jersey_number
    );
  return fitting.length
    ? { label: `${GROUP_NAMES[group]}s`, players: fitting }
    : { label: null, players: free };
};

/** The bench by first position, goalkeepers first (SB-288). */
export const benchGroups = (roster, assignments) => {
  const bench = unplaced(roster, assignments);
  const groupOf = p =>
    groupForPosition(primaryPosition(parsePositions(p.positions)));
  return [
    ...Object.entries(GROUP_NAMES).map(([key, name]) => ({
      key,
      label: `${name}s`,
      players: bench.filter(p => groupOf(p) === key),
    })),
    {
      key: 'NONE',
      label: 'No position set',
      players: bench.filter(p => !groupOf(p)),
    },
  ].filter(group => group.players.length);
};

/** The slots whose player has positions, but none that fits (SB-288). */
export const outOfPositionSlots = (roster, assignments) =>
  assignments
    .filter(a => {
      const player = byId(roster, a.player_id);
      const group = SLOT_TO_GROUP[a.position];
      return (
        group && parsePositions(player?.positions).length && !fit(player, group)
      );
    })
    .map(a => a.position);

/**
 * Fill the open slots from the bench, the best fit first and then the lowest
 * shirt number (SB-288). Someone who does not fit still fills a slot: the
 * pitch marks it.
 */
export const autoFill = (slots, roster, assignments) => {
  const filled = [...assignments];
  let pool = unplaced(roster, assignments);
  for (const { position } of slots) {
    if (!pool.length) break;
    if (filled.some(a => a.position === position)) continue;
    const group = SLOT_TO_GROUP[position];
    const [best] = [...pool].sort(
      (a, b) =>
        fit(b, group) - fit(a, group) ||
        (a.jersey_number || 999) - (b.jersey_number || 999)
    );
    filled.push(assignmentFor(best, position));
    pool = pool.filter(p => p !== best);
  }
  return filled;
};

/** A saved lineup, with the names and numbers the squad has. */
export const assignmentsFrom = (lineup, roster) =>
  (lineup?.positions || []).map(p => {
    const player = byId(roster, p.player_id);
    return {
      player_id: p.player_id,
      position: p.position,
      jersey_number: p.jersey_number || player?.jersey_number,
      display_name: p.display_name || nameOf(player),
    };
  });

/** Is this anything but what was saved? */
export const lineupChanged = (saved, formation, assignments) => {
  if (!saved) return assignments.length > 0;
  const before = saved.positions || [];
  return (
    formation !== saved.formation_name ||
    assignments.length !== before.length ||
    assignments.some(
      a =>
        before.find(p => p.position === a.position)?.player_id !== a.player_id
    )
  );
};
