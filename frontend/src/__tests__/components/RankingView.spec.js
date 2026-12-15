/**
 * The Ranking tab (SB-1785): listed only for a signed-in viewer, opens on
 * Leaderboards, and hands a team click to App's Matches navigation.
 */

import { mountWithRouter } from '../helpers/mountWithRouter';
import { describe, it, expect, vi, beforeEach, afterEach } from 'vitest';
import { mount, flushPromises } from '@vue/test-utils';
import {
  createAuthenticatedUserStore,
  createUnauthenticatedStore,
} from '../helpers/matchFactories';

let mockAuthStore;
vi.mock('@/stores/auth', () => ({ useAuthStore: () => mockAuthStore }));
vi.mock('@/config/api', () => ({
  getApiBaseUrl: () => 'http://localhost:8000',
}));
// Switching tabs records a page view; the shared setup mock has no such export.
vi.mock('@/faro', () => ({
  recordPageView: vi.fn(),
  recordInviteRequest: vi.fn(),
  recordHttpRequest: vi.fn(),
}));
vi.mock('@/composables/usePwaUpdate', () => ({ usePwaUpdate: () => ({}) }));
vi.mock('@/composables/useNotificationSetup', () => ({
  useNotificationSetup: () => ({
    ensureFollowsLoaded: vi.fn(),
    shouldPromptUnprompted: { value: false },
    open: vi.fn(),
  }),
}));

const signedIn = () => {
  const store = createAuthenticatedUserStore();
  store.userRole = { value: 'team-fan' };
  store.initialize = vi.fn(() => Promise.resolve());
  store.handleOAuthCallback = vi.fn();
  store.clearError = vi.fn();
  store.apiRequest = vi.fn(() => Promise.resolve([]));
  return store;
};

describe('RankingView (SB-1785)', () => {
  beforeEach(() => {
    mockAuthStore = signedIn();
  });

  it('in preview, opens on Leaderboards with no sub-nav while it is the only view', async () => {
    const { default: RankingView } =
      await import('@/components/ranking/RankingView.vue');
    const w = mount(RankingView, {
      props: { powerRatingPublic: false },
      global: {
        stubs: {
          LeaderboardsPanel: {
            template: '<div data-testid="leaderboards-stub" />',
          },
        },
      },
    });
    expect(w.find('[data-testid="leaderboards-stub"]').exists()).toBe(true);
    expect(w.find('[data-testid="ranking-subnav"]').exists()).toBe(false);
  });

  it('re-emits navigate-to-team from the panel', async () => {
    const { default: RankingView } =
      await import('@/components/ranking/RankingView.vue');
    const w = mount(RankingView, {
      global: {
        stubs: {
          LeaderboardsPanel: {
            emits: ['navigate-to-team'],
            template:
              '<button data-testid="go" @click="$emit(\'navigate-to-team\', { teamId: 19 })" />',
          },
        },
      },
    });
    await w.get('[data-testid="go"]').trigger('click');
    expect(w.emitted('navigate-to-team')).toEqual([[{ teamId: 19 }]]);
  });
});

describe('RankingView in the address (SB-2173)', () => {
  beforeEach(() => {
    mockAuthStore = signedIn();
  });

  const STUBS = {
    LeaderboardsPanel: {
      emits: ['filters-changed'],
      template:
        "<button data-testid=\"lb\" @click=\"$emit('filters-changed', { ageGroup: 'U17', league: 'Homegrown' })\" />",
    },
    PowerRatingPanel: {
      name: 'PowerRatingPanel',
      props: ['initialAgeGroup', 'initialTeam'],
      emits: ['filters-changed'],
      template:
        '<button data-testid="pr" @click="$emit(\'filters-changed\', { ageGroup: \'U17\', team: 4 })" />',
    },
  };
  const mountView = async props => {
    const { default: RankingView } =
      await import('@/components/ranking/RankingView.vue');
    return mount(RankingView, {
      props: { powerRatingPublic: true, ...props },
      global: { stubs: STUBS },
    });
  };

  it('opens on the linked view, with the linked team', async () => {
    const w = await mountView({ initialView: 'power-rating', initialTeam: 4 });
    expect(w.find('[data-testid="pr"]').exists()).toBe(true);
    expect(
      w.findComponent({ name: 'PowerRatingPanel' }).props('initialTeam')
    ).toBe(4);
  });

  it('falls back to the Leaderboards for a view it cannot show', async () => {
    const w = await mountView({
      initialView: 'power-rating',
      powerRatingPublic: false,
    });
    expect(w.find('[data-testid="lb"]').exists()).toBe(true);
  });

  it('says when the viewer picks a sub-tab', async () => {
    const w = await mountView();
    await w
      .findAll('[data-testid="ranking-subnav"] button')
      .find(b => b.text().startsWith('Power Rating'))
      .trigger('click');
    expect(w.emitted('view-changed')).toEqual([['power-rating']]);
  });

  it('passes on each panel’s filters, marked with its view', async () => {
    const w = await mountView();
    await w.get('[data-testid="lb"]').trigger('click');
    expect(w.emitted('filters-changed')[0][0]).toEqual({
      view: 'leaderboards',
      ageGroup: 'U17',
      league: 'Homegrown',
    });
  });
});

