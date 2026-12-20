import { describe, it, expect } from 'vitest';
import { weekBoundaries, weekLabel } from '@/utils/matchWeek';

const ymd = date => [date.getFullYear(), date.getMonth() + 1, date.getDate()];

describe('weekBoundaries', () => {
  it.each([
    ['a Wednesday', new Date(2026, 11, 16, 15)],
    ['the Monday itself', new Date(2026, 11, 14, 0, 30)],
    ['the Sunday that ends it', new Date(2026, 11, 20, 23)],
  ])('runs Monday to Sunday from %s', (_, now) => {
    const { start, end } = weekBoundaries(0, now);
    expect(ymd(start)).toEqual([2026, 12, 14]);
    expect(ymd(end)).toEqual([2026, 12, 20]);
  });

  it('moves by whole weeks, over a new year', () => {
    const week = weekBoundaries(2, new Date(2026, 11, 16));
    expect(ymd(week.start)).toEqual([2026, 12, 28]);
    expect(ymd(week.end)).toEqual([2027, 1, 3]);
    expect(weekLabel(week)).toBe('Dec 28 - Jan 3, 2026');
  });
});
