/** Kick-off and full-time warnings for the scorer (SB-2204). */
import { describe, it, expect, vi, beforeEach } from 'vitest';
import { config, flushPromises, mount } from '@vue/test-utils';

const { apiRequest, route } = vi.hoisted(() => ({
  apiRequest: vi.fn(),
  route: { hash: '' },
}));
vi.mock('@/stores/auth', () => ({
  useAuthStore: () => ({
    state: { user: { id: 'me' } },
    isAuthenticated: { value: true },
    isAdmin: { value: true },
    apiRequest,
  }),
}));
vi.mock('@/config/api', () => ({ getApiBaseUrl: () => 'http://api' }));
vi.mock('vue-router', () => ({ useRoute: () => route }));

import MatchChecks from '@/components/live/MatchChecks.vue';
import LiveAdminControls from '@/components/live/LiveAdminControls.vue';
import PostMatchEditor from '@/components/PostMatchEditor.vue';

config.global.stubs = { teleport: true };

const IFA = 19;
const warning = (code, message, players = [], team_id = IFA) => ({
  code,
  message,
  players,
  team_id,
  team_name: team_id === IFA ? 'IFA' : 'AC River',
});
const short = warning('short_lineup', 'Only 10 of 11 players in the lineup.');
const missing = warning('no_minutes', 'No minutes recorded for:', [
  { player_id: 364, jersey_number: 31, name: 'Cole R' },
  { player_id: 9, jersey_number: 9, name: '#9' },
]);

let warnings;
beforeEach(() => {
  route.hash = '';
  warnings = [];
  apiRequest.mockReset();
  apiRequest.mockImplementation(async url =>
    url.endsWith('/checks') ? { stage: 'kickoff', warnings } : {}
  );
  vi.spyOn(console, 'error').mockImplementation(() => {});
});
const checkCalls = () =>
  apiRequest.mock.calls.filter(([url]) => url.endsWith('/checks')).length;
const get = (w, id) => w.find(`[data-testid="${id}"]`);

describe('MatchChecks', () => {
  it('shows nothing when there is nothing to say', async () => {
    const w = mount(MatchChecks, { props: { matchId: 7 } });
    await flushPromises();
    expect(apiRequest).toHaveBeenCalledWith('http://api/api/matches/7/checks');
    expect(w.text()).toBe('');
  });

  it('groups by team and names the players', async () => {
    warnings = [short, missing, warning('no_keeper', 'No keeper.', [], 2)];
    const w = mount(MatchChecks, { props: { matchId: 7, fixLabel: 'Fix' } });
    await flushPromises();
    expect(w.findAll('h4').map(h => h.text())).toEqual(['IFA', 'AC River']);
    expect(get(w, 'check-no_minutes').text()).toMatch(/#31 Cole R, #9$/);
    await w.findAll('[data-testid="checks-fix"]')[1].trigger('click');
    expect(w.emitted('fix')).toEqual([[2]]);
  });

  it('a failed check says so and can be retried', async () => {
    apiRequest.mockRejectedValueOnce(new Error('offline'));
    const w = mount(MatchChecks, { props: { matchId: 7 } });
    await flushPromises();
    expect(get(w, 'checks-failed').exists()).toBe(true);
    warnings = [short];
    await get(w, 'checks-failed').find('button').trigger('click');
    await flushPromises();
    expect(get(w, 'check-short_lineup').exists()).toBe(true);
  });
});

describe('LiveAdminControls checks', () => {
  const mountControls = matchPeriod =>
    mount(LiveAdminControls, {
      props: {
        matchState: { match_id: 7, home_team_id: IFA, away_team_id: 2 },
        matchPeriod,
      },
    });

  it('warns before kick-off and still lets the match start', async () => {
    warnings = [short];
    const w = mountControls('Not Started');
    expect(checkCalls()).toBe(0);
    await w.find('[data-testid="start-match"]').trigger('click');
    await flushPromises();
    expect(get(w, 'check-short_lineup').exists()).toBe(true);
    const start = get(w, 'confirm-start-match');
    expect(start.text()).toBe('Start anyway');
    await start.trigger('click');
    expect(w.emitted('update-clock')[0][0].action).toBe('start_first_half');
  });

  it('starts as before when all is well, or the check fails', async () => {
    apiRequest.mockRejectedValueOnce(new Error('offline'));
    const w = mountControls('Not Started');
    await w.find('[data-testid="start-match"]').trigger('click');
    await flushPromises();
    const start = get(w, 'confirm-start-match');
    expect(start.text()).toBe('Start Match');
    expect(start.attributes('disabled')).toBeUndefined();
  });

  it('lists who has no minutes at full time, not before', async () => {
    warnings = [missing];
    const w = mountControls('2nd Half');
    await flushPromises();
    expect(checkCalls()).toBe(0);
    await w.setProps({ matchPeriod: 'Full Time' });
    await flushPromises();
    await get(w, 'checks-fix').trigger('click');
    expect(w.emitted('open-stats')).toHaveLength(1);
  });
});

describe('PostMatchEditor checks', () => {
  const mountEditor = () =>
    mount(PostMatchEditor, {
      props: {
        matchId: 7,
        match: {
          home_team_id: 2,
          away_team_id: IFA,
          home_team_name: 'AC River',
          away_team_name: 'IFA',
          season_id: 184,
          age_group_id: 3,
        },
      },
      global: { stubs: { TeamStatsPanel: true } },
    });

  it('opens the stats on the team to correct, and re-checks on save', async () => {
    warnings = [missing];
    const w = mountEditor();
    await flushPromises();
    await get(w, 'checks-fix').trigger('click');
    await flushPromises();
    expect(w.vm.showSection).toBe(true);
    expect(w.vm.activeTab).toBe('away');

    warnings = [];
    await w.vm.handleSaveStats(IFA, []);
    await flushPromises();
    expect(checkCalls()).toBe(2);
    expect(get(w, 'match-checks').exists()).toBe(false);
  });

  it('opens itself when the live scorer links to it', async () => {
    route.hash = '#match-stats';
    const w = mountEditor();
    await flushPromises();
    expect(w.vm.showSection).toBe(true);
  });
});
