/**
 * TournamentLargeBracket.vue — knockout brackets of a large tournament
 * (SB-1986).
 *
 * Lists the brackets from /brackets, opens the viewer's team's bracket (else
 * the list view's age, else the first), loads only that bracket's matches,
 * and tints the team's path. No bracket is said in words.
 */

import { describe, it, expect, vi, beforeEach } from 'vitest';
import { flushPromises, mount } from '@vue/test-utils';

const apiRequest = vi.fn();
vi.mock('@/stores/auth', () => ({
  useAuthStore: () => ({ apiRequest }),
}));
vi.mock('@/config/api', () => ({
  getApiBaseUrl: () => 'http://test.example',
}));

import TournamentLargeBracket from '@/components/TournamentLargeBracket.vue';
import { pickBracket, pickBracketAge } from '@/utils/tournamentBrackets';

const U16 = { id: 4, name: 'U16' };
const U17 = { id: 5, name: 'U17' };
const AGES = [U16, U17];

const BRACKETS = [
  { age_group_id: 4, group: 'GA Cup Qualifier Bracket A', team_ids: [40, 41] },
  { age_group_id: 4, group: 'GA Cup Qualifier Bracket B', team_ids: [19, 42] },
  { age_group_id: 5, group: 'AD · Cup Bracket A', team_ids: [1, 2, 3, 4] },
  { age_group_id: 5, group: 'AD · Cup Bracket B', team_ids: [5, 6] },
];

const team = (id, name) => ({ id, name });
const match = (id, round, home, away, over = {}) => ({
  id,
  tournament_round: round,
  tournament_group: 'AD · Cup Bracket A',
  home_team: home,
  away_team: away,
  home_score: 1,
  away_score: 0,
  match_status: 'completed',
  match_date: '2026-12-03',
  ...over,
});

const SF_FINAL = [
  match(1, 'semifinal', team(1, 'Alpha'), team(2, 'Bravo')),
  match(2, 'semifinal', team(3, 'Charlie'), team(4, 'Delta')),
  match(3, 'final', team(1, 'Alpha'), team(3, 'Charlie'), {
    home_score: null,
    away_score: null,
    match_status: 'scheduled',
  }),
];

const route = ({ brackets = BRACKETS, matches = SF_FINAL } = {}) =>
  apiRequest.mockImplementation(url => {
    const u = new URL(url);
    if (u.pathname.endsWith('/brackets')) return Promise.resolve({ brackets });
    if (u.pathname.endsWith('/matches'))
      return Promise.resolve({ matches, total: matches.length });
    return Promise.reject(new Error('unexpected ' + url));
  });

const matchCalls = () =>
  apiRequest.mock.calls
    .map(([url]) => new URL(url))
    .filter(u => u.pathname.endsWith('/matches'));

const mountIt = (props = {}) =>
  mount(TournamentLargeBracket, {
    props: { tournamentId: 9, ageGroups: AGES, ...props },
  });

beforeEach(() => {
  apiRequest.mockReset();
  route();
});

