/**
 * Table and Fixtures filters as an address (SB-2172).
 */
import { describe, it, expect } from 'vitest';
import {
  fixturesQuery,
  namesFixtures,
  namesTable,
  readFixturesQuery,
  readTableQuery,
  tableQuery,
  teamFixturesQuery,
} from '@/utils/filterQuery';

describe('Fixtures', () => {
  it('round-trips what is on screen', () => {
    const state = {
      teamId: 42,
      clubId: 7,
      ageGroupId: 3,
      seasonId: 4,
      divisionIds: [11, 12],
      matchTypeId: 'qualifying',
      viewTab: 'myclub',
    };
    const query = fixturesQuery(state);
    expect(query).toEqual({
      team: '42',
      club: '7',
      age: '3',
      season: '4',
      division: '11,12',
      type: 'qualifying',
      view: 'myclub',
    });
    expect(readFixturesQuery(query)).toEqual({ ...state, leagueId: null });
  });

  it('writes every competition as type=all, so memory cannot fill it', () => {
    expect(fixturesQuery({ matchTypeId: null }).type).toBe('all');
    expect(readFixturesQuery({ type: 'all' }).matchTypeId).toBe(null);
  });

  it('round-trips the Power Rating chip as type=rating (SB-2186)', () => {
    expect(fixturesQuery({ matchTypeId: 'rating' }).type).toBe('rating');
    expect(readFixturesQuery({ type: 'rating' }).matchTypeId).toBe('rating');
  });

  it('reads a field it does not name as absent', () => {
    const link = readFixturesQuery({});
    expect(link.matchTypeId).toBeUndefined();
    expect(link.divisionIds).toBe(null);
    expect(namesFixtures(link)).toBe(false);
  });

  it('reads junk as absent, never as zero', () => {
    const link = readFixturesQuery({
      team: 'abc',
      age: '0',
      season: '-1',
      division: '3,x,0',
      type: 'nope',
      view: 'other',
    });
    expect(link).toMatchObject({
      teamId: null,
      ageGroupId: null,
      seasonId: null,
      divisionIds: [3],
      matchTypeId: undefined,
      viewTab: null,
    });
  });

  it('reads a league (from a profile link) without writing one', () => {
    expect(readFixturesQuery({ league: '2' }).leagueId).toBe(2);
    expect(fixturesQuery({ ageGroupId: 3 })).not.toHaveProperty('league');
  });

  it('a team link carries the competition it was given (SB-2187)', () => {
    expect(
      teamFixturesQuery({ teamId: 42, matchTypeId: 'qualifying' })
    ).toEqual({ team: '42', type: 'qualifying' });
    expect(teamFixturesQuery({ teamId: 42, matchTypeId: 5 }).type).toBe('5');
    expect(teamFixturesQuery({ teamId: 42 })).not.toHaveProperty('type');
  });

  it('a team link never carries a league or conference', () => {
    expect(
      teamFixturesQuery({
        teamId: 42,
        clubId: 7,
        ageGroupId: 3,
        seasonId: 4,
        leagueId: 1,
        divisionId: 9,
      })
    ).toEqual({ team: '42', club: '7', age: '3', season: '4' });
  });
});

describe('Table', () => {
  it('round-trips what is on screen', () => {
    const state = {
      ageGroupId: 3,
      seasonId: 4,
      leagueId: 1,
      divisionId: 9,
      matchType: 'League',
    };
    expect(readTableQuery(tableQuery(state))).toEqual(state);
  });

  it('names nothing for a bare /', () => {
    expect(namesTable(readTableQuery({}))).toBe(false);
    expect(namesTable(readTableQuery({ age: '3' }))).toBe(true);
  });
});
