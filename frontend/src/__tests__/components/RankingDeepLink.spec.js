/**
 * `/ranking?age=&league=` at the App level (SB-1933).
 *
 * Signed in, the link opens the Rating tab's Leaderboards on that age group
 * and league; values the panel does not offer are ignored. Signed out it
 * goes through the login prompt and comes back to the same link, including
 * across the Google sign-in round trip. Harness follows
 * TournamentDeepLink.spec.js; history writes are faked to update both the
 * pathname and the query of the plain-object window.location.
 */

import { mountWithRouter } from '../helpers/mountWithRouter';
import { describe, it, expect, beforeEach, afterEach, vi } from 'vitest';
import { flushPromises } from '@vue/test-utils';
import { reactive, ref } from 'vue';

let mockAuthStore;
vi.mock('@/stores/auth', () => ({ useAuthStore: () => mockAuthStore }));
vi.mock('@/config/api', () => ({
  getApiBaseUrl: () => 'http://localhost:8000',
}));
vi.mock('@/faro', () => ({
  recordPageView: vi.fn(),
  recordInviteRequest: vi.fn(),
  recordHttpRequest: vi.fn(),
}));
vi.mock('@/composables/usePwaUpdate', () => ({ usePwaUpdate: () => ({}) }));
vi.mock('@/composables/useNotificationSetup', () => ({
  openSetupGuide: vi.fn(),
  useNotificationSetup: () => ({
    ensureFollowsLoaded: vi.fn(),
    shouldPromptUnprompted: { value: false },
    open: vi.fn(),
  }),
}));

const STUBS = {
  teleport: true, // the dialogs, kept in the tree
  AuthNav: true,
  VersionFooter: true,
  InstallBanner: true,
  NotificationSetupGuide: true,
  OfflineIndicator: true,
  UpdateAvailablePrompt: true,
  LeagueTable: true,
  MatchesView: true,
  LandingPreview: true,
  MatchDetailView: true,
  LoginForm: { template: '<div data-testid="login-form-stub" />' },
};

const LEADERBOARDS = {
  league: 'Homegrown',
  age_group: { id: 5, name: 'U17' },
  season: { id: 4, name: '2026-2027' },
  boards: [],
  unranked: [],
  unranked_count: 0,
  reason: 'Nothing played yet',
};

const routeApi = url => {
  const path = new URL(url).pathname;
  if (path === '/api/leaderboards') return Promise.resolve(LEADERBOARDS);
  if (path === '/api/ai/status') return Promise.resolve({ enabled: false });
  return Promise.resolve([]);
};
const apiRequest = vi.fn(routeApi);

// Reactive, so signing in mid-test drives App's watchers as the real store.
const makeStore = ({ signedIn }) => {
  const session = signedIn ? { access_token: 'test-token' } : null;
  const store = {
    state: reactive({
      loading: false,
      error: null,
      user: signedIn ? { id: 1 } : null,
      session,
      profile: signedIn ? { role: 'team-fan' } : null,
    }),
    isAuthenticated: ref(signedIn),
    isAdmin: { value: false },
    isTeamManager: { value: false },
    isClubManager: { value: false },
    canBrowseAll: { value: false },
    userRole: { value: signedIn ? 'team-fan' : null },
    // Plain ids: TournamentMatchCenter unrefs these.
    userTeamId: null,
    userClubId: null,
    apiRequest,
    initialize: vi.fn(() => Promise.resolve()),
    handleOAuthCallback: vi.fn(),
    clearError: vi.fn(),
  };
  store.signIn = () => {
    store.state.user = { id: 1 };
    store.state.session = { access_token: 'test-token' };
    store.state.profile = { role: 'team-fan' };
    store.userRole.value = 'team-fan';
    store.isAuthenticated.value = true;
  };
  // Logout or an expired session: the session goes, and with it the tabs.
  store.signOut = () => {
    store.state.user = null;
    store.state.session = null;
    store.state.profile = null;
    store.userRole.value = null;
    store.isAuthenticated.value = false;
  };
  return store;
};

