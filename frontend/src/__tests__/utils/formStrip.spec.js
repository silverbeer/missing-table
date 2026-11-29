/**
 * formStrip.js — "Last N" strip helpers (SB-1869).
 */

import { describe, it, expect } from 'vitest';
import {
  formChipTitle,
  formStripLabel,
  oldestFirst,
  resultWord,
} from '@/utils/formStrip';

describe('oldestFirst', () => {
  it('reverses a newest-first list without mutating it', () => {
    const input = ['D', 'W', 'L'];
    expect(oldestFirst(input)).toEqual(['L', 'W', 'D']);
    expect(input).toEqual(['D', 'W', 'L']);
  });

  it.each([null, undefined, []])('returns [] for %s', v => {
    expect(oldestFirst(v)).toEqual([]);
  });
});

describe('formStripLabel', () => {
  it('names each result in reading order', () => {
    expect(formStripLabel(['W', 'L', 'D'])).toBe(
      'Last 3 results, oldest to newest: Win, Loss, Draw'
    );
  });

  it.each([[[]], [null], [undefined]])(
    'is undefined for an empty strip (%s)',
    v => {
      expect(formStripLabel(v)).toBeUndefined();
    }
  );
});

describe('resultWord', () => {
  it('passes unknown results through', () => {
    expect(resultWord('-')).toBe('-');
  });
});

describe('formChipTitle', () => {
  const entry = {
    result: 'W',
    score: '3-0',
    opponent: { name: 'NEFC' },
    date: '2026-11-21',
  };

  it('includes result, score, opponent and date', () => {
    expect(formChipTitle(entry)).toBe('Win 3-0 v NEFC, Nov 21');
  });

  it('marks a forfeit', () => {
    expect(formChipTitle({ ...entry, forfeit: true })).toBe(
      'Win 3-0 v NEFC, Nov 21 (forfeit)'
    );
  });

  it.each(['not-a-date', '', '2026-13', null])(
    'skips a malformed date (%s)',
    date => {
      expect(formChipTitle({ ...entry, date })).toBe('Win 3-0 v NEFC');
    }
  );

  it('skips missing parts', () => {
    expect(formChipTitle({ result: 'D' })).toBe('Draw');
  });
});