describe('Ranking tab in App', () => {
  const STUBS = {
    AuthNav: true,
    VersionFooter: true,
    InstallBanner: true,
    NotificationSetupGuide: true,
    OfflineIndicator: true,
    UpdateAvailablePrompt: true,
    LeagueTable: true,
    LandingPreview: true,
    RankingView: { template: '<div data-testid="ranking-stub" />' },
  };

  const mountApp = async () => {
    window.location.pathname = '/';
    window.location.hash = '';
    const { default: App } = await import('@/App.vue');
    const wrapper = (
      await mountWithRouter(App, {
        path: window.location.pathname + (window.location.search || ''),
        global: { stubs: STUBS },
      })
    ).wrapper;
    await flushPromises();
    return wrapper;
  };

  const tabs = w => w.findAll('nav[aria-label="Tabs"] button');

  beforeEach(() => {
    vi.resetModules();
    global.fetch = vi.fn(() =>
      Promise.resolve({ ok: true, json: () => Promise.resolve({}) })
    );
  });

  afterEach(() => {
    delete window.location.pathname;
    delete window.location.hash;
    vi.restoreAllMocks();
  });

  it('lists Rating after Tournaments for a signed-in viewer, and opens it', async () => {
    mockAuthStore = signedIn();
    const w = await mountApp();
    const names = tabs(w).map(b => b.text());
    const at = names.indexOf('Rating');
    expect(at).toBeGreaterThan(-1);
    expect(names[at - 1]).toBe('Tournaments');

    await tabs(w)[at].trigger('click');
    await vi.waitFor(() =>
      expect(w.find('[data-testid="ranking-stub"]').exists()).toBe(true)
    );
  });

  it('is not offered when signed out', async () => {
    mockAuthStore = createUnauthenticatedStore();
    mockAuthStore.userRole = { value: null };
    mockAuthStore.initialize = vi.fn(() => Promise.resolve());
    mockAuthStore.clearError = vi.fn();
    const w = await mountApp();
    expect(tabs(w).some(b => b.text() === 'Rating')).toBe(false);
  });
});

describe('Ranking tab — Power Rating coming soon (SB-1803)', () => {
  it('announces the Power Rating without promising a date', async () => {
    const { default: RankingView } =
      await import('@/components/ranking/RankingView.vue');
    const w = mount(RankingView, {
      props: { powerRatingPublic: false },
      global: { stubs: { LeaderboardsPanel: true } },
    });
    const note = w.get('[data-testid="power-rating-coming-soon"]');
    expect(note.text()).toContain('Coming soon');
    expect(note.text()).toContain('Power Rating');
    expect(note.text()).toContain('U15 to U19');
    expect(note.text()).toContain('MLS NEXT Fest');
    expect(note.text()).not.toMatch(/\bgames?\b/i);
    expect(note.text()).not.toMatch(/\b(19|20)\d\d\b|Dec(ember)?\s+\d/);
  });
});

