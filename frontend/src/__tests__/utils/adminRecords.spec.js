import { describe, expect, it } from 'vitest';
import { goalChanges, goalMinute } from '@/utils/adminGoals';
import { countWhere, whyKeep } from '@/utils/adminRecords';
import {
  findTeams,
  matchTypeIdsFor,
  newTeam,
  participationChanges,
  participationOf,
  teamProblem,
} from '@/utils/adminTeams';
import { calendarDay } from '@/utils/dates';
import { logoProblem } from '@/utils/imageFile';

describe('counts (SB-2253)', () => {
  it('a list that never arrived is not zero', () => {
    expect(countWhere(null, () => true)).toBeNull();
    expect(countWhere([], () => true)).toBe(0);
    expect(countWhere([1, 2, 3], n => n > 1)).toBe(2);
  });

  it('keeps a record that is in use, or that nobody could check', () => {
    expect(whyKeep(2, 'teams')).toBe('It still has teams');
    expect(whyKeep(null, 'teams')).toContain("Can't tell");
    expect(whyKeep(0, 'teams')).toBeNull();
  });
});

describe('goals', () => {
  it('an unlogged minute is a dash, the first minute of a half is not', () => {
    expect(goalMinute({})).toBe('—');
    expect(goalMinute({ match_minute: 0 })).toBe("0'");
    expect(goalMinute({ match_minute: 45, extra_time: 3 })).toBe("45+3'");
  });

  it('sends only what changed, and never an emptied box', () => {
    const goal = { match_minute: 12, extra_time: 2, player_name: 'Sam' };
    expect(goalChanges(goal, goal)).toEqual({});
    expect(
      goalChanges({ match_minute: 14, extra_time: '', player_name: '' }, goal)
    ).toEqual({ match_minute: 14 });
  });
});

describe('teams', () => {
  it('finds by team or by club', () => {
    const teams = [
      { id: 1, name: 'PDA Tigers', parent_club: { name: 'Players Dev' } },
      { id: 2, name: 'IFA', parent_club: null },
    ];
    expect(findTeams(teams, ' players ').map(t => t.id)).toEqual([1]);
    expect(findTeams(teams, '')).toHaveLength(2);
  });

  it('starts a guest team with friendlies only', () => {
    const types = [
      { id: 1, name: 'League' },
      { id: 3, name: 'Friendly' },
    ];
    expect(matchTypeIdsFor('guest', types)).toEqual([3]);
    expect(matchTypeIdsFor('league', types)).toEqual([1, 3]);
    expect(matchTypeIdsFor('', types)).toEqual([]);
  });

  const form = {
    name: 'IFA',
    city: '',
    clubId: 7,
    teamType: 'league',
    divisionId: 4,
    ageGroupIds: [2],
    matchTypeIds: [1],
    academyTeam: false,
  };

  it('says what a new team still needs', () => {
    expect(teamProblem(form)).toBeNull();
    expect(teamProblem({ ...form, ageGroupIds: [] })).toContain('age group');
    expect(teamProblem({ ...form, divisionId: null })).toContain('division');
    expect(
      teamProblem({ ...form, teamType: 'guest', divisionId: null })
    ).toBeNull();
  });

  it('sends the names the API knows', () => {
    expect(newTeam(form)).toEqual({
      name: 'IFA',
      city: '',
      club_id: 7,
      age_group_ids: [2],
      match_type_ids: [1],
      division_id: 4,
      academy_team: false,
    });
  });

  it('finds the boxes that changed', () => {
    const before = participationOf([{ match_type_id: 3, age_group_id: 10 }]);
    expect(participationChanges(before, new Set(['3:11']))).toEqual({
      added: ['3:11'],
      removed: ['3:10'],
    });
  });
});

describe('dates and files', () => {
  it('a day without a time stays that day', () => {
    expect(calendarDay('2026-12-02')).toBe('Dec 2, 2026');
    expect(calendarDay(null)).toBe('—');
  });

  it('refuses what the server would', () => {
    expect(logoProblem({ type: 'image/png', size: 10 })).toBeNull();
    expect(logoProblem({ type: 'image/gif', size: 10 })).toContain('PNG');
    expect(logoProblem({ type: 'image/png', size: 3 * 1024 * 1024 })).toContain(
      '3.00MB'
    );
  });
});