const setUrl = url => {
  const q = url.indexOf('?');
  window.location.pathname = q === -1 ? url : url.slice(0, q);
  window.location.search = q === -1 ? '' : url.slice(q);
};

const fakeHistory = () => {
  const set = (_s, _t, url) => setUrl(url);
  return {
    push: vi.spyOn(window.history, 'pushState').mockImplementation(set),
    replace: vi.spyOn(window.history, 'replaceState').mockImplementation(set),
  };
};

let wrapper = null;
// The app's router (SB-2168): the address bar is the route's.
let router = null;
const address = () => router.currentRoute.value.fullPath;

const mountApp = async (url, hash = '', stubs = {}) => {
  setUrl(url);
  window.location.hash = hash;
  const { default: App } = await import('@/App.vue');
  ({ wrapper, router } = await mountWithRouter(App, {
    path: window.location.pathname + (window.location.search || ''),
    global: { stubs: { ...STUBS, ...stubs } },
  }));
  await flushPromises();
  return wrapper;
};

const leaderboardRequests = () =>
  apiRequest.mock.calls
    .map(([url]) => url)
    .filter(url => url.includes('/api/leaderboards'))
    .map(url => new URL(url).searchParams);
const activeTab = w =>
  w
    .findAll('nav[aria-label="Tabs"] button')
    .find(b => b.classes().includes('border-brand-500'))
    ?.text();
const selected = (w, testid) =>
  w.find(`[data-testid="${testid}"]`).attributes('aria-pressed') === 'true';

