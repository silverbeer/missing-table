/**
 * Who is on the pitch right now, by position (SB-1228, web: SB-2119).
 *
 * Mirrors OnPitch.kt in missing-table-android; change one and change the
 * other. onPitch.spec.js ports OnPitchTest.kt case for case.
 *
 * The saved lineup is the starting XI and is never rewritten mid-match;
 * substitutions and position changes are events. The current XI is the
 * starting XI with each change applied oldest-first: an incoming player takes
 * the slot of the player they replaced, and a player moving into an occupied
 * slot swaps with whoever is there (SB-1352). Rolling subs (off, then back on
 * later) fall out of the same rule. A sent-off player leaves his slot empty
 * for the rest of the match (SB-2117): the team plays a man down.
 *
 * A pitch is a plain object, position code -> player id, in slot order.
 * Changes are `{ kind: 'sub' | 'move' | 'sentOff', ... }`; build them with
 * Sub, Move and SentOff.
 */

export const Sub = (outId, inId) => ({
  kind: 'sub',
  outId: outId ?? null,
  inId: inId ?? null,
});

/** `playerId` moves to `position`, swapping with its occupant (SB-1352). */
export const Move = (playerId, position) => ({
  kind: 'move',
  playerId: playerId ?? null,
  position: position ?? null,
});

/**
 * `playerId` is sent off (SB-2117): a red, or a second yellow. His slot
 * stays empty, and he can't come back on or be replaced. Repeats (a 2nd
 * yellow and the red it brings) are one sending-off.
 */
export const SentOff = playerId => ({
  kind: 'sentOff',
  playerId: playerId ?? null,
});

/** The parts of a match event changesOf reads. */
export const Event = (
  type,
  { playerId = null, playerOutId = null, position = null } = {}
) => ({ type, playerId, playerOutId, position });

const slotOf = (slots, id) =>
  Object.keys(slots).find(code => slots[code] === id);

/**
 * Apply `changes` (oldest first) to `starting` (position code -> player id).
 * A change naming a player who isn't on the pitch (bad data, or one recorded
 * before the lineup was) is ignored rather than guessed at — as is any sub
 * naming a player already sent off.
 */
export const current = (starting, changes) => replay(starting, changes).slots;

/**
 * current(), plus the slots left empty by a sending-off (position code ->
 * the player sent off from it). A teammate moving into the empty slot moves
 * the gap to where he came from. `gaps` are slots already empty at the start
 * (same shape as `vacated`), for staging on a pitch that is a player short.
 */
export function replay(starting, changes, gaps = {}) {
  const slots = { ...starting };
  const vacated = { ...gaps };
  const gone = new Set();
  for (const change of changes || []) {
    if (change.kind === 'sub') {
      const out = change.outId;
      const inn = change.inId;
      if (out == null || inn == null) continue;
      if (gone.has(out) || gone.has(inn)) continue;
      const position = slotOf(slots, out);
      if (position === undefined) continue;
      slots[position] = inn;
    } else if (change.kind === 'move') {
      const id = change.playerId;
      const to = change.position;
      if (id == null || to == null) continue;
      const from = slotOf(slots, id);
      if (from === undefined || from === to) continue;
      const other = slots[to];
      slots[to] = id;
      if (other !== undefined) {
        slots[from] = other;
      } else {
        delete slots[from];
        if (to in vacated) {
          vacated[from] = vacated[to];
          delete vacated[to];
        }
      }
    } else if (change.kind === 'sentOff') {
      const id = change.playerId;
      if (id == null || gone.has(id)) continue;
      gone.add(id);
      const position = slotOf(slots, id);
      if (position === undefined) continue;
      delete slots[position];
      vacated[position] = id;
    }
  }
  return { slots, vacated };
}

/** Everyone `changes` sent off (SB-2117), on the pitch at the time or not. */
export const sentOff = changes =>
  new Set(
    (changes || [])
      .filter(c => c.kind === 'sentOff' && c.playerId != null)
      .map(c => c.playerId)
  );

/**
 * One team's match events (oldest first) as pitch changes (SB-2117): subs
 * and position changes as recorded, a red card or a player's second yellow
 * as SentOff. Cards for an unrostered player (no id) don't touch the pitch.
 * Other event types are skipped.
 */
