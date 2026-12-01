/**
 * The Ranking tab's URL (SB-1933): `/ranking?age=&league=`.
 */
import { describe, it, expect } from 'vitest';
import {
  isRankingPath,
  isRankingReturnPath,
  parseRankingQuery,
  rankingPath,
} from '@/utils/rankingRoute';

describe('rankingRoute', () => {
  it('recognises /ranking and nothing else', () => {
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
      '/ranking?age=U17&league=Homegrown'
    );
    expect(rankingPath({ ageGroup: 'U15' })).toBe('/ranking?age=U15');
    expect(rankingPath()).toBe('/ranking');
  });

  it('trusts only a /ranking path as a stored return path', () => {
    expect(isRankingReturnPath('/ranking?age=U17&league=Homegrown')).toBe(true);
    expect(isRankingReturnPath('/ranking')).toBe(true);
    expect(isRankingReturnPath('https://evil.test/ranking')).toBe(false);
    expect(isRankingReturnPath('//evil.test/ranking')).toBe(false);
    expect(isRankingReturnPath('/rankings?age=U17')).toBe(false);
    expect(isRankingReturnPath('/ranking#x')).toBe(false);
    expect(isRankingReturnPath(null)).toBe(false);
  });
});
