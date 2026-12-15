/**
 * The Rating tab's URL (SB-1933, SB-2152, SB-2173): `/rating?age=&league=`,
 * `/rating/power?age=&team=`, and the old `/ranking` address it replaced.
 */
import { describe, it, expect } from 'vitest';
import { parseRankingQuery, rankingPath } from '@/utils/rankingRoute';

const none = { ageGroup: null, league: null, team: null };

describe('rankingRoute', () => {
  it('reads age and league from the query, null when absent or blank', () => {
    expect(parseRankingQuery('?age=U17&league=Academy')).toEqual({
      ageGroup: 'U17',
      league: 'Academy',
      team: null,
    });
    expect(parseRankingQuery('?age=&league=%20')).toEqual(none);
    expect(parseRankingQuery('')).toEqual(none);
    expect(parseRankingQuery(undefined)).toEqual(none);
  });

  it('reads a team id; junk is absent, never 0', () => {
    expect(parseRankingQuery('?team=42').team).toBe(42);
    expect(parseRankingQuery('?team=0').team).toBe(null);
    expect(parseRankingQuery('?team=abc').team).toBe(null);
    expect(parseRankingQuery('?team=-3').team).toBe(null);
  });

  it('builds the link with whichever values are given', () => {
    expect(rankingPath({ ageGroup: 'U17', league: 'Homegrown' })).toBe(
      '/rating?age=U17&league=Homegrown'
    );
    expect(rankingPath({ ageGroup: 'U15' })).toBe('/rating?age=U15');
    expect(rankingPath()).toBe('/rating');
  });

  it('builds the Power Rating link', () => {
    expect(rankingPath({ view: 'power' })).toBe('/rating/power');
    expect(rankingPath({ view: 'power', ageGroup: 'U17', team: 42 })).toBe(
      '/rating/power?age=U17&team=42'
    );
  });
});