describe('TournamentLargeBracket', () => {
  it("opens the viewer's team's bracket and loads only it", async () => {
    const w = mountIt({ myTeamId: 19, initialAgeGroupId: 5 });
    await flushPromises();
    const params = matchCalls().at(-1).searchParams;
    expect(params.get('age_group_id')).toBe('4');
    expect(params.get('group')).toBe('GA Cup Qualifier Bracket B');
    const active = w.find(
      '[data-testid="large-bracket-group"][aria-pressed="true"]'
    );
    expect(active.text()).toContain('Yours');
  });

  it("without a team, opens the list view's age", async () => {
    mountIt({ initialAgeGroupId: 5 });
    await flushPromises();
    const params = matchCalls().at(-1).searchParams;
    expect(params.get('age_group_id')).toBe('5');
    expect(params.get('group')).toBe('AD · Cup Bracket A');
  });

  it('switches bracket and age', async () => {
    const w = mountIt({ initialAgeGroupId: 5 });
    await flushPromises();
    await w.find('[data-group="AD · Cup Bracket B"]').trigger('click');
    await flushPromises();
    expect(matchCalls().at(-1).searchParams.get('group')).toBe(
      'AD · Cup Bracket B'
    );
    const u16 = w
      .findAll('[data-testid="large-bracket-age"]')
      .find(b => b.text() === 'U16');
    await u16.trigger('click');
    await flushPromises();
    expect(matchCalls().at(-1).searchParams.get('group')).toBe(
      'GA Cup Qualifier Bracket A'
    );
  });

  it("tints the team's path in every round it played", async () => {
    const w = mountIt({ myTeamId: 1, initialAgeGroupId: 5 });
    await flushPromises();
    const mine = w.findAll('[data-mine="true"]');
    // Alpha's semifinal and the final.
    expect(mine).toHaveLength(2);
    expect(w.text()).toContain('Alpha');
  });

  it('emits the clicked match', async () => {
    const w = mountIt({ initialAgeGroupId: 5 });
    await flushPromises();
    await w.find('[data-motd]').trigger('click');
    expect(w.emitted('select-match')).toBeTruthy();
  });

  it('says so when there are no brackets', async () => {
    route({ brackets: [] });
    const w = mountIt();
    await flushPromises();
    expect(w.find('[data-testid="large-bracket-none"]').exists()).toBe(true);
    expect(matchCalls()).toHaveLength(0);
  });

  it('offers a retry when the list fails', async () => {
    apiRequest.mockRejectedValueOnce(new Error('down'));
    const w = mountIt();
    await flushPromises();
    expect(w.find('[data-testid="large-bracket-error"]').exists()).toBe(true);
    await w.find('[data-testid="large-bracket-error"] button').trigger('click');
    await flushPromises();
    expect(w.find('[data-testid="large-bracket-group"]').exists()).toBe(true);
  });
});

describe('tournamentBrackets utils', () => {
  it("picks the team's age first, then the list age, then the first", () => {
    expect(pickBracketAge(BRACKETS, [4, 5], 5, 19)).toBe(4);
    expect(pickBracketAge(BRACKETS, [4, 5], 5, null)).toBe(5);
    expect(pickBracketAge(BRACKETS, [4, 5], 3, null)).toBe(4);
    expect(pickBracketAge([], [4, 5], 5, 19)).toBeNull();
  });

  it("picks the team's bracket, else the first", () => {
    const u17 = BRACKETS.filter(b => b.age_group_id === 5);
    expect(pickBracket(u17, 6).group).toBe('AD · Cup Bracket B');
    expect(pickBracket(u17, 99).group).toBe('AD · Cup Bracket A');
    expect(pickBracket([], 1)).toBeNull();
  });

  it('offers Share once the bracket is on screen (SB-2088)', async () => {
    const w = mountIt({
      initialAgeGroupId: 5,
      tournamentName: '2026 MLS NEXT Fest',
    });
    await flushPromises();
    const share = w.find('[data-testid="large-bracket-share"]');
    expect(share.exists()).toBe(true);
    await share.trigger('click');
    const modal = w.findComponent({ name: 'IgBracketModal' });
    expect(modal.props()).toMatchObject({
      open: true,
      subject: 'U17 · AD · Cup Bracket A',
      fileName: 'u17-ad-cup-bracket-a.png',
      tournamentId: 9,
      ageGroupId: 5,
      group: 'AD · Cup Bracket A',
    });
    expect(modal.props('card').tournamentName).toBe('2026 MLS NEXT Fest');
  });

  it('no Share for a bracket that would not load', async () => {
    route({ matches: [] });
    const w = mountIt({ initialAgeGroupId: 5 });
    await flushPromises();
    expect(w.find('[data-testid="large-bracket-share"]').exists()).toBe(false);
  });
});
