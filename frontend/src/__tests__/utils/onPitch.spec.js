/**
 * Who is on the pitch (SB-2119): a case-for-case port of OnPitchTest.kt in
 * missing-table-android, same names and data, so the two suites prove the
 * same behaviour. Change one and change the other. Web-only helpers
 * (pitchTimeline, startingPitch) are tested at the end.
 */
import { describe, it, expect } from 'vitest';
import {
  Event,
  Move,
  SentOff,
  Sub,
  assistCandidates,
  changesOf,
  current,
  isSecondYellow,
  keepOn,
  net,
  pitchTimeline,
  replay,
  sentOff,
  stageSub,
  stageSwap,
  startingPitch,
  unstageSub,
} from '@/utils/onPitch';
import { FORMATIONS } from '@/config/formations';

const xi = { GK: 1, LB: 2, ST: 9 };

describe('OnPitch', () => {
  it('no subs is the starting XI', () => {
    expect(current(xi, [])).toEqual(xi);
  });

  it('a sub takes the outgoing player slot', () => {
    const now = current(xi, [Sub(9, 14)]);
    expect(now).toEqual({ GK: 1, LB: 2, ST: 14 });
  });

  it('chained subs on the same slot apply in order', () => {
    const now = current(xi, [Sub(9, 14), Sub(14, 15)]);
    expect(now.ST).toBe(15);
  });

  it('a rolling sub can come back on in another slot', () => {
    const now = current(xi, [Sub(9, 14), Sub(2, 9)]);
    expect(now).toEqual({ GK: 1, LB: 9, ST: 14 });
  });

  it('a sub for a player not on the pitch is ignored', () => {
    expect(current(xi, [Sub(77, 14)])).toEqual(xi);
    expect(current(xi, [Sub(null, 14)])).toEqual(xi);
  });

  it('a move into an occupied slot swaps the two players', () => {
    const now = current(xi, [Move(2, 'ST')]);
    expect(now).toEqual({ GK: 1, LB: 9, ST: 2 });
  });

  it('a move for a player not on the pitch is ignored', () => {
    expect(current(xi, [Move(77, 'ST')])).toEqual(xi);
    expect(current(xi, [Move(2, null)])).toEqual(xi);
  });

  // The match that prompted SB-1352: Sebby on for Jack (ST), Josh RW -> ST.
  const sebby = 20;
  const front = { GK: 1, RW: 7, ST: 9 }; // Josh 7, Jack 9

  it('sub then reshuffle replays to the real XI', () => {
    const events = [Sub(9, sebby), Move(7, 'ST'), Move(sebby, 'RW')];
    expect(current(front, events)).toEqual({ GK: 1, RW: sebby, ST: 7 });
  });

  it('staging a sub and a swap nets to one sub and two moves', () => {
    let staged = stageSub([], front, 'ST', sebby);
    staged = stageSwap(staged, front, 'ST', 'RW');
    const n = net(front, staged);
    expect(n[0]).toEqual(Sub(9, sebby));
    expect(n.slice(1)).toHaveLength(2);
    expect(n.slice(1)).toEqual(
      expect.arrayContaining([Move(sebby, 'RW'), Move(7, 'ST')])
    );
    expect(current(front, n)).toEqual(current(front, staged));
  });

  it('swap staged before the sub nets the same', () => {
    let staged = stageSwap([], front, 'ST', 'RW'); // Jack RW, Josh ST
    staged = stageSub(staged, front, 'RW', sebby); // Sebby on for Jack
    const n = net(front, staged);
    expect(current(front, n)).toEqual({ GK: 1, RW: sebby, ST: 7 });
    expect(n[0]).toEqual(Sub(9, sebby));
  });

  it('swapping back nets to nothing', () => {
    let staged = stageSwap([], front, 'ST', 'RW');
    staged = stageSwap(staged, front, 'ST', 'RW');
    expect(net(front, staged)).toEqual([]);
  });

  it('staging adds a sub for whoever is in the slot', () => {
    expect(stageSub([], xi, 'ST', 14)).toEqual([Sub(9, 14)]);
  });

  it('restaging a slot keeps the original outgoing player', () => {
    const first = stageSub([], xi, 'ST', 14);
    expect(stageSub(first, xi, 'ST', 15)).toEqual([Sub(9, 15)]);
  });

  it('picking the original player cancels the sub', () => {
    const staged = stageSub([], xi, 'ST', 14);
    expect(stageSub(staged, xi, 'ST', 9)).toEqual([]);
  });

  it('undoing a sub hands its later moves back to the original player', () => {
    let staged = stageSub([], front, 'ST', sebby);
    staged = stageSwap(staged, front, 'ST', 'RW'); // Sebby RW, Josh ST
    staged = unstageSub(staged, front, 'RW');
    // Jack stays on, still swapped with Josh.
    expect(current(front, staged)).toEqual({ GK: 1, RW: 9, ST: 7 });
  });

  it('staging an empty slot does nothing', () => {
    expect(stageSub([], xi, 'RW', 14)).toEqual([]);
  });

  // Roster in jersey order, with two on the bench (14, 15).
  const roster = [1, 2, 9, 14, 15];
  const assists = (pitch, scorer) =>
    assistCandidates(roster, it => it, pitch, scorer);

  it('assist candidates are the players on the pitch minus the scorer, keeper included', () => {
    expect(assists(xi, 9)).toEqual([1, 2]);
  });

  it('assist candidates follow subs', () => {
    const now = current(xi, [Sub(2, 14)]);
    expect(assists(now, 9)).toEqual([1, 14]);
  });

  it('with no lineup every roster player but the scorer can assist', () => {
    expect(assists(null, 9)).toEqual([1, 2, 14, 15]);
  });

  it('a free-text scorer leaves the whole pitch available', () => {
    expect(assists(xi, null)).toEqual([1, 2, 9]);
  });

  // --- Sendings-off (SB-2117) ---

  const yellow = id => Event('yellow_card', { playerId: id });
  const red = id => Event('red_card', { playerId: id });
  const sub = (out, inn) =>
    Event('substitution', { playerId: inn, playerOutId: out });

  it("a red card empties the player's slot and the team plays a man down", () => {
    const now = replay(xi, changesOf([red(2)]));
    expect(now.slots).toEqual({ GK: 1, ST: 9 });
    expect(now.vacated).toEqual({ LB: 2 });
    expect(Object.keys(now.slots)).toHaveLength(2);
  });

  it('a second yellow is a sending-off', () => {
    const changes = changesOf([yellow(9), yellow(2), yellow(9)]);
    expect(changes).toEqual([SentOff(9)]);
    expect(current(xi, changes)).toEqual({ GK: 1, LB: 2 });
  });

  it('a single yellow leaves the player on', () => {
    const changes = changesOf([yellow(9)]);
    expect(changes).toEqual([]);
    expect(current(xi, changes)).toEqual(xi);
  });

  it('a deleted card is not in the list, so a yellow then a deleted yellow leaves him on', () => {
    // Deleted events never reach the client's lists (server filters them,
    // queued deletes drop them): what remains is a single yellow.
    const remaining = [yellow(9)];
    expect(current(xi, changesOf(remaining))).toEqual(xi);
  });

  it('cards for an unrostered player do not touch the pitch', () => {
    expect(changesOf([red(null), yellow(null), yellow(null)])).toEqual([]);
  });

  it('a later sub taking the sent-off player off is ignored', () => {
    const now = replay(xi, changesOf([red(9), sub(9, 14)]));
    expect(now.slots).toEqual({ GK: 1, LB: 2 });
    expect(now.vacated).toEqual({ ST: 9 });
  });

  it('a rolling sub cannot bring a sent-off player back', () => {
    // #9 is subbed off, then shown a red on the bench, then "comes back on".
    const changes = changesOf([sub(9, 14), red(9), sub(2, 9)]);
    const now = current(xi, changes);
    expect(now).toEqual({ GK: 1, LB: 2, ST: 14 });
    expect(sentOff(changes)).toEqual(new Set([9]));
  });

  it('a second yellow and the red it brings are one sending-off', () => {
    const now = replay(xi, changesOf([yellow(9), yellow(9), red(9)]));
    expect(now.slots).toEqual({ GK: 1, LB: 2 });
    expect(now.vacated).toEqual({ ST: 9 });
  });

  it('a teammate moving into the empty slot moves the gap', () => {
    const changes = [...changesOf([red(1)]), Move(2, 'GK')];
    const now = replay(xi, changes);
    expect(now.slots).toEqual({ GK: 2, ST: 9 });
    expect(now.vacated).toEqual({ LB: 1 });
  });

  it('the empty slot cannot be filled by a staged sub', () => {
    const pitch = current(xi, changesOf([red(2)]));
    expect(stageSub([], pitch, 'LB', 14)).toEqual([]);
  });

  it('a sent-off player is not an assist candidate', () => {
    const pitch = current(xi, changesOf([yellow(2), yellow(2)]));
    expect(assists(pitch, 9)).toEqual([1]);
  });

  it('second yellow is detected from the cards so far', () => {
    expect(isSecondYellow([], 9)).toBe(false);
    expect(isSecondYellow([yellow(9), yellow(2)], 9)).toBe(true);
    expect(isSecondYellow([yellow(9)], 2)).toBe(false);
    expect(isSecondYellow([yellow(null)], null)).toBe(false);
  });

  it('2026-12-11 IFA U15 HG - two yellows, a manual red and a sub at 45 leave IFA on ten', () => {
    // #32 booked twice at 30+1', the scorer adds the red by hand, then at
    // 45' records "Benjamin S on for Declan M" — #32 out, #17 on.
    const ifa = {};
    for (let i = 1; i <= 11; i++) ifa[`P${i}`] = i === 11 ? 32 : i;
    const events = [sub(4, 14), yellow(32), yellow(32), red(32), sub(32, 17)];
    const now = replay(ifa, changesOf(events));
    expect(Object.keys(now.slots)).toHaveLength(10);
    expect(Object.values(now.slots)).not.toContain(32);
    expect(Object.values(now.slots)).not.toContain(17);
    expect(now.vacated).toEqual({ P11: 32 });
    expect(now.slots.P4).toBe(14);
  });
});

