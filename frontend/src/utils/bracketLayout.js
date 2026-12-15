/**
 * Where each knockout match sits in a bracket, and the bracket share card
 * built from it (SB-2088). Pure: the bracket view (TournamentBracket.vue)
 * and the card (ig/IgBracket.vue) place matches with the same code, so the
 * card never disagrees with the page.
 */

import { BRACKET_ROUND_ORDER } from './tournamentRounds';

// Slots per round of a full 32-team bracket.
const SLOTS = {
  round_of_32: 16,
  round_of_16: 8,
  quarterfinal: 4,
  semifinal: 2,
  final: 1,
};

// Plural where a round has several matches.
export const BRACKET_COLUMN_HEADINGS = {
  round_of_32: 'Round of 32',
  round_of_16: 'Round of 16',
  quarterfinal: 'Quarter-finals',
  semifinal: 'Semi-finals',
  final: 'Final',
};

// `tournament_round_order` is the explicit bracket-position field (0-based,
// top of bracket = 0). When present, the match goes at that slot directly.
// When absent, the match is placed via the per-round fallback chain below:
//   R32: id-order
//   R16 / QF / SF / Final: feeder-derived (pair (2k, 2k+1) → slot k), then id-order
//
// The mlssoccer.com canonical layout doesn't always match the order matches
// were inserted into the DB, so id-order alone produces misaligned
// brackets — tournament_round_order is the proper fix.

// Explicit tournament_round_order wins; collisions and unordered matches
// drop into `unresolved` for the caller's secondary placement strategy.
function placeWithExplicitOrder(matches, slotCount) {
  const placed = Array.from({ length: slotCount }, () => null);
  const unresolved = [];
  for (const m of matches) {
    const slot = m.tournament_round_order;
    if (slot == null || slot < 0 || slot >= slotCount || placed[slot] != null) {
      unresolved.push(m);
      continue;
    }
    placed[slot] = m;
  }
  return { placed, unresolved };
}

// Drop unresolved matches into remaining empty slots in id order.
function fillRemainingByIdOrder(placed, unresolved, slotCount) {
  const remaining = [...unresolved].sort((a, b) => a.id - b.id);
  let cursor = 0;
  for (const m of remaining) {
    while (cursor < slotCount && placed[cursor] != null) cursor++;
    if (cursor >= slotCount) break;
    placed[cursor] = m;
  }
  return placed;
}

// ── Feeder-derived placement ──────────────────────────────────────────────
// In a single-elimination bracket, the pair (2k, 2k+1) of feeder slots feeds
// into slot k of the next round. So if team A advanced from R32 slot 4 and
// team B from R32 slot 5, the R16 match they meet in goes at R16 slot 2.
// Matches whose teams aren't in the feeder round (placeholders, off-bracket
// teams) fall back to id-order placement in whatever slots remain.

function buildFeederSlotByTeam(feederCells) {
  const map = new Map();
  feederCells.forEach((m, slot) => {
    if (!m) return;
    const homeId = m.home_team?.id;
    const awayId = m.away_team?.id;
    if (homeId != null) map.set(homeId, slot);
    if (awayId != null) map.set(awayId, slot);
  });
  return map;
}

function placeByFeeder(matches, feederCells, slotCount) {
  const { placed, unresolved } = placeWithExplicitOrder(matches, slotCount);
  const feederSlotByTeam = buildFeederSlotByTeam(feederCells);
  const stillUnresolved = [];
  for (const m of unresolved) {
    const feederSlots = [];
    const homeSlot = feederSlotByTeam.get(m.home_team?.id);
    const awaySlot = feederSlotByTeam.get(m.away_team?.id);
    if (homeSlot != null) feederSlots.push(homeSlot);
    if (awaySlot != null) feederSlots.push(awaySlot);
    if (feederSlots.length === 0) {
      stillUnresolved.push(m);
      continue;
    }
    const targetSlot = Math.floor(Math.min(...feederSlots) / 2);
    if (
      targetSlot < 0 ||
      targetSlot >= slotCount ||
      placed[targetSlot] != null
    ) {
      stillUnresolved.push(m);
      continue;
    }
    placed[targetSlot] = m;
  }
  return fillRemainingByIdOrder(placed, stillUnresolved, slotCount);
}

/**
 * Every bracket round's slots, R32 → Final, a match or null per slot:
 * `{ round_of_32: [16], round_of_16: [8], quarterfinal: [4], semifinal: [2],
 * final: [1] }`. Matches outside those rounds are ignored.
 */
export function placeBracket(matches) {
  const list = matches || [];
  const inRound = key => list.filter(m => m.tournament_round === key);
  const cells = {};
  // The first round has no feeder: an empty one leaves explicit order,
  // then id order, which is all R32 ever had.
  let feeder = [];
  for (const key of BRACKET_ROUND_ORDER) {
    cells[key] = placeByFeeder(inRound(key), feeder, SLOTS[key]);
    feeder = cells[key];
  }
  return cells;
}

