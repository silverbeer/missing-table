/**
 * What an admin, team manager and player see and save on My Profile (SB-2250).
 */
import { beforeEach, describe, expect, it, vi } from 'vitest';
import { flushPromises, mount } from '@vue/test-utils';
import AdminProfile from '@/components/profiles/AdminProfile.vue';
import PlayerProfile from '@/components/profiles/PlayerProfile.vue';
import TeamManagerProfile from '@/components/profiles/TeamManagerProfile.vue';

const { store, apiRequest, answers } = vi.hoisted(() => {
  const answers = {};
  const apiRequest = vi.fn((url, options) => {
    if (options?.method === 'PUT') return Promise.resolve({});
    const key = Object.keys(answers).find(path => url.includes(path));
    return key
      ? Promise.resolve(answers[key])
      : Promise.reject(new Error(`unexpected ${url}`));
  });
  return {
    answers,
    apiRequest,
    store: {
      state: { profile: null, user: null, error: null },
      userAgeGroupId: { value: 3 },
      fetchProfile: vi.fn(() => Promise.resolve({})),
      apiRequest,
    },
  };
});
vi.mock('@/stores/auth', () => ({ useAuthStore: () => store }));

const open = async component => {
  const wrapper = mount(component, {
    global: {
      stubs: {
        teleport: true,
        TeamChannelsCard: true,
        PlayerPhotoOverlay: true,
      },
    },
  });
  await flushPromises();
  return wrapper;
};
const button = (wrapper, text) =>
  wrapper.findAll('button').find(b => b.text() === text);
const puts = () =>
  apiRequest.mock.calls
    .filter(([, options]) => options?.method === 'PUT')
    .map(([url, { body }]) => [url.split('/api/')[1], JSON.parse(body)]);

beforeEach(() => {
  Object.keys(answers).forEach(key => delete answers[key]);
  apiRequest.mockClear();
  answers['/api/current-season'] = { id: 7 };
  answers['/api/matches/team/'] = [];
});

const TEAM = { id: 19, name: 'IFA' };

describe('team manager', () => {
  beforeEach(() => {
    store.state.profile = {
      role: 'team-manager',
      username: 'coach',
      display_name: 'Coach',
      email: 'old@example.com',
      team: TEAM,
      team_id: 19,
    };
  });

  it("counts the team's results this season, at its age group", async () => {
    answers['/api/matches/team/'] = [
      {
        home_team_id: 19,
        away_team_id: 2,
        home_score: 2,
        away_score: 0,
        match_status: 'completed',
      },
    ];
    const wrapper = await open(TeamManagerProfile);

    expect(apiRequest.mock.calls.at(-1)[0]).toContain(
      '/api/matches/team/19?season_id=7&age_group_id=3'
    );
    expect(wrapper.find('[data-testid="team-record"]').text()).toContain(
      '100%'
    );
  });

  it('says there are no results, never a record of 0', async () => {
    const wrapper = await open(TeamManagerProfile);
    expect(wrapper.find('[data-testid="no-results"]').exists()).toBe(true);
    expect(wrapper.find('[data-testid="team-record"]').exists()).toBe(false);
  });

  it('opens My Club and the fixtures', async () => {
    const wrapper = await open(TeamManagerProfile);
    await wrapper.find('[data-testid="open-squad"]').trigger('click');
    await wrapper.find('[data-testid="open-fixtures"]').trigger('click');
    expect(wrapper.emitted('switch-tab')).toEqual([
      ['my-club'],
      ['scores', { teamId: 19, ageGroupId: 3 }],
    ]);
  });

  // The API lets only an admin name a team, so sending it failed every save.
  it('saves a name and email without naming a team', async () => {
    const wrapper = await open(TeamManagerProfile);
    await button(wrapper, 'Edit Profile').trigger('click');
    await wrapper.find('input[type="email"]').setValue('new@example.com');
    await button(wrapper, 'Save Changes').trigger('click');
    await flushPromises();

    expect(puts()).toEqual([
      ['auth/profile', { email: 'new@example.com', display_name: 'Coach' }],
    ]);
    expect(wrapper.find('[data-testid="modal-overlay"]').exists()).toBe(false);
  });

  it('keeps the dialog open on a bad email', async () => {
    const wrapper = await open(TeamManagerProfile);
    await button(wrapper, 'Edit Profile').trigger('click');
    await wrapper.find('input[type="email"]').setValue('nope');
    await button(wrapper, 'Save Changes').trigger('click');

    expect(puts()).toEqual([]);
    expect(wrapper.find('[role="alert"]').text()).toContain('valid email');
  });

  it('with no team, says so', async () => {
    store.state.profile = { role: 'team-manager' };
    const wrapper = await open(TeamManagerProfile);
    expect(wrapper.text()).toContain('No team or club assigned');
    expect(wrapper.text()).toContain('No Assignment');
  });
});