describe('a ranking link', () => {
  beforeEach(() => {
    vi.resetModules();
    apiRequest.mockClear();
    apiRequest.mockImplementation(routeApi);
    global.fetch = vi.fn(() =>
      Promise.resolve({ ok: true, json: () => Promise.resolve({}) })
    );
    window.sessionStorage.clear();
    fakeHistory();
  });

  afterEach(() => {
    if (wrapper) wrapper.unmount();
    wrapper = null;
    vi.restoreAllMocks();
    delete window.location.pathname;
    delete window.location.hash;
    window.location.search = '';
    window.sessionStorage.clear();
  });

  it('signed in, opens the Rating tab on that age group and league', async () => {
    mockAuthStore = makeStore({ signedIn: true });
    const w = await mountApp('/rating?age=U17&league=Homegrown');

    expect(activeTab(w)).toBe('Rating');
    await vi.waitFor(() =>
      expect(w.find('[data-testid="leaderboards-panel"]').exists()).toBe(true)
    );
    expect(selected(w, 'age-group-U17')).toBe(true);
    expect(selected(w, 'age-group-U15')).toBe(false);
    expect(selected(w, 'league-Homegrown')).toBe(true);
    const [params] = leaderboardRequests();
    expect(params.get('age_group')).toBe('U17');
    expect(params.get('league')).toBe('Homegrown');
    // The link's own query stays in the address bar.
    expect(window.location.pathname).toBe('/rating');
    expect(window.location.search).toBe('?age=U17&league=Homegrown');
    expect(w.find('[data-testid="modal-overlay"]').exists()).toBe(false);
  });

  it('an old /ranking link opens the tab and moves the address to /rating (SB-2152)', async () => {
    mockAuthStore = makeStore({ signedIn: true });
    const w = await mountApp('/ranking?age=U17&league=Homegrown');

    expect(activeTab(w)).toBe('Rating');
    await vi.waitFor(() =>
      expect(w.find('[data-testid="leaderboards-panel"]').exists()).toBe(true)
    );
    expect(selected(w, 'age-group-U17')).toBe(true);
    expect(address()).toBe('/rating?age=U17&league=Homegrown');
  });

  it('takes an age group in any case', async () => {
    mockAuthStore = makeStore({ signedIn: true });
    const w = await mountApp('/rating?age=u19');
    await vi.waitFor(() =>
      expect(w.find('[data-testid="leaderboards-panel"]').exists()).toBe(true)
    );
    expect(selected(w, 'age-group-U19')).toBe(true);
  });

  it('ignores values the leaderboards do not offer', async () => {
    mockAuthStore = makeStore({ signedIn: true });
    const w = await mountApp('/rating?age=U99&league=Nonsense');

    expect(activeTab(w)).toBe('Rating');
    await vi.waitFor(() =>
      expect(w.find('[data-testid="leaderboards-panel"]').exists()).toBe(true)
    );
    expect(selected(w, 'age-group-U15')).toBe(true);
    expect(selected(w, 'league-Homegrown')).toBe(true);
    const [params] = leaderboardRequests();
    expect(params.get('age_group')).toBe('U15');
    expect(params.get('league')).toBe('Homegrown');
  });

  it('plain /rating opens the tab on the defaults', async () => {
    mockAuthStore = makeStore({ signedIn: true });
    const w = await mountApp('/rating');
    expect(activeTab(w)).toBe('Rating');
    await vi.waitFor(() => expect(leaderboardRequests()).toHaveLength(1));
    expect(leaderboardRequests()[0].get('age_group')).toBe('U15');
  });

  it('signed out, shows the login prompt, fetches nothing and keeps the link', async () => {
    mockAuthStore = makeStore({ signedIn: false });
    const w = await mountApp('/rating?age=U17&league=Homegrown');

    expect(w.find('[data-testid="modal-overlay"]').exists()).toBe(true);
    expect(w.find('[data-testid="login-form-stub"]').exists()).toBe(true);
    expect(w.find('[data-testid="ranking-view"]').exists()).toBe(false);
    expect(leaderboardRequests()).toHaveLength(0);
    expect(window.location.pathname).toBe('/rating');
    expect(window.sessionStorage.getItem('mt_return_path')).toBe(
      '/rating?age=U17&league=Homegrown'
    );
  });

  it('signing in from there lands on that board', async () => {
    mockAuthStore = makeStore({ signedIn: false });
    const w = await mountApp('/rating?age=U17&league=Homegrown');

    mockAuthStore.signIn();
    await flushPromises();

    expect(activeTab(w)).toBe('Rating');
    await vi.waitFor(() =>
      expect(w.find('[data-testid="leaderboards-panel"]').exists()).toBe(true)
    );
    expect(selected(w, 'age-group-U17')).toBe(true);
    expect(leaderboardRequests()[0].get('age_group')).toBe('U17');
    expect(window.sessionStorage.getItem('mt_return_path')).toBe(null);
  });

  it('the Google sign-in round trip returns to the same link', async () => {
    window.sessionStorage.setItem(
      'mt_return_path',
      '/rating?age=U17&league=Homegrown'
    );
    mockAuthStore = makeStore({ signedIn: false });
    mockAuthStore.handleOAuthCallback = vi.fn(async () => {
      mockAuthStore.signIn();
      return { success: true };
    });
    const w = await mountApp('/auth/callback', '#access_token=abc');

    expect(activeTab(w)).toBe('Rating');
    expect(address()).toBe('/rating?age=U17&league=Homegrown');
    await vi.waitFor(() =>
      expect(w.find('[data-testid="leaderboards-panel"]').exists()).toBe(true)
    );
    expect(selected(w, 'age-group-U17')).toBe(true);
    expect(window.sessionStorage.getItem('mt_return_path')).toBe(null);
  });

  it('a stored return path that only starts with /ranking is ignored', async () => {
    window.sessionStorage.setItem('mt_return_path', '/ratings-evil?age=U17');
    mockAuthStore = makeStore({ signedIn: false });
    mockAuthStore.handleOAuthCallback = vi.fn(async () => {
      mockAuthStore.signIn();
      return { success: true };
    });
    const w = await mountApp('/auth/callback', '#access_token=abc');

    expect(address()).toBe('/profile');
    expect(activeTab(w)).toBe('Profile');
  });

  it('the Rating tab sets /rating, and leaving it goes back to /', async () => {
    mockAuthStore = makeStore({ signedIn: true });
    const w = await mountApp('/');
    expect(activeTab(w)).toBe('Table');

    const tab = name =>
      w.findAll('nav[aria-label="Tabs"] button').find(b => b.text() === name);
    await tab('Rating').trigger('click');
    // The screen writes the filters it opened on into the address.
    await vi.waitFor(() =>
      expect(address()).toBe('/rating?age=U15&league=Homegrown')
    );
    expect(activeTab(w)).toBe('Rating');

    await tab('Table').trigger('click');
    await flushPromises();
    expect(activeTab(w)).toBe('Table');
    expect(address()).toBe('/');

    // Every tab change is a history entry now (SB-2168).
    router.back();
    await flushPromises();
    expect(activeTab(w)).toBe('Rating');
  });
});

