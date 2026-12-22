/**
 * The Fixtures page asks for its matches once per query (SB-2282).
 *
 * Start-up sets the age group, season and tab, and each of those used to have
 * its own watcher that fetched again: three `/api/matches` requests per load,
 * the last to land winning. One watcher over the query now fetches only when
 * the query changes, and only the newest response is applied.
 */
import { describe, it, expect, vi, beforeEach } from 'vitest';
import { mount, flushPromises } from '@vue/test-utils';
import { createMemoryHistory } from 'vue-router';
import MatchesView from '@/components/MatchesView.vue';
import { createAppRouter } from '@/router';
import {
  createMockAuthStore,
  createTeamManagerAuthStore,
  createMockAgeGroups,
  createMockSeasons,
  createMockMatchTypes,
  createMockLeagues,
  createMockClubs,
  createMockTeams,
  createMockMatch,
} from '../helpers/matchFactories';

let mockAuthStore;
vi.mock('@/stores/auth', () => ({ useAuthStore: () => mockAuthStore }));
vi.mock('@/config/api', () => ({
  getApiBaseUrl: () => 'http://localhost:8000',
}));
vi.mock('@/composables/useMatchRealtime', () => ({
  subscribeToMatch: vi.fn(() => ({
    unsubscribe: vi.fn(),
    isConnected: () => false,
  })),
}));

// The schedule queries: all matches for a week, or one team's season.
const isMatchesQuery = url => /\/api\/matches(\/team\/\d+)?\?/.test(url);

const stubApi = (matchesFor = () => []) => {
  mockAuthStore.apiRequest = vi.fn(url => {
    if (url.includes('/api/age-groups'))
      return Promise.resolve(createMockAgeGroups());
    if (url.includes('/api/seasons'))
      return Promise.resolve(createMockSeasons());
    if (url.includes('/api/match-types'))
      return Promise.resolve(createMockMatchTypes());
    if (url.includes('/api/leagues'))
      return Promise.resolve(createMockLeagues());
    if (url.includes('/api/clubs')) return Promise.resolve(createMockClubs());
    if (url.includes('/api/teams')) return Promise.resolve(createMockTeams());
    if (url.includes('/api/motw')) return Promise.resolve({ motw: null });
    if (isMatchesQuery(url)) return matchesFor(url);
    return Promise.resolve([]);
  });
};

const matchRequests = () =>
  mockAuthStore.apiRequest.mock.calls
    .map(([url]) => url)
    .filter(isMatchesQuery);

const mountMatches = (props = {}) =>
  mount(MatchesView, {
    props,
    global: {
      plugins: [createAppRouter(createMemoryHistory())],
      stubs: { MatchDetailView: true, MatchEditModal: true },
    },
  });

beforeEach(() => {
  vi.clearAllMocks();
  window.localStorage.clear();
  mockAuthStore = createMockAuthStore();
  stubApi();
});

describe('Fixtures page — one request per query (SB-2282)', () => {
  it('a cold load requests matches once', async () => {
    mountMatches();
    await flushPromises();
    expect(matchRequests()).toHaveLength(1);
  });

  it('a linked load to a team requests matches once', async () => {
    mountMatches({
      filterKey: 1,
      initialAgeGroupId: 3,
      initialClubId: 1,
      initialTeamId: 1,
    });
    await flushPromises();
    expect(matchRequests()).toHaveLength(1);
  });

  it('a load on remembered filters requests matches once', async () => {
    const first = mountMatches();
    await flushPromises();
    first.vm.selectAgeGroup(3);
    await flushPromises();
    first.unmount();

    mockAuthStore.apiRequest.mockClear();
    mountMatches();
    await flushPromises();
    expect(matchRequests()).toHaveLength(1);
  });

  it('a team manager’s load, which picks their team, requests matches once', async () => {
    mockAuthStore = createTeamManagerAuthStore();
    stubApi();
    mountMatches();
    await flushPromises();
    expect(matchRequests()).toHaveLength(1);
  });

  it('changing a filter afterwards requests exactly once', async () => {
    const wrapper = mountMatches();
    await flushPromises();
    mockAuthStore.apiRequest.mockClear();

    wrapper.vm.selectAgeGroup(3);
    await flushPromises();
    expect(matchRequests()).toHaveLength(1);

    wrapper.vm.weekOffset = -1;
    await flushPromises();
    expect(matchRequests()).toHaveLength(2);
  });

  it('a slow, older response does not overwrite a newer one', async () => {
    const wrapper = mountMatches();
    await flushPromises();

    let releaseOld;
    const old = createMockMatch({ id: 1 });
    const fresh = createMockMatch({ id: 2 });
    stubApi(url =>
      url.includes('start_date') && wrapper.vm.weekOffset === -1
        ? Promise.resolve([fresh])
        : new Promise(resolve => {
            releaseOld = () => resolve([old]);
          })
    );

    wrapper.vm.selectAgeGroup(3); // older request, still in flight
    await flushPromises();
    wrapper.vm.weekOffset = -1; // newer request, answered at once
    await flushPromises();
    releaseOld();
    await flushPromises();

    const shown = [
      ...wrapper.vm.homegrownMatches,
      ...wrapper.vm.academyMatches,
      ...wrapper.vm.otherMatches,
    ].map(m => m.id);
    expect(shown).toEqual([2]);
  });
});