export function changesOf(events) {
  const yellows = new Map();
  const changes = [];
  for (const e of events || []) {
    if (e.type === 'substitution') {
      changes.push(Sub(e.playerOutId, e.playerId));
    } else if (e.type === 'position_change') {
      changes.push(Move(e.playerId, e.position));
    } else if (e.type === 'red_card') {
      if (e.playerId != null) changes.push(SentOff(e.playerId));
    } else if (e.type === 'yellow_card') {
      if (e.playerId == null) continue;
      const n = (yellows.get(e.playerId) || 0) + 1;
      yellows.set(e.playerId, n);
      if (n >= 2) changes.push(SentOff(e.playerId));
    }
  }
  return changes;
}

/**
 * Whether a yellow for `playerId` now would be his second, given his team's
 * `events` so far — i.e. whether it sends him off (SB-2117).
 */
export const isSecondYellow = (events, playerId) =>
  playerId != null &&
  (events || []).filter(
    e => e.type === 'yellow_card' && e.playerId === playerId
  ).length === 1;

/**
 * Stage `inId` coming on at `position`, on top of the changes already staged
 * in sub mode. If whoever is at `position` came on in a staged sub, that sub
 * is re-picked instead — and picking the player it replaced cancels it.
 */
export function stageSub(staged, pitch, position, inId) {
  const here = current(pitch, staged)[position];
  if (here === undefined) return staged;
  const idx = stagedSubOf(staged, here);
  if (idx < 0) return [...staged, Sub(here, inId)];
  const outId = staged[idx].outId;
  return replaceIncoming(staged, idx, inId === outId ? null : inId);
}

/** Drop the staged sub that brought on whoever is at `position`. */
export function unstageSub(staged, pitch, position) {
  const here = current(pitch, staged)[position];
  if (here === undefined) return staged;
  const idx = stagedSubOf(staged, here);
  return idx < 0 ? staged : replaceIncoming(staged, idx, null);
}

/** The staged sub that brought `playerId` on, or null. */
export function stagedSubFor(staged, playerId) {
  const idx = stagedSubOf(staged, playerId);
  return idx >= 0 ? staged[idx] : null;
}

/** Stage the players at `a` and `b` swapping positions. */
export function stageSwap(staged, pitch, a, b) {
  const id = current(pitch, staged)[a];
  if (id === undefined) return staged;
  return [...staged, Move(id, b)];
}

/**
 * The player `inId` came on for stays on after all, at `to`; whoever is at
 * `to` goes off instead (SB-2201). Gabe on at RCB for Lucas, then Lucas to
 * RWB: Declan (RWB) is the one replaced. One sub and the moves around it, so
 * Lucas is never recorded as going off. Nothing changes when `to` is empty
 * (the team would gain a player) or when the replaced player is already back
 * on elsewhere.
 */
export function keepOn(staged, pitch, inId, to) {
  const shown = current(pitch, staged);
  const kept = stagedSubFor(staged, inId)?.outId;
  const leaving = shown[to];
  if (kept == null || leaving === undefined || leaving === inId) return staged;
  if (Object.values(shown).includes(kept)) return staged;
  return stageTarget(pitch, staged, { ...shown, [to]: kept });
}

/**
 * The staged changes that turn `pitch` into `target`: one sub per player who
 * ends up on and was not before, then the moves. Pairs already staged are
 * kept when they still hold.
 */
function stageTarget(pitch, staged, target) {
  const before = new Set(Object.values(pitch));
  const after = new Set(Object.values(target));
  const outs = new Set([...before].filter(id => !after.has(id)));
  const ins = new Set([...after].filter(id => !before.has(id)));
  const subs = [];
  const pair = (outId, inId) => {
    subs.push(Sub(outId, inId));
    outs.delete(outId);
    ins.delete(inId);
  };
  for (const c of staged) {
    if (c.kind === 'sub' && outs.has(c.outId) && ins.has(c.inId)) {
      pair(c.outId, c.inId);
    }
  }
  for (const inId of [...ins]) pair([...outs][0], inId);
  const afterSubs = current(pitch, subs);
  const moves = Object.entries(target)
    .filter(([pos, id]) => afterSubs[pos] !== id)
    .map(([pos, id]) => Move(id, pos));
  return [...subs, ...moves];
}

/**
 * What sub mode actually posts: the staged subs in order, then one move per
 * player who ends up somewhere other than the subs alone would put them.
 * Swapping two players and back again nets to nothing.
 *
 * Each move puts its player in their final slot and only ever displaces
 * someone not yet in theirs, so replaying them in any order lands on the
 * same XI as the staged sequence.
 */