// The scorer's case behind SB-2119: in a 3-5-2, #32 at RWB and #34 at RCB.
// #35 comes on for #32, then RWB and RCB swap.
describe('keepOn: the player who made way stays on (SB-2201)', () => {
  const start = { GK: 1, LB: 2, RCB: 34, RWB: 32, ST: 9 };
  const bench = [35, 36, 37];
  const byNumber = o => Object.values(o).sort((a, b) => a - b);

  it('one sub for the player who really goes off, and the moves', () => {
    const staged = stageSub([], start, 'RCB', 35);
    const next = keepOn(staged, start, 35, 'RWB');
    expect(net(start, next)).toEqual([
      Sub(32, 35),
      Move(35, 'RCB'),
      Move(34, 'RWB'),
    ]);
  });

  it('takes over the slot of another staged substitute, who then stays off', () => {
    let staged = stageSub([], start, 'RWB', 36);
    staged = stageSub(staged, start, 'RCB', 35);
    const next = keepOn(staged, start, 35, 'RWB');
    expect(current(start, next)).toEqual({ ...start, RCB: 35, RWB: 34 });
    expect(next.filter(c => c.kind === 'sub')).toEqual([Sub(32, 35)]);
  });

  it('does nothing for an empty slot, the same slot, or no staged sub', () => {
    const staged = stageSub([], start, 'RCB', 35);
    expect(keepOn(staged, start, 35, 'CB')).toBe(staged);
    expect(keepOn(staged, start, 35, 'RCB')).toBe(staged);
    expect(keepOn([], start, 35, 'RWB')).toEqual([]);
  });

  // Every order of three actions on this pitch: what is posted always rebuilds
  // the pitch shown, with the same number of players and nobody twice.
  it('what is posted always lands on the pitch shown', () => {
    const codes = Object.keys(start);
    const steps = staged => {
      const on = new Set(Object.values(current(start, staged)));
      const out = [];
      for (const a of codes) {
        for (const id of bench) {
          if (!on.has(id)) out.push(stageSub(staged, start, a, id));
        }
        for (const b of codes) {
          if (a !== b) out.push(stageSwap(staged, start, a, b));
        }
      }
      for (const id of bench) {
        for (const b of codes) {
          const next = keepOn(staged, start, id, b);
          if (next !== staged) out.push(next);
        }
      }
      return out;
    };
    let level = [[]];
    let kept = 0;
    for (let depth = 0; depth < 3; depth++) {
      level = level.flatMap(steps);
      for (const staged of level) {
        const shown = current(start, staged);
        const ids = byNumber(shown);
        if (
          ids.length !== codes.length ||
          new Set(ids).size !== ids.length ||
          JSON.stringify(current(start, net(start, staged))) !==
            JSON.stringify(shown)
        ) {
          throw new Error(`broken by ${JSON.stringify(staged)}`);
        }
        kept += 1;
      }
    }
    expect(kept).toBeGreaterThan(1000);
  });

  it('a staged move into a slot already empty moves the gap', () => {
    const short = { LB: 2, RCB: 34 };
    expect(replay(short, [Move(34, 'GK')], { GK: 1 })).toEqual({
      slots: { LB: 2, GK: 34 },
      vacated: { RCB: 1 },
    });
  });
});

