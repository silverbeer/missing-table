/**
 * The Rating tab's URL (SB-1933, SB-2152): `/rating?age=&league=`, and the
 * old `/ranking` address it replaced.
 */
import { describe, it, expect } from 'vitest';
import { parseRankingQuery, rankingPath } from '@/utils/rankingRoute';

describe('rankingRoute', () => {
  it('reads age and league from the query, null when absent or blank', () => {
    expect(parseRankingQuery('?age=U17&league=Academy')).toEqual({
      ageGroup: 'U17',
      league: 'Academy',
    });
    expect(parseRankingQuery('?age=&league=%20')).toEqual({
      ageGroup: null,
      league: null,
    });
    expect(parseRankingQuery('')).toEqual({ ageGroup: null, league: null });
    expect(parseRankingQuery(undefined)).toEqual({
      ageGroup: null,
      league: null,
    });
  });

  it('builds the link with whichever values are given', () => {
    expect(rankingPath({ ageGroup: 'U17', league: 'Homegrown' })).toBe(
      '/rating?age=U17&league=Homegrown'
    );
    expect(rankingPath({ ageGroup: 'U15' })).toBe('/rating?age=U15');
    expect(rankingPath()).toBe('/rating');
  });
});