describe('player', () => {
  beforeEach(() => {
    store.state.profile = {
      role: 'team-player',
      first_name: 'Sam',
      display_name: 'Sammy',
      hometown: 'Boston',
      telegram_handle: '@sam',
      positions: '["ST"]',
      team: TEAM,
    };
    answers['/api/auth/profile/history'] = {
      history: [{ id: 1, is_current: true, season_id: 7, age_group_id: 3 }],
    };
    answers['/api/me/player-stats'] = {
      linked: true,
      stats: { games_played: 0, total_goals: 0 },
    };
  });

  it('never shows zeroes for a season nobody recorded', async () => {
    const wrapper = await open(PlayerProfile);
    expect(wrapper.find('[data-testid="my-stats"]').exists()).toBe(false);
    expect(wrapper.text()).toContain('No individual stats available yet.');
  });

  it('shows recorded stats', async () => {
    answers['/api/me/player-stats'].stats = {
      games_played: 4,
      games_started: 3,
      total_minutes: 250,
      total_goals: 2,
    };
    const wrapper = await open(PlayerProfile);
    expect(wrapper.find('[data-testid="my-stats"]').text()).toContain('250');
  });

  it('Edit Info opens on what is stored and sends only what changed', async () => {
    const wrapper = await open(PlayerProfile);
    await button(wrapper, 'Edit Info').trigger('click');
    const field = name => wrapper.find(`input[id$="-${name}"]`);
    expect(field('telegram_handle').element.value).toBe('@sam');

    await field('hometown').setValue('');
    await button(wrapper, 'Done').trigger('click');
    await flushPromises();
    // '' clears it; null would be ignored.
    expect(puts()).toEqual([['auth/profile/customization', { hometown: '' }]]);
  });
});

describe('admin', () => {
  beforeEach(() => {
    store.state.profile = { role: 'admin', username: 'tom' };
    answers['/api/auth/users'] = [
      { id: 'a', username: 'tom', role: 'admin' },
      { id: 'b', username: 'coach', role: 'team_manager' },
      { id: 'c', username: 'boss', role: 'club_manager' },
    ];
  });

  it('counts roles in both spellings, and opens the admin tab', async () => {
    const wrapper = await open(AdminProfile);
    expect(wrapper.text()).toMatch(/1\s*Team Managers/);
    await wrapper.find('[data-testid="open-admin"]').trigger('click');
    expect(wrapper.emitted('switch-tab')).toEqual([['admin']]);
  });

  it('edits one account, sending only what changed', async () => {
    const wrapper = await open(AdminProfile);
    await wrapper.find('[data-testid="toggle-users"]').trigger('click');
    const row = wrapper.findAll('[data-testid="user-row"]')[2];
    // A role the list does not offer is still shown.
    expect(row.find('select').element.value).toBe('club_manager');

    await button(row, 'Edit').trigger('click');
    const username = () => wrapper.find('input[id$="-username"]');
    await username().setValue('no spaces');
    expect(
      button(wrapper, 'Save Changes').attributes('disabled')
    ).toBeDefined();
    await username().setValue('the_boss');
    await button(wrapper, 'Save Changes').trigger('click');
    await flushPromises();
    expect(puts()).toEqual([
      ['auth/users/profile', { user_id: 'c', username: 'the_boss' }],
    ]);
  });

  it('changes a role', async () => {
    const wrapper = await open(AdminProfile);
    await wrapper.find('[data-testid="toggle-users"]').trigger('click');
    await wrapper.find('select').setValue('team-fan');
    await flushPromises();
    expect(puts()).toEqual([
      ['auth/users/role', { user_id: 'a', role: 'team-fan' }],
    ]);
  });
});