describe('Back from a team opened in the Table (SB-2154)', () => {
  beforeEach(() => {
    vi.resetModules();
    apiRequest.mockClear();
    apiRequest.mockImplementation(routeApi);
    global.fetch = vi.fn(() =>
      Promise.resolve({ ok: true, json: () => Promise.resolve({}) })
    );
    window.sessionStorage.clear();
    fakeHistory();
  });

  afterEach(() => {
    if (wrapper) wrapper.unmount();
    wrapper = null;
    vi.restoreAllMocks();
    delete window.location.pathname;
    delete window.location.hash;
    window.location.search = '';
  });

  it('opens the team at /fixtures; Back returns to the Table, Forward to the team', async () => {
    mockAuthStore = makeStore({ signedIn: true });
    const w = await mountApp('/');
    expect(activeTab(w)).toBe('Table');

    w.findComponent({ name: 'LeagueTable' }).vm.$emit('navigate-to-team', {
      teamId: 42,
      ageGroupId: 3,
      divisionId: 9,
      matchTypeId: 'qualifying',
    });
    await flushPromises();
    expect(activeTab(w)).toBe('Fixtures');
    // The Table's competition carries (SB-2187); its conference never does (SB-1116).
    expect(address()).toBe('/fixtures?team=42&age=3&type=qualifying');

    router.back();
    await flushPromises();
    expect(activeTab(w)).toBe('Table');
    expect(address()).toBe('/');

    router.forward();
    await flushPromises();
    expect(activeTab(w)).toBe('Fixtures');
  });

  it('returns to the Rating tab at /rating when opened from there', async () => {
    mockAuthStore = makeStore({ signedIn: true });
    const w = await mountApp('/rating');
    expect(activeTab(w)).toBe('Rating');

    w.vm.handleNavigateToTeam({ teamId: 42 });
    await flushPromises();
    expect(activeTab(w)).toBe('Fixtures');

    router.back();
    // The screen writes the filters it opened on into the address.
    await vi.waitFor(() =>
      expect(address()).toBe('/rating?age=U15&league=Homegrown')
    );
    expect(activeTab(w)).toBe('Rating');
  });
});

describe('a route per tab (SB-2168)', () => {
  beforeEach(() => {
    vi.resetModules();
    apiRequest.mockClear();
    apiRequest.mockImplementation(routeApi);
    global.fetch = vi.fn(() =>
      Promise.resolve({ ok: true, json: () => Promise.resolve({}) })
    );
    window.sessionStorage.clear();
    fakeHistory();
  });

  afterEach(() => {
    if (wrapper) wrapper.unmount();
    wrapper = null;
    vi.restoreAllMocks();
    delete window.location.pathname;
    delete window.location.hash;
    window.location.search = '';
  });

  it('a /fixtures link opens the Fixtures tab', async () => {
    mockAuthStore = makeStore({ signedIn: true });
    const w = await mountApp('/fixtures');
    expect(activeTab(w)).toBe('Fixtures');
  });

  it('a reload keeps the tab: each tab click is its own address', async () => {
    mockAuthStore = makeStore({ signedIn: true });
    const w = await mountApp('/');
    const tab = name =>
      w.findAll('nav[aria-label="Tabs"] button').find(b => b.text() === name);
    await tab('Profile').trigger('click');
    await flushPromises();
    expect(address()).toBe('/profile');
    expect(activeTab(w)).toBe('Profile');
  });

  it.each([
    ['/admin', 'AdminPanel'],
    ['/add-fixture', 'MatchForm'],
    ['/chat', 'AiChat'],
    ['/live', 'LiveMatchView'],
  ])(
    'a fan typing %s sees the Table, not that tab',
    async (path, component) => {
      mockAuthStore = makeStore({ signedIn: true });
      const w = await mountApp(path);
      expect(activeTab(w)).toBe('Table');
      expect(w.findComponent({ name: component }).exists()).toBe(false);
    }
  );
});

