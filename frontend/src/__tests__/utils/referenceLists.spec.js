import { describe, expect, it } from 'vitest';
import {
  byName,
  currentSeason,
  defaultLeagueId,
  newestFirst,
  seasonYears,
  topLeagues,
} from '@/utils/referenceLists';

const s = (id, start, end, extra = {}) => ({
  id,
  start_date: start,
  end_date: end,
  ...extra,
});
const old = s(1, '2025-08-01', '2026-07-31');
const now = s(2, '2026-08-01', '2027-07-31');

describe('seasons', () => {
  it('sorts newest first without changing the list it was given', () => {
    const list = [old, now];
    expect(newestFirst(list).map(x => x.id)).toEqual([2, 1]);
    expect(list.map(x => x.id)).toEqual([1, 2]);
    expect(newestFirst(null)).toEqual([]);
  });

  it('picks the season marked current, else the newest', () => {
    expect(currentSeason([{ ...old, is_current: true }, now]).id).toBe(1);
    expect(currentSeason([old, now]).id).toBe(2);
    expect(currentSeason([])).toBeNull();
    expect(currentSeason(null)).toBeNull();
  });

  it('labels a season by its years, and nothing without both dates', () => {
    expect(seasonYears(now)).toBe('2026-2027');
    expect(seasonYears({ start_date: '2026-08-01' })).toBe('');
    expect(seasonYears(null)).toBe('');
  });
});

describe('age groups', () => {
  it('sorts by name into a copy', () => {
    const list = [{ name: 'U15' }, { name: 'U13' }];
    expect(byName(list).map(a => a.name)).toEqual(['U13', 'U15']);
    expect(list[0].name).toBe('U15');
    expect(byName(null)).toEqual([]);
  });
});

describe('leagues', () => {
  const hg = { id: 1, name: 'Homegrown' };
  const ad = { id: 2, name: 'Academy' };
  const flex = { id: 3, name: 'Flex', parent_league_id: 1 };

  it('offers only top-level leagues, in the order sent', () => {
    expect(topLeagues([ad, flex, hg])).toEqual([ad, hg]);
    expect(topLeagues(null)).toEqual([]);
  });

  it('keeps the league shown while offered, else Homegrown, else the first', () => {
    expect(defaultLeagueId([ad, hg], 2)).toBe(2);
    expect(defaultLeagueId([ad, hg], 9)).toBe(1);
    expect(defaultLeagueId([ad, hg])).toBe(1);
    expect(defaultLeagueId([ad])).toBe(2);
    expect(defaultLeagueId([], 2)).toBeNull();
    expect(defaultLeagueId(null)).toBeNull();
  });
});