describe('Ranking tab — Power Rating preview gate (SB-1809)', () => {
  const STUBS = {
    LeaderboardsPanel: { template: '<div data-testid="leaderboards-stub" />' },
    PowerRatingPanel: { template: '<div data-testid="power-rating-stub" />' },
  };

  const mountView = async () => {
    const { default: RankingView } =
      await import('@/components/ranking/RankingView.vue');
    return mount(RankingView, {
      props: { powerRatingPublic: false },
      global: { stubs: STUBS },
    });
  };

  it('shows a non-admin today’s tab: no sub-nav, no Power Rating, the note', async () => {
    mockAuthStore = signedIn();
    const w = await mountView();
    expect(w.find('[data-testid="ranking-subnav"]').exists()).toBe(false);
    expect(w.find('[data-testid="power-rating-stub"]').exists()).toBe(false);
    expect(w.text()).not.toContain('Preview');
    expect(w.find('[data-testid="power-rating-coming-soon"]').exists()).toBe(
      true
    );
  });

  it('offers an admin "Power Rating · Preview", opening on Leaderboards', async () => {
    mockAuthStore = signedIn();
    mockAuthStore.isAdmin = { value: true };
    const w = await mountView();
    const buttons = w.get('[data-testid="ranking-subnav"]').findAll('button');
    expect(buttons.map(b => b.text())).toEqual([
      'Leaderboards',
      'Power Rating Preview',
    ]);
    expect(
      buttons[1].find('[data-testid="power-rating-preview-chip"]').exists()
    ).toBe(true);
    expect(w.find('[data-testid="leaderboards-stub"]').exists()).toBe(true);
    expect(w.find('[data-testid="power-rating-coming-soon"]').exists()).toBe(
      true
    );

    await buttons[1].trigger('click');
    expect(w.find('[data-testid="power-rating-stub"]').exists()).toBe(true);
    expect(w.find('[data-testid="leaderboards-stub"]').exists()).toBe(false);
    // The preview replaces the announcement on its own sub-tab.
    expect(w.find('[data-testid="power-rating-coming-soon"]').exists()).toBe(
      false
    );
  });
});

describe('Ranking tab — Power Rating launch banner (SB-2149)', () => {
  const STUBS = {
    LeaderboardsPanel: { template: '<div data-testid="leaderboards-stub" />' },
    PowerRatingPanel: { template: '<div data-testid="power-rating-stub" />' },
  };

  const mountPublic = async () => {
    const { default: RankingView } =
      await import('@/components/ranking/RankingView.vue');
    return mount(RankingView, {
      props: { powerRatingPublic: true },
      global: { stubs: STUBS },
    });
  };

  it('once public, invites everyone instead of "Coming soon"', async () => {
    mockAuthStore = signedIn();
    const w = await mountPublic();
    expect(w.find('[data-testid="power-rating-coming-soon"]').exists()).toBe(
      false
    );
    const banner = w.get('[data-testid="power-rating-launch"]');
    expect(banner.text()).toContain('New');
    expect(banner.text()).toContain('See where your team stands');
    expect(banner.text()).not.toContain('Coming soon');
    expect(banner.text()).not.toMatch(/\bgames?\b/i);
    const tabs = w.get('[data-testid="ranking-subnav"]').findAll('button');
    expect(tabs.map(b => b.text())).toEqual(['Leaderboards', 'Power Rating']);
  });

  it('its button opens the Power Rating, and the banner steps aside', async () => {
    mockAuthStore = signedIn();
    const w = await mountPublic();
    await w.get('[data-testid="power-rating-launch-open"]').trigger('click');
    expect(w.find('[data-testid="power-rating-stub"]').exists()).toBe(true);
    expect(w.find('[data-testid="leaderboards-stub"]').exists()).toBe(false);
    expect(w.find('[data-testid="power-rating-launch"]').exists()).toBe(false);
  });

  it('in preview, the banner stays "Coming soon"', async () => {
    mockAuthStore = signedIn();
    const { default: RankingView } =
      await import('@/components/ranking/RankingView.vue');
    const w = mount(RankingView, {
      props: { powerRatingPublic: false },
      global: { stubs: STUBS },
    });
    expect(w.find('[data-testid="power-rating-launch"]').exists()).toBe(false);
    expect(w.get('[data-testid="power-rating-coming-soon"]').text()).toContain(
      'Coming soon'
    );
  });
});

describe('Ranking tab — launched (SB-2150)', () => {
  const STUBS = {
    LeaderboardsPanel: { template: '<div data-testid="leaderboards-stub" />' },
    PowerRatingPanel: { template: '<div data-testid="power-rating-stub" />' },
  };

  it('ships public: a signed-in non-admin gets the Power Rating sub-tab, no Preview chip, the launch banner', async () => {
    mockAuthStore = signedIn();
    const { default: RankingView } =
      await import('@/components/ranking/RankingView.vue');
    const w = mount(RankingView, { global: { stubs: STUBS } });
    const tabs = w.get('[data-testid="ranking-subnav"]').findAll('button');
    expect(tabs.map(b => b.text())).toEqual(['Leaderboards', 'Power Rating']);
    expect(w.find('[data-testid="power-rating-preview-chip"]').exists()).toBe(
      false
    );
    expect(w.find('[data-testid="power-rating-launch"]').exists()).toBe(true);
    expect(w.find('[data-testid="power-rating-coming-soon"]').exists()).toBe(
      false
    );
    // Leaderboards stay the landing view; the banner points the way.
    expect(w.find('[data-testid="leaderboards-stub"]').exists()).toBe(true);
  });
});