describe('one sign-in check (SB-2169)', () => {
  beforeEach(() => {
    vi.resetModules();
    apiRequest.mockClear();
    apiRequest.mockImplementation(routeApi);
    global.fetch = vi.fn(() =>
      Promise.resolve({ ok: true, json: () => Promise.resolve({}) })
    );
    window.sessionStorage.clear();
    fakeHistory();
  });

  afterEach(() => {
    if (wrapper) wrapper.unmount();
    wrapper = null;
    vi.restoreAllMocks();
    delete window.location.pathname;
    delete window.location.hash;
    window.location.search = '';
    window.sessionStorage.clear();
  });

  const loginShown = w => w.find('[data-testid="login-form-stub"]').exists();

  it('signed out, any page that needs a login asks for one and keeps the address', async () => {
    mockAuthStore = makeStore({ signedIn: false });
    const w = await mountApp('/fixtures?team=5');

    expect(loginShown(w)).toBe(true);
    expect(address()).toBe('/fixtures?team=5');
    expect(w.findComponent({ name: 'MatchesView' }).exists()).toBe(false);
    expect(window.sessionStorage.getItem('mt_return_path')).toBe(
      '/fixtures?team=5'
    );
  });

  it('signed out, the home page does not', async () => {
    mockAuthStore = makeStore({ signedIn: false });
    const w = await mountApp('/');

    expect(loginShown(w)).toBe(false);
    expect(window.sessionStorage.getItem('mt_return_path')).toBe(null);
  });

  it('signing in there opens that page', async () => {
    mockAuthStore = makeStore({ signedIn: false });
    const w = await mountApp('/profile');
    mockAuthStore.signIn();
    await flushPromises();

    expect(activeTab(w)).toBe('Profile');
    expect(address()).toBe('/profile');
    expect(window.sessionStorage.getItem('mt_return_path')).toBe(null);
  });

  it('the Google round trip returns to any page, query and all', async () => {
    window.sessionStorage.setItem('mt_return_path', '/fixtures?team=5');
    mockAuthStore = makeStore({ signedIn: false });
    mockAuthStore.handleOAuthCallback = vi.fn(async () => {
      mockAuthStore.signIn();
      return { success: true };
    });
    const w = await mountApp('/auth/callback', '#access_token=abc');

    expect(address()).toBe('/fixtures?team=5');
    expect(activeTab(w)).toBe('Fixtures');
    expect(window.sessionStorage.getItem('mt_return_path')).toBe(null);
  });

  it('Back onto a page that needs a login, signed out, asks for one', async () => {
    mockAuthStore = makeStore({ signedIn: false });
    const w = await mountApp('/');
    await router.push('/rating');
    await flushPromises();

    expect(loginShown(w)).toBe(true);
    expect(activeTab(w)).toBeUndefined();
  });

  it('signing out on a page that needs a login goes home', async () => {
    mockAuthStore = makeStore({ signedIn: true });
    await mountApp('/fixtures');
    mockAuthStore.signOut();
    await flushPromises();

    expect(address()).toBe('/');
  });

  it('a password-reset link opens the form and leaves the address, invite kept', async () => {
    mockAuthStore = makeStore({ signedIn: false });
    const w = await mountApp('/?reset_token=secret&code=INV');

    expect(w.find('[data-testid="modal-overlay"]').exists()).toBe(true);
    expect(w.vm.resetToken).toBe('secret');
    expect(address()).toBe('/?code=INV');
    // Replaced, not pushed: Back cannot bring the token back.
    router.back();
    await flushPromises();
    expect(address()).not.toContain('reset_token');
  });

  it('an old push link opens the match at /matches/<id> (SB-2171)', async () => {
    mockAuthStore = makeStore({ signedIn: true });
    const w = await mountApp('/?matchId=501');

    expect(address()).toBe('/matches/501');
    expect(w.vm.openMatchId).toBe(501);
    expect(w.findComponent({ name: 'MatchDetailView' }).exists()).toBe(true);
    // The Table underneath, as a direct link has nothing else to show.
    expect(activeTab(w)).toBe('Table');
  });
});

