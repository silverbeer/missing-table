/**
 * My Club (SB-2222). Who lands where (SB-668, SB-792), and what the page shows
 * for each state of a team: no squad, a squad, a failed read.
 */
import { beforeEach, describe, it, expect, vi } from 'vitest';
import { flushPromises, mount } from '@vue/test-utils';
import TeamRosterPage from '@/components/profiles/TeamRosterPage.vue';
import { openPicker, pickOption } from '../../helpers/picker';

const apiRequest = vi.fn();
const profile = {};

vi.mock('@/stores/auth', () => ({
  useAuthStore: () => ({ apiRequest, state: { profile } }),
}));
vi.mock('@/config/api', () => ({ getApiBaseUrl: () => 'http://test' }));
vi.mock('@/components/profiles/GoldenBoot.vue', () => ({
  default: {
    name: 'GoldenBoot',
    props: ['teamId', 'ageGroupId', 'homegrown', 'ownPlayerId', 'kit'],
    template: '<div class="boot" />',
  },
}));
vi.mock('@/components/notifications/FollowButton.vue', () => ({
  default: { props: ['teamId', 'ageGroupId'], template: '<div />' },
}));
vi.mock('@/components/notifications/TeamChannelsCard.vue', () => ({
  default: { props: ['teamId', 'ageGroupId'], template: '<div />' },
}));

const age = (id, name, conferences, squad_size = 0) => ({
  id,
  name,
  conferences,
  squad_size,
});
const CLUB = {
  club: {
    id: 1,
    name: 'IFA',
    logo_url: null,
    primary_color: '#B38B00',
    secondary_color: '#1E3A8A',
  },
  season: { id: 7, name: '2026-2027' },
  teams: [
    {
      id: 19,
      name: 'IFA',
      league: 'Homegrown',
      homegrown: true,
      age_groups: [
        age(2, 'U14', ['Northeast']),
        age(3, 'U15', ['Northeast'], 2),
      ],
    },
    {
      id: 123,
      name: 'IFA Academy',
      league: 'Academy',
      homegrown: false,
      age_groups: [age(3, 'U15', ['New England'])],
    },
  ],
};
const entry = (player_id, number, name, over = {}) => ({
  player_id,
  user_id: null,
  number,
  name,
  positions: ['CB'],
  ...over,
});
const SQUAD = [entry(1, 4, 'Sam O'), entry(2, 35, 'Gabe', { user_id: 'u1' })];

let answers;
const fail = new Error('down');
beforeEach(() => {
  for (const key of Object.keys(profile)) delete profile[key];
  Object.assign(profile, {
    id: 'me',
    role: 'club-fan',
    team_id: null,
    club_id: 1,
  });
  answers = { club: CLUB, squad: SQUAD, matches: [], current: [], teams: [] };
  apiRequest.mockReset();
  apiRequest.mockImplementation(async url => {
    const give = v => {
      if (v instanceof Error) throw v;
      return v;
    };
    if (url.includes('/teams/current'))
      return { success: true, teams: give(answers.current) };
    if (url.includes('/my-club')) return give(answers.club);
    if (url.includes('/squad')) return { squad: give(answers.squad) };
    if (url.includes('/api/matches/team/')) return give(answers.matches);
    if (url.endsWith('/api/teams')) return give(answers.teams);
    throw new Error(`unexpected ${url}`);
  });
});

const open = async (props = {}) => {
  const w = mount(TeamRosterPage, { props });
  await flushPromises();
  return w;
};
const asked = part =>
  apiRequest.mock.calls.map(c => c[0]).filter(u => u.includes(part));

describe('who lands where', () => {
  it('opens a club fan on the team and age group with a squad', async () => {
    const w = await open();
    expect(asked('/my-club')[0]).toContain('/api/clubs/1/my-club');
    expect(asked('/squad')).toEqual([
      'http://test/api/teams/19/squad?age_group_id=3',
    ]);
    expect(w.find('h2').text()).toBe('IFA U15');
  });

  it('opens a player on their own team', async () => {
    Object.assign(profile, { role: 'team-player', team_id: 19 });
    answers.current = [
      { team_id: 123, age_group_id: 3, team: { club: { id: 1 } } },
    ];
    const w = await open();
    expect(w.find('h2').text()).toBe('IFA Academy U15');
    expect(w.text()).toContain('IFA Academy (your team)');
  });

  it('explains when the viewer has neither a team nor a club', async () => {
    profile.club_id = null;
    const w = await open();
    expect(w.text()).toContain('not assigned to a team or club');
    expect(asked('/my-club')).toEqual([]);
  });

  it('asks an admin to choose, then opens what they chose', async () => {
    Object.assign(profile, { role: 'admin', club_id: null });
    answers.teams = [
      { id: 30, name: 'NYCFC', club: { id: 154, name: 'NYCFC' } },
      { id: 19, name: 'IFA', club: { id: 1, name: 'IFA' } },
    ];
    const w = await open();
    expect(w.find('[data-testid="admin-choose-team"]').exists()).toBe(true);
    expect(asked('/squad')).toEqual([]);

    const rows = await openPicker(w, 'admin-team-select');
    expect(rows.map(r => r.text())).toEqual(['IFA', 'NYCFC']);
    await pickOption(w, 'admin-team-select', 'IFA');
    expect(w.emitted('navigate')[0][0]).toMatchObject({
      teamId: 19,
      ageGroupId: null,
    });

    await w.setProps({ teamId: 19 });
    await flushPromises();
    expect(asked('/my-club')[0]).toContain('/api/clubs/1/my-club');
    expect(w.find('h2').text()).toBe('IFA U15');
  });

  it('has no admin picker for anyone else', async () => {
    const w = await open();
    expect(w.find('[data-testid="admin-team-select"]').exists()).toBe(false);
    expect(asked('/api/teams').filter(u => u.endsWith('/api/teams'))).toEqual(
      []
    );
  });
});

