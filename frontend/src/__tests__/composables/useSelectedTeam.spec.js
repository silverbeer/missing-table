import { describe, expect, it } from 'vitest';
import { ref } from 'vue';
import { useSelectedTeam } from '@/composables/useSelectedTeam';

const U9 = { id: 1, name: 'U9' };
const U15 = { id: 3, name: 'U15' };
const use = (team, matches = [], ageGroupId = 3) =>
  useSelectedTeam({
    team: ref(team),
    ageGroupId: ref(ageGroupId),
    ageGroups: ref([]),
    matches: ref(matches),
  });

describe('useSelectedTeam', () => {
  it('names the team, its side and the age it is shown at', () => {
    const team = {
      team_id: 7,
      name: 'IFA',
      league: 'Academy',
      age_groups: [U15, U9],
    };
    const t = use(team);
    expect(t.label.value).toBe('IFA · AD · U15');
    expect(t.ages.value.map(a => a.name)).toEqual(['U9', 'U15']);
  });

  it('reads the side and club of a linked team from its own matches', () => {
    const t = use({ team_id: 7 }, [
      {
        home_team: { id: 9 },
        home_team_league: 'Academy',
        home_team_club: { id: 90, name: 'Other' },
        away_team: { id: 7 },
        away_team_league: 'Homegrown',
        away_team_club: { id: 70, name: 'IFA', logo_url: null },
      },
    ]);
    expect(t.label.value).toBe('Selected team · HG');
    expect(t.club.value).toEqual({ id: 70, name: 'IFA', logo_url: null });
  });

  it('is empty with no team', () => {
    const t = use(null);
    expect([t.label.value, t.club.value, t.ages.value]).toEqual(['', null, []]);
  });
});
