/**
 * The Rating tab's URL (SB-1933, SB-2152): `/rating?age=&league=`, and the
 * old `/ranking` address it replaced.
 */
import { describe, it, expect } from 'vitest';
import {
  isRankingPath,
  isRankingReturnPath,
  parseRankingQuery,
  rankingPath,
} from '@/utils/rankingRoute';

describe('rankingRoute', () => {
  it('recognises /rating and the old /ranking, and nothing else', () => {
    expect(isRankingPath('/rating')).toBe(true);
    expect(isRankingPath('/rating/')).toBe(true);
    expect(isRankingPath('/ratings')).toBe(false);
    expect(isRankingPath('/ranking')).toBe(true);
    expect(isRankingPath('/ranking/')).toBe(true);
    expect(isRankingPath('/rankings')).toBe(false);
    expect(isRankingPath('/ranking/12')).toBe(false);
    expect(isRankingPath('/')).toBe(false);
    expect(isRankingPath(null)).toBe(false);
  });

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

  it('trusts only a /rating or /ranking path as a stored return path', () => {
    expect(isRankingReturnPath('/rating?age=U17&league=Homegrown')).toBe(true);
    expect(isRankingReturnPath('//evil.test/rating')).toBe(false);
    expect(isRankingReturnPath('/ranking?age=U17&league=Homegrown')).toBe(true);
    expect(isRankingReturnPath('/ranking')).toBe(true);
    expect(isRankingReturnPath('https://evil.test/ranking')).toBe(false);
    expect(isRankingReturnPath('//evil.test/ranking')).toBe(false);
    expect(isRankingReturnPath('/rankings?age=U17')).toBe(false);
    expect(isRankingReturnPath('/ranking#x')).toBe(false);
    expect(isRankingReturnPath(null)).toBe(false);
  });
});