describe('leagues and age groups', () => {
  it('names the league and the age group’s conference', async () => {
    const w = await open({ teamId: 123, ageGroupId: 3 });
    expect(w.find('[data-testid="club-where"]').text()).toBe(
      'Academy, New England'
    );
  });

  it('asks for the team and age group picked', async () => {
    const w = await open();
    await w.findAll('[data-testid="team-choice"]')[1].trigger('click');
    await w.findAll('[data-testid="age-choice"]')[0].trigger('click');
    expect(
      w.emitted('navigate').map(([n]) => [n.teamId, n.ageGroupId])
    ).toEqual([
      [123, 3],
      [19, 2],
    ]);
  });

  it('shows no picker for a club with one team at one age group', async () => {
    answers.club = { ...CLUB, teams: [CLUB.teams[1]] };
    const w = await open();
    expect(w.find('.team-picker').exists()).toBe(false);
  });

  it('gives the Golden Boot the team’s own league, not the club’s', async () => {
    const w = await open({ view: 'golden-boot', teamId: 123 });
    expect(w.findComponent({ name: 'GoldenBoot' }).props()).toMatchObject({
      teamId: 123,
      ageGroupId: 3,
      homegrown: false,
    });
    expect(w.find('[data-testid="squad-count"]').exists()).toBe(false);
  });
});

describe('the squad', () => {
  it('lists everyone, and opens only players with an account', async () => {
    profile.id = 'u1';
    const w = await open();
    expect(w.find('[data-testid="squad-count"]').text()).toBe('2 players');
    const cards = w.findAll('[data-testid="squad-card"]');
    expect(cards.map(c => c.find('h4').text())).toEqual(['Sam O', 'GabeYou']);
    expect(cards[0].find('button').exists()).toBe(false);
    await cards[1].find('button').trigger('click');
    expect(w.emitted('viewPlayer')).toEqual([[{ id: 'u1' }]]);
  });

  it('says nobody has added a squad, never "0 players"', async () => {
    answers.squad = null;
    const w = await open();
    expect(w.find('[data-testid="no-squad"]').text()).toContain(
      'No squad added yet'
    );
    expect(w.text()).not.toContain('0 players');
  });

  it('a failed squad says so and keeps the header; it can be retried', async () => {
    answers.squad = fail;
    const w = await open();
    expect(w.text()).toContain("The squad couldn't load");
    expect(w.find('[data-testid="no-squad"]').exists()).toBe(false);
    expect(w.find('h2').exists()).toBe(true);
    answers.squad = SQUAD;
    await w.find('[data-testid="squad-retry"]').trigger('click');
    await flushPromises();
    expect(w.find('[data-testid="squad-count"]').exists()).toBe(true);
  });

  it('failed fixtures keep the squad', async () => {
    answers.matches = fail;
    const w = await open();
    expect(w.text()).toContain("Fixtures couldn't load");
    expect(w.find('[data-testid="squad-count"]').exists()).toBe(true);
  });

  it('a slow answer for the last team never lands on this one', async () => {
    const w = await open();
    let release;
    const normal = apiRequest.getMockImplementation();
    apiRequest.mockImplementation(url =>
      url.includes('/teams/123/squad')
        ? new Promise(resolve => (release = () => resolve({ squad: null })))
        : normal(url)
    );
    await w.setProps({ teamId: 123 });
    await w.setProps({ teamId: 19 });
    await flushPromises();
    release();
    await flushPromises();
    expect(w.find('[data-testid="no-squad"]').exists()).toBe(false);
    expect(w.find('[data-testid="squad-count"]').exists()).toBe(true);
  });

  it('a failed club can be retried', async () => {
    answers.club = fail;
    const w = await open();
    expect(w.text()).toContain("Your club couldn't load");
    answers.club = CLUB;
    await w.find('[data-testid="my-club-retry"]').trigger('click');
    await flushPromises();
    expect(w.find('h2').text()).toBe('IFA U15');
  });
});

describe('the header', () => {
  const match = (id, date, over) => ({
    id,
    match_date: date,
    match_status: 'completed',
    home_team_id: 19,
    away_team_id: 8,
    home_team_name: 'IFA',
    away_team_name: 'NEFC',
    home_score: 2,
    away_score: 0,
    ...over,
  });

  it('shows the next match and recent results', async () => {
    answers.matches = [
      match(1, '2026-01-01'),
      match(2, '2999-01-01', {
        match_status: 'scheduled',
        home_score: null,
        away_score: null,
      }),
    ];
    const w = await open();
    const next = w.find('[data-testid="next-match"]');
    expect(next.text()).toContain('v NEFC');
    expect(w.findAll('.club-chip').map(c => c.text())).toEqual(['W']);
    await next.trigger('click');
    expect(w.emitted('open-match')).toEqual([[2]]);
  });

  it('shows no panel when there is nothing to say', async () => {
    const w = await open();
    expect(w.find('.club-panel').exists()).toBe(false);
  });
});

it('switches tab through the address', async () => {
  const w = await open();
  await w.find('[data-testid="tab-golden-boot"]').trigger('click');
  expect(w.emitted('navigate')).toEqual([
    [{ view: 'golden-boot', teamId: 19, ageGroupId: 3 }],
  ]);
});