describe('OnPitch on the web (SB-2119)', () => {
  const lineup = {
    formation_name: '3-5-2',
    // Saved in tap order, not slot order.
    positions: [
      { position: 'RWB', player_id: 32 },
      { position: 'GK', player_id: 1 },
      { position: 'RCB', player_id: 34 },
    ],
  };
  const start = startingPitch(lineup, FORMATIONS['3-5-2'].positions);

  it('builds the starting pitch in formation slot order', () => {
    expect(Object.keys(start)).toEqual(['GK', 'RCB', 'RWB']);
    expect(startingPitch(null)).toBeNull();
    expect(startingPitch({ positions: [] })).toBeNull();
  });

  it('35 on for 32 then RWB<->RCB nets to the sub, then both moves in slot order', () => {
    let staged = stageSub([], start, 'RWB', 35);
    staged = stageSwap(staged, start, 'RWB', 'RCB');
    const n = net(start, staged);
    expect(n).toEqual([Sub(32, 35), Move(35, 'RCB'), Move(34, 'RWB')]);
    const now = current(start, n);
    expect(now).toEqual({ GK: 1, RCB: 35, RWB: 34 });
    expect(Object.values(now)).not.toContain(32);
  });

  it('a swap and a swap back nets to nothing', () => {
    let staged = stageSwap([], start, 'RWB', 'RCB');
    staged = stageSwap(staged, start, 'RWB', 'RCB');
    expect(net(start, staged)).toEqual([]);
  });

  it('pitchTimeline merges recent cards into the pitch list, oldest first, per team', () => {
    const pitchEvents = [
      { id: 5, event_type: 'substitution', team_id: 19, player_id: 14 },
      { id: 9, event_type: 'position_change', team_id: 2, player_id: 3 },
    ];
    const recent = [
      { id: 8, event_type: 'red_card', team_id: 19, player_id: 2 },
      { id: 7, event_type: 'message', team_id: null },
      { id: 5, event_type: 'substitution', team_id: 19, player_id: 14 },
      { id: 4, event_type: 'yellow_card', team_id: 19, is_deleted: true },
    ];
    expect(pitchTimeline(pitchEvents, recent, 19).map(e => e.id)).toEqual([
      5, 8,
    ]);
  });

  it('pitchTimeline falls back to the recent list, reversed, with no pitch list', () => {
    const recent = [
      { id: 8, event_type: 'red_card', team_id: 19, player_id: 2 },
      { id: 7, event_type: 'goal', team_id: 19 },
      { id: 5, event_type: 'substitution', team_id: 19, player_id: 14 },
    ];
    expect(pitchTimeline(null, recent, 19).map(e => e.id)).toEqual([5, 8]);
  });
});
