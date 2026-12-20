import { beforeEach, describe, expect, it, vi } from 'vitest';
import { flushPromises, mount } from '@vue/test-utils';

const apiRequest = vi.fn();
let store;
vi.mock('@/stores/auth', () => ({ useAuthStore: () => store }));
vi.mock('@/config/api', () => ({ getApiBaseUrl: () => '' }));

import PlayoffBracket from '@/components/PlayoffBracket.vue';

const signedIn = (over = {}) => ({
  apiRequest,
  isAuthenticated: { value: true },
  isAdmin: { value: false },
  isTeamManager: { value: false },
  isClubManager: { value: false },
  userTeamId: { value: null },
  userClubId: { value: null },
  ...over,
});

const SLOTS = [
  {
    id: 1,
    bracket_tier: 'Gold',
    round: 'quarterfinal',
    bracket_position: 1,
    match_id: 501,
    match_status: 'scheduled',
    match_date: '2026-06-13',
    home_team_id: 1,
    away_team_id: 2,
    home_team_name: 'IFA',
    away_team_name: 'Bayside',
    home_seed: 1,
    away_seed: 8,
    home_score: null,
    away_score: null,
  },
  {
    id: 2,
    bracket_tier: 'Gold',
    round: 'semifinal',
    bracket_position: 1,
    match_id: 502,
    match_status: 'completed',
    match_date: '2026-06-14',
    home_team_id: 3,
    away_team_id: 4,
    home_team_name: 'NEFC',
    away_team_name: 'Seacoast',
    home_score: 2,
    away_score: 0,
  },
  {
    id: 3,
    bracket_tier: 'Gold',
    round: 'final',
    bracket_position: 1,
    match_id: null,
    match_status: null,
  },
];

const mountBracket = async () => {
  const w = mount(PlayoffBracket, {
    props: { leagueId: 1, seasonId: 2, ageGroupId: 3 },
  });
  await flushPromises();
  return w;
};
const button = (w, text) => w.findAll('button').find(b => b.text() === text);
const writes = () =>
  apiRequest.mock.calls
    .filter(([, options]) => options.method !== 'GET')
    .map(([url, o]) => [url, o.method, JSON.parse(o.body)]);

describe('PlayoffBracket', () => {
  beforeEach(() => {
    store = signedIn();
    apiRequest.mockReset();
    apiRequest.mockResolvedValue(SLOTS);
  });

  it('shows every round with its teams, and TBD where none is known', async () => {
    const w = await mountBracket();
    expect(w.findAll('h4').map(h => h.text())).toEqual([
      'Quarter-finals',
      'Semi-finals',
      'Final',
    ]);
    const [quarter, semi, final] = w.findAll('[data-testid="playoff-matchup"]');
    expect(quarter.text()).toContain('IFA');
    expect(semi.get('[data-testid="playoff-home"]').text()).toContain('2');
    expect(final.text()).toContain('TBD');
    expect(final.text()).not.toContain('0');
  });

  it('has no controls for someone who manages neither side', async () => {
    const w = await mountBracket();
    expect(w.findAll('button')).toHaveLength(0);
  });

  it('a manager moves their own kick-off', async () => {
    store = signedIn({
      isTeamManager: { value: true },
      userTeamId: { value: 1 },
    });
    const w = await mountBracket();
    expect(w.findAll('button')).toHaveLength(1);
    await w.get('button').trigger('click');
    expect(w.get('[data-testid="playoff-date"]').element.value).toBe(
      '2026-06-13'
    );
    await w.get('[data-testid="playoff-date"]').setValue('2026-06-20');
    await w.get('[data-testid="playoff-time"]').setValue('10:30');
    await button(w, 'Save').trigger('click');
    await flushPromises();
    expect(writes()).toEqual([
      [
        '/api/matches/501',
        'PATCH',
        {
          match_date: '2026-06-20',
          scheduled_kickoff: new Date('2026-06-20T10:30').toISOString(),
        },
      ],
    ]);
    expect(w.find('[data-testid="playoff-date"]').exists()).toBe(false);
  });

  it('a manager declares a forfeit only after naming the team', async () => {
    store = signedIn({
      isTeamManager: { value: true },
      userTeamId: { value: 1 },
    });
    const w = await mountBracket();
    await w.get('button').trigger('click');
    await button(w, 'Declare Forfeit...').trigger('click');
    expect(button(w, 'Confirm Forfeit').element.disabled).toBe(true);
    await w.findAll('input[type="radio"]')[1].setValue();
    await button(w, 'Confirm Forfeit').trigger('click');
    await flushPromises();
    expect(writes()).toEqual([
      ['/api/playoffs/forfeit', 'POST', { slot_id: 1, forfeit_team_id: 2 }],
    ]);
  });

  it('an admin sends a winner through on the admin endpoint', async () => {
    store = signedIn({ isAdmin: { value: true } });
    const w = await mountBracket();
    await button(w, '➡️ Advance').trigger('click');
    await flushPromises();
    expect(writes()).toEqual([
      ['/api/admin/playoffs/advance', 'POST', { slot_id: 2 }],
    ]);
  });

  it('says so when there is no bracket', async () => {
    apiRequest.mockResolvedValue([]);
    const w = await mountBracket();
    expect(w.text()).toContain('No play-off bracket available.');
  });
});