describe('match details at /matches/:id (SB-2171)', () => {
  beforeEach(() => {
    vi.resetModules();
    apiRequest.mockClear();
    apiRequest.mockImplementation(routeApi);
    global.fetch = vi.fn(() =>
      Promise.resolve({ ok: true, json: () => Promise.resolve({}) })
    );
    window.sessionStorage.clear();
    fakeHistory();
  });

  afterEach(() => {
    if (wrapper) wrapper.unmount();
    wrapper = null;
    vi.restoreAllMocks();
    delete window.location.pathname;
    delete window.location.hash;
    window.location.search = '';
  });

  const detail = w => w.findComponent({ name: 'MatchDetailView' });

  it('opens over the tab it came from, and Back returns there', async () => {
    mockAuthStore = makeStore({ signedIn: true });
    const w = await mountApp('/fixtures');
    const { openMatch } = await import('@/router');

    await openMatch(router, 42);
    await flushPromises();
    expect(address()).toBe('/matches/42');
    expect(detail(w).exists()).toBe(true);
    expect(w.vm.openMatchId).toBe(42);
    expect(activeTab(w)).toBe('Fixtures');

    router.back();
    await flushPromises();
    expect(address()).toBe('/fixtures');
    expect(detail(w).exists()).toBe(false);
  });

  it('a share or Match of the Week opener reaches the page', async () => {
    mockAuthStore = makeStore({ signedIn: true });
    const w = await mountApp('/fixtures');
    const { openMatch } = await import('@/router');

    await openMatch(router, 42, {
      share: true,
      motw: { blurb: 'Big one.', reasons: null, pick_number: 3 },
    });
    await flushPromises();
    expect(detail(w).exists()).toBe(true);
    expect(w.vm.matchState).toMatchObject({
      mtShare: true,
      mtMotw: { blurb: 'Big one.', reasons: null, pick_number: 3 },
    });
  });

  it('closing a match opened from a link shows the tab underneath', async () => {
    mockAuthStore = makeStore({ signedIn: true });
    const w = await mountApp('/matches/42');
    expect(detail(w).exists()).toBe(true);

    w.vm.closeMatch();
    await flushPromises();
    expect(address()).toBe('/');
    expect(detail(w).exists()).toBe(false);
  });

  it('a tab clicked under an open match closes it', async () => {
    mockAuthStore = makeStore({ signedIn: true });
    const w = await mountApp('/fixtures');
    const { openMatch } = await import('@/router');
    await openMatch(router, 42);
    await flushPromises();

    await w
      .findAll('nav[aria-label="Tabs"] button')
      .find(b => b.text() === 'Fixtures')
      .trigger('click');
    await flushPromises();
    expect(address()).toBe('/fixtures');
    expect(detail(w).exists()).toBe(false);
  });

  it('signed out, a match link asks for a login and opens nothing', async () => {
    mockAuthStore = makeStore({ signedIn: false });
    const w = await mountApp('/matches/42');
    expect(w.find('[data-testid="login-form-stub"]').exists()).toBe(true);
    expect(detail(w).exists()).toBe(false);
    expect(window.sessionStorage.getItem('mt_return_path')).toBe('/matches/42');
  });
});