/** Whether `side` won: a completed match, on goals or a shootout. */
export function isBracketWinner(match, side) {
  if (!match || match.match_status !== 'completed') return false;
  const h = match.home_score;
  const a = match.away_score;
  if (h == null || a == null) return false;
  if (h === a) {
    const hp = match.home_penalty_score;
    const ap = match.away_penalty_score;
    if (hp == null || ap == null) return false;
    return side === 'home' ? hp > ap : ap > hp;
  }
  return side === 'home' ? h > a : a > h;
}

/**
 * One side's score as the bracket shows it: "2", "1 (4)" after a shootout,
 * or "TBD" before a result.
 */
export function bracketScore(match, side) {
  // A not-yet-played match can carry a stored 0:0 (create defaults scores to 0,
  // and there is no write path to null them again). Only surface a score once the
  // match is actually under way or has a result — otherwise it reads as a played
  // 0:0 draw. A forfeit carries a real result (e.g. 3:0), so it counts too; this
  // mirrors the backend, which treats ('completed', 'forfeit') as result-bearing.
  if (!['completed', 'in_progress', 'forfeit'].includes(match.match_status))
    return 'TBD';
  if (match.home_score == null || match.away_score == null) return 'TBD';
  const base = side === 'home' ? match.home_score : match.away_score;
  if (match.home_penalty_score != null && match.away_penalty_score != null) {
    const pk =
      side === 'home' ? match.home_penalty_score : match.away_penalty_score;
    return `${base} (${pk})`;
  }
  return String(base);
}

/** "Dec 8" from "2026-12-08". */
export function bracketDate(d) {
  if (!d) return '';
  return new Date(String(d).slice(0, 10) + 'T00:00:00').toLocaleDateString(
    'en-US',
    { month: 'short', day: 'numeric' }
  );
}

// The card holds at most this many rounds; a 32-team bracket starts at the
// Round of 16 on it (the page still shows all five).
export const CARD_MAX_ROUNDS = 4;

const cardStatus = m => {
  if (m.match_status === 'completed' || m.match_status === 'forfeit')
    return 'final';
  if (['live', 'in_progress'].includes(m.match_status)) return 'live';
  if (m.match_status === 'cancelled') return 'cancelled';
  return 'upcoming';
};

const cardSide = (m, side) => {
  const team = m[`${side}_team`];
  const played = cardStatus(m) !== 'upcoming';
  const score = bracketScore(m, side);
  return {
    name: team?.name || 'TBD',
    logoUrl: team?.club?.logo_url || null,
    // A score only once there is one: "TBD" would repeat on every row.
    score: played && score !== 'TBD' ? score : null,
    winner: isBracketWinner(m, side),
  };
};

const cardCell = m =>
  m
    ? {
        id: m.id,
        status: cardStatus(m),
        date: bracketDate(m.match_date),
        home: cardSide(m, 'home'),
        away: cardSide(m, 'away'),
      }
    : null;

/**
 * "GA Cup Qualifier Bracket C" → { eyebrow: "GA Cup Qualifier", title:
 * "Bracket C" }. A group with no "Bracket X" at its end is all title.
 */
export function splitBracketGroup(group) {
  const text = String(group || '').trim();
  const m = text.match(/^(.*?)[\s·-]*\b(bracket\s+\S+)$/i);
  if (!m || !m[1]) return { eyebrow: null, title: text || null };
  return { eyebrow: m[1].trim(), title: m[2] };
}

/**
 * The bracket share card (SB-2088): `{ tournamentName, ageGroup, eyebrow,
 * title, rounds: [{ key, label, date, cells: [cell | null] }], champion,
 * phase }`, or null for a bracket with no matches.
 *
 * Rounds run from the first one with a match to the final, at most
 * CARD_MAX_ROUNDS of them. A null cell is a match not drawn yet (TBD).
 * A round's `date` is set when all its drawn matches share one day, so the
 * header carries it and the rows keep their width for names.
 * `phase` is 'preview' before any result, 'live' while it is being played,
 * 'complete' once the final has a winner.
 */
export function bracketCard(matches, meta = {}) {
  const cells = placeBracket(matches);
  const keys = BRACKET_ROUND_ORDER.filter(k => SLOTS[k]);
  const first = keys.findIndex(k => cells[k].some(m => m != null));
  if (first === -1) return null;
  const shown = keys.slice(Math.max(first, keys.length - CARD_MAX_ROUNDS));
  const rounds = shown.map(key => {
    const roundCells = cells[key].map(cardCell);
    const dates = new Set(roundCells.filter(Boolean).map(c => c.date));
    return {
      key,
      label: BRACKET_COLUMN_HEADINGS[key],
      date: dates.size === 1 ? [...dates][0] || null : null,
      cells: roundCells,
    };
  });
  const final = cells.final[0];
  const champion = final
    ? isBracketWinner(final, 'home')
      ? final.home_team?.name
      : isBracketWinner(final, 'away')
        ? final.away_team?.name
        : null
    : null;
  const all = rounds.flatMap(r => r.cells).filter(Boolean);
  const anyResult = all.some(c => c.status !== 'upcoming');
  const age = meta.ageGroup;
  return {
    tournamentName: meta.tournamentName || null,
    ageGroup: age && age !== 'Unknown' ? age : null,
    ...splitBracketGroup(meta.group),
    rounds,
    champion: champion || null,
    phase: champion ? 'complete' : anyResult ? 'live' : 'preview',
  };
}
