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
  answers = {
    club: CLUB,
    squad: SQUAD,
    matches: [],
    current: [],
    teams: [],
    lineup: null,
    stats: [],
  };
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
    if (url.includes('/usual-lineup')) return { lineup: give(answers.lineup) };
    if (url.includes('/stats')) return { players: give(answers.stats) };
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
    expect(cards.map(c => c.find('h4').text())).toEqual(['Sam O', 'Gabe You']);
    for (const card of cards) {
      await card.find('[data-testid="squad-flip"]').trigger('click');
    }
    const profileOf = card => card.find('[data-testid="squad-open"]');
    expect(profileOf(cards[0]).exists()).toBe(false);
    await profileOf(cards[1]).trigger('click');
    expect(w.emitted('viewPlayer')).toEqual([[{ id: 'u1' }]]);
  });

  describe('card backs (SB-2223)', () => {
    const row = (player_id, games_played, games_started, total_goals) => ({
      player_id,
      games_played,
      games_started,
      total_goals,
      total_assists: 0,
    });
    const turn = async (w, i = 0) => {
      await w.findAll('[data-testid="squad-flip"]')[i].trigger('click');
      await flushPromises();
      return w.findAll('[data-testid="squad-back"]')[i];
    };

    it('asks for stats once, on the first card turned', async () => {
      answers.stats = [row(1, 12, 9, 3), row(2, 10, 0, 0)];
      const w = await open();
      expect(asked('/stats')).toEqual([]);

      const back = await turn(w);
      await turn(w, 1);
      expect(asked('/stats')).toEqual([
        'http://test/api/teams/19/stats?season_id=7&age_group_id=3',
      ]);
      // Nobody has an assist, so assists are not being recorded: never 0.
      expect(back.findAll('dd').map(d => d.text())).toEqual([
        '12',
        '9',
        '3',
        '—',
      ]);
      expect(back.attributes('inert')).toBeUndefined();
    });

    it('says so when nothing is recorded, and shows no zeros', async () => {
      answers.stats = [row(1, 0, 0, 0)];
      const back = await turn(await open());
      expect(back.text()).toContain('No stats recorded yet');
      expect(back.text()).not.toMatch(/\b0\b/);
    });

    it('says a failed read failed, and asks again next time', async () => {
      answers.stats = fail;
      const w = await open();
      expect((await turn(w)).text()).toContain("couldn't load");
      answers.stats = [row(2, 4, 4, 1)];
      expect((await turn(w, 1)).find('dd').text()).toBe('4');
    });
  });

  describe('pitch (SB-2223)', () => {
    const CODES = ['GK', 'LB', 'LCB', 'RCB', 'RB', 'CDM'];
    const lineup = {
      formation: '4-3-3',
      matches: 17,
      positions: CODES.map((position, i) => ({
        position,
        player_id: i + 1,
        starts: 17 - i,
      })),
    };
    beforeEach(() => {
      answers.squad = CODES.map((_, i) => entry(i + 1, i + 1, `P${i + 1}`));
    });

    it('offers the pitch, which has its own address', async () => {
      answers.lineup = lineup;
      const w = await open();
      await w.find('[data-testid="show-pitch"]').trigger('click');
      expect(w.emitted('navigate')[0][0]).toMatchObject({ view: 'pitch' });

      await w.setProps({ view: 'pitch' });
      expect(w.find('[data-testid="squad-card"]').exists()).toBe(false);
      const slots = w.findAll('[data-testid="pitch-slot"]');
      expect(slots).toHaveLength(11);
      expect(slots[0].text()).toContain('17 starts');
      expect(slots.at(-1).text()).toContain('Nobody yet');
      expect(w.find('figcaption').text()).toContain('17 saved lineups');
    });

    it.each([
      ['nobody saved a lineup', null],
      ['the lineups could not be read', fail],
      [
        'fewer than half the positions are known',
        { ...lineup, positions: lineup.positions.slice(0, 5) },
      ],
    ])('shows cards, and no pitch button, when %s', async (_, answer) => {
      answers.lineup = answer;
      const w = await open({ view: 'pitch' });
      expect(w.find('[data-testid="show-pitch"]').exists()).toBe(false);
      expect(w.findAll('[data-testid="squad-card"]')).toHaveLength(6);
    });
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
    expect(w.findAll('.club-chips > *').map(c => c.text())).toEqual(['W']);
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