describe('Table and Fixtures filters in the address (SB-2172)', () => {
  beforeEach(() => {
    vi.resetModules();
    apiRequest.mockClear();
    apiRequest.mockImplementation(routeApi);
    global.fetch = vi.fn(() =>
      Promise.resolve({ ok: true, json: () => Promise.resolve({}) })
    );
    window.sessionStorage.clear();
    fakeHistory();
  });

  afterEach(() => {
    if (wrapper) wrapper.unmount();
    wrapper = null;
    vi.restoreAllMocks();
    delete window.location.pathname;
    delete window.location.hash;
    window.location.search = '';
  });

  const view = (w, name) => w.findComponent({ name });

  it('a Fixtures address becomes the view’s filters', async () => {
    mockAuthStore = makeStore({ signedIn: true });
    const w = await mountApp('/fixtures?team=42&age=3&division=1,9&type=all');
    expect(w.vm.fixturesLink).toMatchObject({
      teamId: 42,
      ageGroupId: 3,
      divisionIds: [1, 9],
      matchTypeId: null,
    });
    expect(w.vm.namesFixtures(w.vm.fixturesLink)).toBe(true);
  });

  it('a bare address names nothing: memory decides', async () => {
    mockAuthStore = makeStore({ signedIn: true });
    const w = await mountApp('/');
    expect(w.vm.namesTable(w.vm.tableLink)).toBe(false);
  });

  it('what the view shows is written back with replace, not push', async () => {
    mockAuthStore = makeStore({ signedIn: true });
    const w = await mountApp('/');
    const before = window.history.length;

    view(w, 'LeagueTable').vm.$emit('filters-changed', {
      ageGroupId: 3,
      seasonId: 4,
      leagueId: 1,
      divisionId: 9,
      matchType: 'League',
    });
    await flushPromises();
    expect(address()).toBe('/?age=3&season=4&league=1&division=9&type=League');
    expect(window.history.length).toBe(before);
  });

  it('writing back does not remount the view; a new address does', async () => {
    mockAuthStore = makeStore({ signedIn: true });
    const w = await mountApp('/fixtures');
    const first = view(w, 'MatchesView').vm;

    first.$emit('filters-changed', { ageGroupId: 3, matchTypeId: null });
    await flushPromises();
    expect(address()).toBe('/fixtures?age=3&type=all');
    expect(view(w, 'MatchesView').vm).toBe(first);

    w.vm.handleNavigateToTeam({ teamId: 42, ageGroupId: 3 });
    await flushPromises();
    expect(address()).toBe('/fixtures?team=42&age=3');
    expect(view(w, 'MatchesView').vm).not.toBe(first);
  });

  it('a profile’s jump to the Table is an address', async () => {
    mockAuthStore = makeStore({ signedIn: true });
    const w = await mountApp('/profile');
    w.vm.handleSwitchTab('table', {
      ageGroupId: 3,
      leagueId: 1,
      divisionId: 9,
    });
    await flushPromises();
    expect(address()).toBe('/?age=3&league=1&division=9');
  });

  it('a match over Fixtures leaves its filters alone', async () => {
    mockAuthStore = makeStore({ signedIn: true });
    const w = await mountApp('/fixtures?team=42');
    const { openMatch } = await import('@/router');
    await openMatch(router, 7);
    await flushPromises();
    expect(w.vm.fixturesLink.teamId).toBe(42);
  });
});

