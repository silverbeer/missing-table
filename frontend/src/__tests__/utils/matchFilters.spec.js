import { describe, expect, it } from 'vitest';
import {
  byTopLeague,
  conferenceGroupsOf,
  countsForRating,
  matchInType,
  matchTypeChipsFor,
  qualifyingTypeIdsOf,
  visibleDivisionsOf,
} from '@/utils/matchFilters';
import {
  ageGroupsWithTeams,
  clubsSharingLeagues,
  sortTeamsByLeague,
  teamLabelFor,
  teamLeagueInfo,
} from '@/utils/teamPicker';

const LEAGUE = {
  id: 1,
  name: 'League',
  counts_for_qualification: true,
  display_order: 1,
};
const FLEX = {
  id: 9,
  name: 'Flex',
  counts_for_qualification: true,
  display_order: 2,
};
const CUP = { id: 4, name: 'Tournament', display_order: 3 };
const TYPES = [LEAGUE, FLEX, CUP];
const m = (id, type, extra = {}) => ({ id, match_type_id: type, ...extra });

describe('competitions', () => {
  it('qualifying is every flagged type', () => {
    expect(qualifyingTypeIdsOf(TYPES)).toEqual([1, 9]);
    expect(qualifyingTypeIdsOf(null)).toEqual([]);
  });

  it('a selection covers an id, the qualifying set, the rated set, or everything', () => {
    const q = [1, 9];
    expect(matchInType(m(1, 4), null, q)).toBe(true);
    expect(matchInType(m(1, 4), 4, q)).toBe(true);
    expect(matchInType(m(1, 4), 'qualifying', q)).toBe(false);
    expect(matchInType(m(1, 9), 'qualifying', q)).toBe(true);
    expect(
      matchInType(m(1, 4, { in_rated_tournament: true }), 'rating', q)
    ).toBe(true);
    expect(countsForRating(m(1, 4), q)).toBe(false);
  });

  it('chips only for competitions present, with counts, then the combined ones and All', () => {
    const rows = [
      m(1, 1),
      m(2, 9),
      m(3, 9),
      m(4, 4, { in_rated_tournament: true }),
    ];
    const chips = matchTypeChipsFor(rows, TYPES);
    expect(chips.map(c => [c.key, c.count])).toEqual([
      ['1', 1],
      ['9', 2],
      ['qualifying', 3],
      ['rating', 4],
      ['4', 1],
      ['all', 4],
    ]);
  });

  it('no Qualifying chip with one qualifying competition, and All alone with no rows', () => {
    expect(matchTypeChipsFor([m(1, 1)], TYPES).map(c => c.key)).toEqual([
      '1',
      'all',
    ]);
    expect(matchTypeChipsFor([], TYPES).map(c => [c.key, c.count])).toEqual([
      ['all', 0],
    ]);
  });
});

describe('conferences', () => {
  const div = (id, name, league_id) => ({
    name,
    leagues: { id: league_id },
    league_id,
  });
  const rows = [
    { division_id: 5, division: div(5, 'Northeast', 1) },
    { division_id: 7, division: div(7, 'Empire', 3) },
    { division_id: 5, division: div(5, 'Northeast', 1) },
  ];
  const leagues = [
    { id: 1, name: 'Homegrown', match_type_id: 1 },
    { id: 3, name: 'Flex', parent_league_id: 1, match_type_id: 9 },
  ];

  it('one per conference on screen, by name', () => {
    expect(visibleDivisionsOf(rows).map(d => d.name)).toEqual([
      'Empire',
      'Northeast',
    ]);
    expect(visibleDivisionsOf(null)).toEqual([]);
  });

  it('grouped by competition, League first', () => {
    const groups = conferenceGroupsOf(visibleDivisionsOf(rows), leagues, TYPES);
    expect(groups.map(g => [g.label, g.conferences.map(c => c.name)])).toEqual([
      ['League', ['Northeast']],
      ['Flex', ['Empire']],
    ]);
  });

  it('a league that does not say its competition groups as Other', () => {
    expect(
      conferenceGroupsOf(visibleDivisionsOf(rows), [], TYPES).map(g => g.label)
    ).toEqual(['Other']);
  });

  it('files every match under its top-level division, live first', () => {
    const live = {
      id: 2,
      match_status: 'live',
      division: { leagues: { id: 3 } },
      division_id: 7,
    };
    const done = {
      id: 1,
      match_status: 'completed',
      division: { leagues: { id: 1 } },
      division_id: 5,
    };
    const other = {
      id: 3,
      match_status: 'completed',
      division: { leagues: { id: 99 } },
      division_id: 8,
    };
    const g = byTopLeague([done, live, other], leagues);
    expect(g.homegrown.map(x => x.id)).toEqual([2, 1]);
    expect(g.academy).toEqual([]);
    expect(g.other.map(x => x.id)).toEqual([3]);
  });
});

describe('team pickers', () => {
  const T = (id, name, club_id, league_id, extra = {}) => ({
    id,
    name,
    club_id,
    league_id,
    ...extra,
  });

  it('a club fan sees the clubs their club shares a league with', () => {
    const clubs = [{ id: 1 }, { id: 2 }, { id: 3 }];
    const teams = [T(1, 'a', 1, 10), T(2, 'b', 2, 10), T(3, 'c', 3, 20)];
    expect(clubsSharingLeagues(clubs, teams, 1).map(c => c.id)).toEqual([1, 2]);
    expect(clubsSharingLeagues(clubs, teams, 9)).toBe(clubs);
  });

  it('only age groups some team plays', () => {
    const ags = [{ id: 1 }, { id: 2 }];
    expect(ageGroupsWithTeams(ags, [{ age_groups: [{ id: 2 }] }, {}])).toEqual([
      { id: 2 },
    ]);
  });

  it('names and sorts teams by division, unknown last', () => {
    const divs = league => ({
      id: 5,
      name: 'Northeast',
      league_id: league,
      league_name: league === 1 ? 'Homegrown' : 'Academy',
      age_group_id: 3,
    });
    const a = T(1, 'Zeta', 1, 1, {
      age_groups: [{ id: 3, name: 'U15' }],
      divisions_by_age_group: { 3: divs(1) },
    });
    const b = T(2, 'Alpha', 2, 2, {
      age_groups: [{ id: 3, name: 'U15' }],
      divisions_by_age_group: { 3: divs(2) },
    });
    const c = T(3, 'Beta', 3, null, { age_groups: [] });
    expect(sortTeamsByLeague([a, c, b], 3, null).map(t => t.name)).toEqual([
      'Alpha',
      'Zeta',
      'Beta',
    ]);
    expect(teamLabelFor(c, 3, null)).toBe('Beta');
    expect(teamLeagueInfo(undefined, 3, null)).toBeNull();
    expect(teamLeagueInfo(c, 3, null)).toBeNull();
  });
});