export function net(pitch, staged) {
  const subs = staged.filter(c => c.kind === 'sub');
  const afterSubs = new Map(
    Object.entries(current(pitch, subs)).map(([pos, id]) => [id, pos])
  );
  const moves = Object.entries(current(pitch, staged))
    .filter(([pos, id]) => afterSubs.get(id) !== pos)
    .map(([pos, id]) => Move(id, pos));
  return [...subs, ...moves];
}

/**
 * Who can be credited with the assist (SB-1432): the players on `pitch`
 * other than the scorer, in `roster` order. Only someone on the field can
 * have assisted. With no lineup saved (`pitch` null) it is the whole roster
 * minus the scorer, as before.
 */
export function assistCandidates(roster, id, pitch, scorerId) {
  const onPitch = pitch ? new Set(Object.values(pitch)) : null;
  return (roster || []).filter(
    p => id(p) !== scorerId && (onPitch === null || onPitch.has(id(p)))
  );
}

function stagedSubOf(staged, playerId) {
  for (let i = staged.length - 1; i >= 0; i--) {
    if (staged[i].kind === 'sub' && staged[i].inId === playerId) return i;
  }
  return -1;
}

/**
 * Swap the incoming player of the staged sub at `idx` for `newIn` (null
 * drops the sub), carrying any later staged moves of that player across.
 */
function replaceIncoming(staged, idx, newIn) {
  const sub = staged[idx];
  const heir = newIn ?? sub.outId;
  const next = [];
  staged.forEach((c, i) => {
    if (i === idx) {
      if (newIn != null) next.push(Sub(sub.outId, newIn));
    } else if (i > idx && c.kind === 'move' && c.playerId === sub.inId) {
      next.push(Move(heir, c.position));
    } else {
      next.push(c);
    }
  });
  return next;
}

// ── Web only: from the live API's shapes to the above ──

const PITCH_TYPES = new Set([
  'substitution',
  'position_change',
  'yellow_card',
  'red_card',
]);
const CARD_TYPES = new Set(['yellow_card', 'red_card']);

/** An API match event as the Event changesOf reads. */
export const toPitchEvent = e =>
  Event(e.event_type, {
    playerId: e.player_id ?? null,
    playerOutId: e.player_out_id ?? null,
    position: e.position ?? null,
  });

/**
 * `teamId`'s pitch-relevant API events, oldest first, as OptimisticLive.kt's
 * pitchTimeline builds them: the full pitch list (GET /live `pitch_events`)
 * when the backend sent one, with any cards from the capped recent list
 * (newest first) merged in; the recent list alone otherwise (SB-1370).
 */
export function pitchTimeline(pitchEvents, recentEvents, teamId) {
  const recent = (recentEvents || []).filter(e => e && !e.is_deleted);
  let timeline;
  if (!Array.isArray(pitchEvents)) {
    timeline = recent.filter(e => PITCH_TYPES.has(e.event_type)).reverse();
  } else {
    const have = new Set(pitchEvents.map(e => e.id));
    const cards = recent.filter(
      e => CARD_TYPES.has(e.event_type) && !have.has(e.id)
    );
    timeline = [...pitchEvents, ...cards]
      .filter(e => !e.is_deleted)
      .sort((a, b) => a.id - b.id);
  }
  return timeline.filter(e => e.team_id === teamId);
}

/**
 * A saved lineup (`{ formation_name, positions: [{ position, player_id }] }`)
 * as a starting pitch, in the formation's slot order — the order Android
 * saves in, and so the order net() lists its moves. Positions the formation
 * doesn't know keep their saved order, after it. Null with no lineup.
 */
export function startingPitch(lineup, formationPositions = []) {
  const positions = (lineup?.positions || []).filter(
    p => p?.position && p.player_id != null && p.player_id > 0
  );
  if (positions.length === 0) return null;
  const order = formationPositions.map(p => p.position);
  const rank = code => {
    const i = order.indexOf(code);
    return i < 0 ? order.length : i;
  };
  const sorted = positions
    .map((p, i) => ({ p, i }))
    .sort((a, b) => rank(a.p.position) - rank(b.p.position) || a.i - b.i);
  const pitch = {};
  for (const { p } of sorted) pitch[p.position] = p.player_id;
  return pitch;
}