describe('deep links inside tabs (SB-2173)', () => {
  beforeEach(() => {
    vi.resetModules();
    apiRequest.mockClear();
    apiRequest.mockImplementation(routeApi);
    global.fetch = vi.fn(() =>
      Promise.resolve({ ok: true, json: () => Promise.resolve({}) })
    );
    window.sessionStorage.clear();
    fakeHistory();
  });

  afterEach(() => {
    if (wrapper) wrapper.unmount();
    wrapper = null;
    vi.restoreAllMocks();
    delete window.location.pathname;
    delete window.location.hash;
    window.location.search = '';
  });

  it('reads /rating/power?age=&team= into the Rating tab', async () => {
    mockAuthStore = makeStore({ signedIn: true });
    // Stubbed: the screen clears a team its data does not list.
    const w = await mountApp('/rating/power?age=U17&team=4', '', {
      RankingView: true,
    });
    expect(activeTab(w)).toBe('Rating');
    expect(w.vm.rankingLink).toEqual({
      ageGroup: 'U17',
      league: null,
      team: 4,
      view: 'power-rating',
    });
  });

  it('a sub-tab is a history entry; Back returns to the Leaderboards', async () => {
    mockAuthStore = makeStore({ signedIn: true });
    const w = await mountApp('/rating?age=U17');
    await vi.waitFor(() =>
      expect(address()).toBe('/rating?age=U17&league=Homegrown')
    );

    await w
      .findAll('[data-testid="ranking-subnav"] button')
      .find(b => b.text().startsWith('Power Rating'))
      .trigger('click');
    await flushPromises();
    expect(address()).toBe('/rating/power?age=U17');

    router.back();
    await flushPromises();
    expect(address()).toBe('/rating?age=U17&league=Homegrown');
    expect(w.find('[data-testid="power-rating-launch"]').exists()).toBe(true);
  });

  it('the section an Admin visit opens on corrects the address; a click is a new entry', async () => {
    mockAuthStore = makeStore({ signedIn: true });
    const w = await mountApp('/admin');
    w.vm.onAdminSection('teams', true);
    await flushPromises();
    expect(address()).toBe('/admin/teams');
    const entries = window.history.length;

    w.vm.onAdminSection('clubs', false);
    await flushPromises();
    expect(address()).toBe('/admin/clubs');
    expect(w.vm.adminLink.section).toBe('clubs');

    router.back();
    await flushPromises();
    expect(address()).toBe('/admin/teams');
    expect(window.history.length).toBeGreaterThanOrEqual(entries);
  });

  it('a player on My Club has an address, and closing it leaves it', async () => {
    mockAuthStore = makeStore({ signedIn: true });
    const w = await mountApp('/my-club');
    const id = '5b1c6a2e-0d3f-4c8e-9a71-2f4e6b8d0c13';
    w.vm.onPlayerChanged(id);
    await flushPromises();
    expect(address()).toBe(`/my-club/players/${id}`);
    expect(w.vm.playerId).toBe(id);

    w.vm.onPlayerChanged(null);
    await flushPromises();
    expect(address()).toBe('/my-club');
    expect(w.vm.playerId).toBe(null);
  });

  it('My Club: a tab is a history entry, a team is not (SB-2222)', async () => {
    mockAuthStore = makeStore({ signedIn: true });
    const w = await mountApp('/my-club?team=19&age=3');
    expect(w.vm.myClubLink).toEqual({
      view: 'squad',
      teamId: 19,
      ageGroupId: 3,
    });

    w.vm.onMyClubNavigate({ view: 'squad', teamId: 123, ageGroupId: 3 });
    await flushPromises();
    expect(address()).toBe('/my-club?team=123&age=3');

    w.vm.onMyClubNavigate({ view: 'golden-boot', teamId: 123, ageGroupId: 3 });
    await flushPromises();
    expect(address()).toBe('/my-club/golden-boot?team=123&age=3');

    router.back();
    await flushPromises();
    expect(address()).toBe('/my-club?team=123&age=3');
  });

  it('a player’s page keeps the team underneath (SB-2222)', async () => {
    mockAuthStore = makeStore({ signedIn: true });
    const w = await mountApp('/my-club?team=123&age=3');
    w.vm.onPlayerChanged('5b1c6a2e-0d3f-4c8e-9a71-2f4e6b8d0c13');
    await flushPromises();
    expect(w.vm.myClubLink.teamId).toBe(123);
    w.vm.onPlayerChanged(null);
    await flushPromises();
    expect(address()).toBe('/my-club?team=123&age=3');
  });

  it('/live/<id> picks that match; the picker pushes one', async () => {
    mockAuthStore = makeStore({ signedIn: true });
    const w = await mountApp('/live/12');
    expect(w.vm.selectedLiveMatchId).toBe(12);

    w.vm.selectLiveMatch(5);
    await flushPromises();
    expect(address()).toBe('/live/5');
    expect(w.vm.selectedLiveMatchId).toBe(5);
  });
});
