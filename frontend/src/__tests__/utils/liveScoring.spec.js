import { describe, expect, it } from 'vitest';
import {
  chosenPlayer,
  formatClock,
  halfMinutesFor,
  isEarlyHalftime,
  offersPens,
  secondsPlayed,
} from '@/utils/liveScoring';
import { playerLabel } from '@/utils/playerLabel';

describe('chosenPlayer', () => {
  const squad = [{ id: 7 }];
  it.each([
    ['a squad player', squad, 7, 'x', { playerId: 7, playerName: null }],
    ['Other', squad, 'other', ' Sam ', { playerId: null, playerName: 'Sam' }],
    ['no squad', [], null, 'Sam', { playerId: null, playerName: 'Sam' }],
    ['Other, nothing typed', squad, 'other', '  ', null],
    ['a name whose box is gone', squad, null, 'Sam', null],
    ['nothing', [], null, '', null],
  ])('%s', (_, list, picked, typed, want) => {
    expect(chosenPlayer(list, picked, typed)).toEqual(want);
  });
});

describe('halfMinutesFor', () => {
  it.each([
    ['U13', 35],
    ['U14', 40],
    ['U15', 45],
    ['u15', 45],
    ['U-14', 40],
    ['U15 Boys', 45],
    ['U19', 45],
    [undefined, 45],
  ])('%s plays %i', (name, minutes) => {
    expect(halfMinutesFor(name)).toBe(minutes);
  });
});

it('reads the clock', () => {
  expect(formatClock(754.9)).toBe('12:34');
  expect(formatClock(-3)).toBe('0:00');
  expect(
    secondsPlayed('2026-12-12T15:00:00Z', Date.parse('2026-12-12T15:01:00Z'))
  ).toBe(60);
  expect(secondsPlayed(null)).toBe(0);
});

it('calls half-time early with more than two minutes left', () => {
  expect(isEarlyHalftime(42 * 60, 45)).toBe(true);
  expect(isEarlyHalftime(43 * 60, 45)).toBe(false);
  expect(isEarlyHalftime(43 * 60, null)).toBe(false);
});

it('offers penalties only at full time, level, where they settle it', () => {
  const level = { shootout_eligible: true, home_score: 1, away_score: 1 };
  expect(offersPens(level, '2nd Half')).toBe(true);
  expect(offersPens(level, '1st Half')).toBe(false);
  expect(offersPens({ ...level, home_score: 2 }, '2nd Half')).toBe(false);
  expect(offersPens({ ...level, shootout_eligible: false }, '2nd Half')).toBe(
    false
  );
});

it.each([
  [{ jersey_number: 32, display_name: 'Declan M' }, '#32 Declan M'],
  [{ jersey_number: 32, name: 'Declan M' }, '#32 Declan M'],
  [{ jersey_number: 33, display_name: '#33' }, '#33'],
  [{ jersey_number: 33, display_name: '33' }, '#33'],
  [{ jersey_number: null, display_name: 'Sam' }, 'Sam'],
  [undefined, ''],
])('names a player: %o', (player, label) => {
  expect(playerLabel(player)).toBe(label);
});
