/**
 * MatchDetailView.vue Tests
 *
 * Tests for the match detail/scoreboard component.
 * Focus areas: Loading states, scoreboard rendering, status badges
 */

import { describe, it, expect, vi, beforeEach } from 'vitest';
import { mount, flushPromises } from '@vue/test-utils';
import MatchDetailView from '@/components/MatchDetailView.vue';
import {
  createMockAuthStore,
  createMockMatch,
  createCompletedMatch,
  createLiveMatch,
  createPostponedMatch,
  createCancelledMatch,
  createTeamManagerAuthStore,
  createAuthenticatedUserStore,
} from '../helpers/matchFactories';

// =============================================================================
// TEST SETUP
// =============================================================================

let mockAuthStore;

// Mock the auth store module
vi.mock('@/stores/auth', () => ({
  useAuthStore: () => mockAuthStore,
}));

// Mock API config
vi.mock('@/config/api', () => ({
  getApiBaseUrl: () => 'http://localhost:8000',
}));

// Mock html2canvas
vi.mock('html2canvas', () => ({
  default: vi.fn(() =>
    Promise.resolve({
      toBlob: callback => callback(new Blob(['test'], { type: 'image/png' })),
    })
  ),
}));

// SB-66: stub the realtime subscription so the component can mount without
// a live Supabase channel. Tests don't exercise the realtime path.
vi.mock('@/composables/useMatchRealtime', () => ({
  subscribeToMatch: vi.fn(() => ({
    unsubscribe: vi.fn(),
    isConnected: () => false,
  })),
}));

/**
 * Helper to mount MatchDetailView with default options
 */
const mountMatchDetailView = (options = {}) => {
  return mount(MatchDetailView, {
    props: {
      matchId: 1,
      ...options.props,
    },
    ...options,
  });
};

/**
 * Helper to create a mock apiRequest that returns different data based on URL
 * @param {Object} match - The match object to return for match requests
 * @param {Array} events - The events array to return for events requests (default: [])
 */
const createMockApiRequestForMatch = (match, events = []) => {
  return vi.fn(url => {
    if (url.includes('/live/events')) {
      return Promise.resolve(events);
    }
    if (url.includes('/preview/')) {
      return Promise.resolve({
        home_team_id: match.home_team_id,
        away_team_id: match.away_team_id,
        home_team_recent: [],
        away_team_recent: [],
        common_opponents: [],
        head_to_head: [],
      });
    }
    return Promise.resolve(match);
  });
};

// =============================================================================
// TESTS: LOADING STATE
// =============================================================================

describe('MatchDetailView', () => {
  beforeEach(() => {
    mockAuthStore = createMockAuthStore();
    vi.clearAllMocks();
  });

  describe('loading state', () => {
    it('shows loading state initially', () => {
      mockAuthStore.apiRequest = vi.fn(() => new Promise(() => {})); // Never resolves
      const wrapper = mountMatchDetailView();

      expect(wrapper.find('[data-testid="loading-state"]').exists()).toBe(true);
      expect(wrapper.text()).toContain('Loading match details');
    });

    it('hides loading state after data loads', async () => {
      mockAuthStore.apiRequest = vi.fn(() =>
        Promise.resolve(createMockMatch())
      );
      const wrapper = mountMatchDetailView();
      await flushPromises();

      expect(wrapper.find('[data-testid="loading-state"]').exists()).toBe(
        false
      );
    });
  });

  // ===========================================================================
  // TESTS: ERROR STATE
  // ===========================================================================

  describe('error state', () => {
    it('shows error message when fetch fails', async () => {
      mockAuthStore.apiRequest = vi.fn(() =>
        Promise.reject(new Error('Network error'))
      );
      const wrapper = mountMatchDetailView();
      await flushPromises();

      expect(wrapper.find('[data-testid="error-state"]').exists()).toBe(true);
      expect(wrapper.find('[data-testid="error-message"]').exists()).toBe(true);
    });

    it('shows retry button on error', async () => {
      mockAuthStore.apiRequest = vi.fn(() =>
        Promise.reject(new Error('Network error'))
      );
      const wrapper = mountMatchDetailView();
      await flushPromises();

      expect(wrapper.find('[data-testid="retry-button"]').exists()).toBe(true);
      expect(wrapper.find('[data-testid="retry-button"]').text()).toContain(
        'Try Again'
      );
    });

    it('retry button calls fetchMatch again', async () => {
      mockAuthStore.apiRequest = vi.fn(() =>
        Promise.reject(new Error('Network error'))
      );
      const wrapper = mountMatchDetailView();
      await flushPromises();

      const initialCallCount = mockAuthStore.apiRequest.mock.calls.length;

      await wrapper.find('[data-testid="retry-button"]').trigger('click');
      await flushPromises();

      expect(mockAuthStore.apiRequest.mock.calls.length).toBeGreaterThan(
        initialCallCount
      );
    });

    it('shows 401 error as login required message', async () => {
      mockAuthStore.apiRequest = vi.fn(() =>
        Promise.reject(new Error('401 Unauthorized'))
      );
      const wrapper = mountMatchDetailView();
      await flushPromises();

      expect(wrapper.text()).toContain('logged in');
    });

    it('shows 404 error as match not found', async () => {
      mockAuthStore.apiRequest = vi.fn(() =>
        Promise.reject(new Error('404 Not Found'))
      );
      const wrapper = mountMatchDetailView();
      await flushPromises();

      expect(wrapper.text()).toContain('not found');
    });
  });

  // ===========================================================================
  // TESTS: SCOREBOARD RENDERING
  // ===========================================================================

  describe('scoreboard rendering', () => {
    it('renders scoreboard when match loads', async () => {
      mockAuthStore.apiRequest = vi.fn(() =>
        Promise.resolve(createMockMatch())
      );
      const wrapper = mountMatchDetailView();
      await flushPromises();

      expect(wrapper.find('[data-testid="scoreboard"]').exists()).toBe(true);
    });

    it('displays home team name', async () => {
      const match = createMockMatch({ home_team_name: 'Blue Stars U14' });
      mockAuthStore.apiRequest = vi.fn(() => Promise.resolve(match));
      const wrapper = mountMatchDetailView();
      await flushPromises();

      expect(wrapper.text()).toContain('Blue Stars U14');
    });

    it('displays away team name', async () => {
      const match = createMockMatch({ away_team_name: 'Red Hawks U14' });
      mockAuthStore.apiRequest = vi.fn(() => Promise.resolve(match));
      const wrapper = mountMatchDetailView();
      await flushPromises();

      expect(wrapper.text()).toContain('Red Hawks U14');
    });

    it('shows kickoff, not an empty scoreboard, for a scheduled match', async () => {
      // A match nobody has played has no score. Rendering "- - -" at 48px put
      // a broken-looking scoreboard where the answer belongs, and buried the
      // kickoff time in a six-cell grid below it (SB-892).
      const match = createMockMatch({ home_score: null, away_score: null });
      mockAuthStore.apiRequest = vi.fn(() => Promise.resolve(match));
      const wrapper = mountMatchDetailView();
      await flushPromises();

      expect(wrapper.find('[data-testid="score-display"]').exists()).toBe(
        false
      );
      expect(wrapper.find('[data-testid="home-score"]').exists()).toBe(false);
      expect(wrapper.find('[data-testid="kickoff-display"]').exists()).toBe(
        true
      );
    });

    it('does not treat stored zeros on a scheduled match as a result', async () => {
      // The SB-886 shape: prod carried `DEFAULT 0` on the score columns, so an
      // unplayed fixture arrived here as a 0-0 draw.
      const match = createMockMatch({ home_score: 0, away_score: 0 });
      mockAuthStore.apiRequest = vi.fn(() => Promise.resolve(match));
      const wrapper = mountMatchDetailView();
      await flushPromises();

      expect(wrapper.find('[data-testid="score-display"]').exists()).toBe(
        false
      );
      expect(wrapper.find('[data-testid="kickoff-display"]').exists()).toBe(
        true
      );
    });

    it('shows scores for completed matches', async () => {
      const match = createCompletedMatch({ home_score: 3, away_score: 1 });
      mockAuthStore.apiRequest = createMockApiRequestForMatch(match);
      const wrapper = mountMatchDetailView();
      await flushPromises();

      expect(wrapper.find('[data-testid="home-score"]').text()).toBe('3');
      expect(wrapper.find('[data-testid="away-score"]').text()).toBe('1');
    });

    it('shows team initials when no logo', async () => {
      const match = createMockMatch({
        home_team_name: 'Blue Stars',
        home_team_club: { logo_url: null, primary_color: '#3B82F6' },
      });
      mockAuthStore.apiRequest = vi.fn(() => Promise.resolve(match));
      const wrapper = mountMatchDetailView();
      await flushPromises();

      // Should show initials like "BS"
      expect(wrapper.text()).toContain('BS');
    });
  });

  // ===========================================================================
  // TESTS: STATUS BADGES
  // ===========================================================================

  describe('status badges', () => {
    it('shows LIVE badge for live matches', async () => {
      mockAuthStore.apiRequest =
        createMockApiRequestForMatch(createLiveMatch());
      const wrapper = mountMatchDetailView();
      await flushPromises();

      expect(wrapper.find('[data-testid="status-badge"]').exists()).toBe(true);
      expect(wrapper.text()).toContain('LIVE');
    });

    it('shows completed status badge', async () => {
      mockAuthStore.apiRequest = createMockApiRequestForMatch(
        createCompletedMatch()
      );
      const wrapper = mountMatchDetailView();
      await flushPromises();

      expect(wrapper.find('[data-testid="status-badge"]').text()).toContain(
        'completed'
      );
    });

    it('shows scheduled status badge', async () => {
      mockAuthStore.apiRequest = vi.fn(() =>
        Promise.resolve(createMockMatch())
      );
      const wrapper = mountMatchDetailView();
      await flushPromises();

      expect(wrapper.find('[data-testid="status-badge"]').text()).toContain(
        'scheduled'
      );
    });

    it('shows postponed status badge', async () => {
      mockAuthStore.apiRequest = vi.fn(() =>
        Promise.resolve(createPostponedMatch())
      );
      const wrapper = mountMatchDetailView();
      await flushPromises();

      expect(wrapper.find('[data-testid="status-badge"]').text()).toContain(
        'postponed'
      );
    });

    it('shows cancelled status badge', async () => {
      mockAuthStore.apiRequest = vi.fn(() =>
        Promise.resolve(createCancelledMatch())
      );
      const wrapper = mountMatchDetailView();
      await flushPromises();

      expect(wrapper.find('[data-testid="status-badge"]').text()).toContain(
        'cancelled'
      );
    });
  });

  // ===========================================================================
  // TESTS: MATCH DETAILS
  // ===========================================================================

  describe('match details', () => {
    it('displays match date', async () => {
      const match = createMockMatch({ match_date: '2025-01-15' });
      mockAuthStore.apiRequest = vi.fn(() => Promise.resolve(match));
      const wrapper = mountMatchDetailView();
      await flushPromises();

      // Date format is like "Wed, Jan 15, 2025" (may vary by timezone)
      expect(wrapper.text()).toMatch(/Jan.*1[45].*2025/);
    });

    it('displays match type', async () => {
      const match = createMockMatch({ match_type_name: 'League' });
      mockAuthStore.apiRequest = vi.fn(() => Promise.resolve(match));
      const wrapper = mountMatchDetailView();
      await flushPromises();

      expect(wrapper.text()).toContain('League');
    });

    it('leaves the season out: the page around it already says it (SB-1908)', async () => {
      const match = createMockMatch({ season_name: '2025-2026' });
      mockAuthStore.apiRequest = vi.fn(() => Promise.resolve(match));
      const wrapper = mountMatchDetailView();
      await flushPromises();

      expect(wrapper.find('[data-testid="match-meta-season"]').exists()).toBe(
        false
      );
    });

    it('displays age group', async () => {
      const match = createMockMatch({ age_group_name: 'U14' });
      mockAuthStore.apiRequest = vi.fn(() => Promise.resolve(match));
      const wrapper = mountMatchDetailView();
      await flushPromises();

      expect(wrapper.text()).toContain('U14');
    });

    it('displays division when available', async () => {
      const match = createMockMatch({ division_name: 'Northeast' });
      mockAuthStore.apiRequest = vi.fn(() => Promise.resolve(match));
      const wrapper = mountMatchDetailView();
      await flushPromises();

      expect(wrapper.text()).toContain('Northeast');
    });

    it('displays the tournament round (not division) for tournament matches', async () => {
      const match = createMockMatch({
        match_type_name: 'Tournament',
        tournament_round: 'quarterfinal',
        division_name: 'Northeast',
      });
      mockAuthStore.apiRequest = vi.fn(() => Promise.resolve(match));
      const wrapper = mountMatchDetailView();
      await flushPromises();

      expect(wrapper.text()).toContain('Round');
      expect(wrapper.text()).toContain('Quarter-final');
      // Division label/value suppressed for tournament matches
      expect(wrapper.text()).not.toContain('Northeast');
    });

    it('does not show a round row for tournament matches without a round', async () => {
      const match = createMockMatch({
        match_type_name: 'Tournament',
        tournament_round: null,
        division_name: 'Northeast',
      });
      mockAuthStore.apiRequest = vi.fn(() => Promise.resolve(match));
      const wrapper = mountMatchDetailView();
      await flushPromises();

      // No round, and division stays suppressed for tournaments
      expect(wrapper.text()).not.toContain('Northeast');
    });

    it('displays league when available', async () => {
      const match = createMockMatch({
        division: { leagues: { name: 'Homegrown' } },
      });
      mockAuthStore.apiRequest = vi.fn(() => Promise.resolve(match));
      const wrapper = mountMatchDetailView();
      await flushPromises();

      expect(wrapper.text()).toContain('Homegrown');
    });
  });

  describe('redesigned hero and meta line (SB-1906)', () => {
    const fest = over =>
      createMockMatch({
        match_status: 'scheduled',
        match_type_name: 'Tournament',
        tournament_id: 9,
        tournament_name: 'MLS NEXT Fest',
        tournament_location: 'Mesa, Arizona',
        tournament_group: 'GA Cup Qualifier · Group G',
        location: 'Arizona Athletic Grounds - Field 1',
        scheduled_kickoff: '2026-12-08T22:15:00+00:00',
        home_score: null,
        away_score: null,
        ...over,
      });

    it('shows a tournament kickoff in venue time, with its zone', async () => {
      mockAuthStore.apiRequest = createMockApiRequestForMatch(fest());
      const wrapper = mountMatchDetailView();
      await flushPromises();
      const kickoff = wrapper.find('[data-testid="kickoff-display"]');
      expect(kickoff.text()).toContain('3:15 PM');
      expect(wrapper.find('[data-testid="kickoff-zone"]').text()).toContain(
        'MST'
      );
    });

    it('puts venue, group and the rest in one meta line', async () => {
      mockAuthStore.apiRequest = createMockApiRequestForMatch(fest());
      const wrapper = mountMatchDetailView();
      await flushPromises();
      const meta = wrapper.find('[data-testid="match-meta"]');
      expect(meta.exists()).toBe(true);
      expect(wrapper.find('[data-testid="match-meta-venue"]').text()).toContain(
        'Arizona Athletic Grounds - Field 1'
      );
      expect(wrapper.find('[data-testid="match-meta-group"]').text()).toContain(
        'GA Cup Qualifier · Group G'
      );
      // Tournament, Type and Season are noise on a tournament match (SB-1908).
      for (const key of ['tournament', 'type', 'season']) {
        expect(wrapper.find(`[data-testid="match-meta-${key}"]`).exists()).toBe(
          false
        );
      }
    });

    it('leaves out facts the match does not have, never blank', async () => {
      mockAuthStore.apiRequest = createMockApiRequestForMatch(
        fest({ location: null, tournament_group: null })
      );
      const wrapper = mountMatchDetailView();
      await flushPromises();
      expect(wrapper.find('[data-testid="match-meta-venue"]').exists()).toBe(
        false
      );
      expect(wrapper.find('[data-testid="match-meta-group"]').exists()).toBe(
        false
      );
    });

    it('puts the share actions in the top bar, outside the captured hero', async () => {
      mockAuthStore.apiRequest = createMockApiRequestForMatch(fest());
      const wrapper = mountMatchDetailView();
      await flushPromises();
      const hero = wrapper.find('[data-testid="scoreboard"]');
      expect(wrapper.find('[data-testid="share-button"]').exists()).toBe(true);
      expect(hero.find('[data-testid="share-button"]').exists()).toBe(false);
    });

    it('copies the hero and the preview below it, not the tab bar (SB-2109)', async () => {
      mockAuthStore.apiRequest = createMockApiRequestForMatch(fest());
      const wrapper = mountMatchDetailView();
      await flushPromises();
      const capture = wrapper.find('[data-testid="scoreboard-capture"]');
      expect(capture.find('[data-testid="scoreboard"]').exists()).toBe(true);
      expect(
        capture.find('[data-testid="match-preview-section"]').exists()
      ).toBe(true);
      // The share actions stay out of it.
      expect(capture.find('[data-testid="share-button"]').exists()).toBe(false);
      const tabBar = capture.find('[data-testid="preview-tab-bar"]');
      if (tabBar.exists())
        expect(tabBar.attributes('data-html2canvas-ignore')).toBe('true');
    });

    it('draws the copy with the baseline fix in place (SB-2109)', async () => {
      const html2canvas = (await import('html2canvas')).default;
      let probe = null;
      html2canvas.mockImplementationOnce(() => {
        probe = document.querySelector('style[data-ig-capture]');
        return Promise.resolve({
          toBlob: cb => cb(new Blob(['x'], { type: 'image/png' })),
        });
      });
      Object.defineProperty(navigator, 'clipboard', {
        value: { write: vi.fn() },
        configurable: true,
      });
      globalThis.ClipboardItem = class {};
      mockAuthStore.apiRequest = createMockApiRequestForMatch(fest());
      const wrapper = mountMatchDetailView();
      await flushPromises();
      await wrapper.find('[data-testid="share-button"]').trigger('click');
      await flushPromises();
      expect(probe).not.toBeNull();
      // And it is gone once the copy is drawn.
      expect(document.querySelector('style[data-ig-capture]')).toBeNull();
    });

    it('offers Follow for both squads, left out of the copied scoreboard (SB-1921)', async () => {
      mockAuthStore.apiRequest = createMockApiRequestForMatch(fest());
      const wrapper = mountMatchDetailView();
      await flushPromises();
      for (const side of ['home', 'away']) {
        const slot = wrapper.find(`[data-testid="${side}-follow"]`);
        expect(slot.exists()).toBe(true);
        expect(slot.attributes('data-html2canvas-ignore')).toBe('true');
        const button = slot.findComponent({ name: 'FollowButton' });
        expect(button.props('ageGroupId')).toBe(fest().age_group_id ?? null);
        expect(button.props('variant')).toBe('surface');
      }
    });
  });

  // ===========================================================================
  // TESTS: NAVIGATION
  // ===========================================================================

  describe('navigation', () => {
    it('renders back button', async () => {
      mockAuthStore.apiRequest = vi.fn(() =>
        Promise.resolve(createMockMatch())
      );
      const wrapper = mountMatchDetailView();
      await flushPromises();

      expect(wrapper.find('[data-testid="back-button"]').exists()).toBe(true);
    });

    it('emits back event when clicking back button', async () => {
      mockAuthStore.apiRequest = vi.fn(() =>
        Promise.resolve(createMockMatch())
      );
      const wrapper = mountMatchDetailView();
      await flushPromises();

      await wrapper.find('[data-testid="back-button"]').trigger('click');

      expect(wrapper.emitted('back')).toBeTruthy();
    });
  });

  // ===========================================================================
  // TESTS: SHARE BUTTON
  // ===========================================================================

  describe('share button', () => {
    it('renders share button', async () => {
      mockAuthStore.apiRequest = vi.fn(() =>
        Promise.resolve(createMockMatch())
      );
      const wrapper = mountMatchDetailView();
      await flushPromises();

      expect(wrapper.find('[data-testid="share-button"]').exists()).toBe(true);
    });

    it('shows "Copy Scoreboard" text initially', async () => {
      mockAuthStore.apiRequest = vi.fn(() =>
        Promise.resolve(createMockMatch())
      );
      const wrapper = mountMatchDetailView();
      await flushPromises();

      expect(wrapper.find('[data-testid="share-button"]').text()).toContain(
        'Copy Scoreboard'
      );
    });
  });

  // ===========================================================================
  // TESTS: PROP WATCHING
  // ===========================================================================

  describe('prop watching', () => {
    it('fetches new match when matchId prop changes', async () => {
      mockAuthStore.apiRequest = vi.fn(() =>
        Promise.resolve(createMockMatch())
      );
      const wrapper = mountMatchDetailView({ props: { matchId: 1 } });
      await flushPromises();

      const initialCallCount = mockAuthStore.apiRequest.mock.calls.length;

      await wrapper.setProps({ matchId: 2 });
      await flushPromises();

      expect(mockAuthStore.apiRequest.mock.calls.length).toBeGreaterThan(
        initialCallCount
      );
    });
  });

  // ===========================================================================
  // TESTS: PRE-MATCH LINEUP SECTION
  // ===========================================================================

  describe('Lineups tab (SB-1915)', () => {
    const SET = {
      formation_name: '4-3-3',
      positions: [
        {
          player_id: 7,
          position: 'GK',
          jersey_number: 1,
          display_name: 'Sam K',
        },
      ],
    };

    /** Route by URL: the match, its lineups, the rosters, the preview. */
    const routes = ({
      match = createMockMatch({ home_team_id: 1, away_team_id: 2 }),
      lineups = {},
      rosters = {},
    } = {}) =>
      vi.fn(url => {
        const lineup = url.match(/\/lineup\/(\d+)/);
        if (lineup) return Promise.resolve(lineups[lineup[1]] ?? null);
        const roster = url.match(/\/teams\/(\d+)\/roster/);
        if (roster)
          return Promise.resolve({ roster: rosters[roster[1]] ?? [] });
        if (url.includes('/live/events')) return Promise.resolve([]);
        if (url.includes('/preview/')) {
          return Promise.resolve({
            home_team_recent: [],
            away_team_recent: [],
            common_opponents: [],
            head_to_head: [],
          });
        }
        return Promise.resolve(match);
      });

    const tab = w => w.find('[data-testid="tab-lineup"]');
    const openLineups = async w => {
      await tab(w).trigger('click');
      await flushPromises();
    };
    const rosterCalls = () =>
      mockAuthStore.apiRequest.mock.calls.filter(([u]) =>
        u.includes('/roster')
      );

    it('an admin always gets the tab, to set it', async () => {
      mockAuthStore.apiRequest = routes();
      const wrapper = mountMatchDetailView();
      await flushPromises();
      expect(tab(wrapper).text()).toBe('Lineups');
      await openLineups(wrapper);
      expect(wrapper.find('[data-testid="lineup-section"]').exists()).toBe(
        true
      );
      expect(wrapper.find('[data-testid="no-roster-message"]').exists()).toBe(
        true
      );
    });

    it('a fan sees no tab while no lineup is set — the usual state', async () => {
      mockAuthStore = createAuthenticatedUserStore();
      mockAuthStore.apiRequest = routes();
      const wrapper = mountMatchDetailView();
      await flushPromises();
      expect(tab(wrapper).exists()).toBe(false);
      expect(rosterCalls()).toHaveLength(0);
    });

    it('a fan sees a set lineup, read-only', async () => {
      mockAuthStore = createAuthenticatedUserStore();
      mockAuthStore.apiRequest = routes({ lineups: { 1: SET } });
      const wrapper = mountMatchDetailView();
      await flushPromises();
      await openLineups(wrapper);
      expect(wrapper.find('[data-testid="lineup-formation"]').text()).toBe(
        'Formation 4-3-3'
      );
      expect(wrapper.findComponent({ name: 'LineupManager' }).exists()).toBe(
        false
      );
      // The other team has none yet, and says so.
      await wrapper.find('[data-testid="lineup-tab-away"]').trigger('click');
      expect(wrapper.find('[data-testid="lineup-not-set"]').exists()).toBe(
        true
      );
      expect(rosterCalls()).toHaveLength(0);
    });

    it('a team manager edits their own team and only reads the other', async () => {
      mockAuthStore = createTeamManagerAuthStore(1, 1);
      mockAuthStore.apiRequest = routes();
      const wrapper = mountMatchDetailView();
      await flushPromises();
      await openLineups(wrapper);
      // Home is theirs: the editor path (no roster yet).
      expect(wrapper.find('[data-testid="no-roster-home"]').exists()).toBe(
        true
      );
      await wrapper.find('[data-testid="lineup-tab-away"]').trigger('click');
      expect(wrapper.find('[data-testid="no-roster-away"]').exists()).toBe(
        false
      );
      expect(wrapper.find('[data-testid="lineup-not-set"]').exists()).toBe(
        true
      );
    });

    it('a team manager of neither team gets no tab', async () => {
      mockAuthStore = createTeamManagerAuthStore(99, 99);
      mockAuthStore.apiRequest = routes();
      const wrapper = mountMatchDetailView();
      await flushPromises();
      expect(tab(wrapper).exists()).toBe(false);
    });

    it('a club manager edits only their own club’s team', async () => {
      const clubManager = club =>
        createMockAuthStore({
          state: { profile: { role: 'club_manager', club_id: club } },
          isAdmin: { value: false },
          isClubManager: { value: true },
          userClubId: { value: club },
        });
      const match = createMockMatch({
        home_team_id: 1,
        away_team_id: 2,
        home_team_club: { id: 10, name: 'Home Club' },
        away_team_club: { id: 20, name: 'Away Club' },
      });

      mockAuthStore = clubManager(30);
      mockAuthStore.apiRequest = routes({ match });
      let wrapper = mountMatchDetailView();
      await flushPromises();
      expect(tab(wrapper).exists()).toBe(false);

      mockAuthStore = clubManager(20);
      mockAuthStore.apiRequest = routes({ match });
      wrapper = mountMatchDetailView();
      await flushPromises();
      await openLineups(wrapper);
      expect(wrapper.find('[data-testid="no-roster-home"]').exists()).toBe(
        false
      );
      await wrapper.find('[data-testid="lineup-tab-away"]').trigger('click');
      expect(wrapper.find('[data-testid="no-roster-away"]').exists()).toBe(
        true
      );
    });

    it('no tab on a completed or live match', async () => {
      for (const m of [createCompletedMatch(), createLiveMatch()]) {
        mockAuthStore.apiRequest = routes({ match: m, lineups: { 1: SET } });
        const wrapper = mountMatchDetailView();
        await flushPromises();
        expect(tab(wrapper).exists()).toBe(false);
      }
    });
  });
});

// =============================================================================
// TESTS: INSTAGRAM SHARE SCOPING (SB-659)
// =============================================================================

describe('MatchDetailView — Instagram share scoping', () => {
  // The match under test: team 1 (club 10) vs team 2 (club 20).
  const scopedMatch = () =>
    createMockMatch({
      home_team_id: 1,
      away_team_id: 2,
      home_team_club: { id: 10, logo_url: null, primary_color: '#B22222' },
      away_team_club: { id: 20, logo_url: null, primary_color: '#B38B00' },
    });

  const mountAs = async authOverrides => {
    mockAuthStore = createMockAuthStore({
      isAdmin: { value: false },
      ...authOverrides,
    });
    mockAuthStore.apiRequest = createMockApiRequestForMatch(scopedMatch());
    const wrapper = mountMatchDetailView();
    await flushPromises();
    return wrapper;
  };

  const igButton = wrapper => wrapper.find('[data-testid="ig-share-button"]');

  beforeEach(() => {
    vi.clearAllMocks();
  });

  it('lets an admin share any match', async () => {
    const wrapper = await mountAs({
      isAdmin: { value: true },
      userTeamId: { value: null },
      userClubId: { value: null },
    });
    expect(igButton(wrapper).exists()).toBe(true);
  });

  it('lets a player of one of the teams share', async () => {
    // The reported case: gabe35, team-player on a playing team.
    const wrapper = await mountAs({ userTeamId: { value: 2 } });
    expect(igButton(wrapper).exists()).toBe(true);
  });

  it('lets a club fan of one of the clubs share', async () => {
    // No team_id at all — club affiliation is the only claim they have.
    const wrapper = await mountAs({ userClubId: { value: 20 } });
    expect(igButton(wrapper).exists()).toBe(true);
  });

  it('does NOT let an unaffiliated signed-in user share', async () => {
    // A card for two clubs this person has no connection to is not the
    // sharing this feature exists for.
    const wrapper = await mountAs({
      userTeamId: { value: 999 },
      userClubId: { value: 999 },
    });
    expect(igButton(wrapper).exists()).toBe(false);
  });

  it('does NOT let a signed-in user with no affiliation at all share', async () => {
    const wrapper = await mountAs({
      userTeamId: { value: null },
      userClubId: { value: null },
    });
    expect(igButton(wrapper).exists()).toBe(false);
  });

  it('does not show the button to anonymous visitors', async () => {
    const wrapper = await mountAs({
      isAuthenticated: { value: false },
      userTeamId: { value: 2 },
    });
    expect(igButton(wrapper).exists()).toBe(false);
  });
});

describe('MatchDetailView — penalty shootout', () => {
  // MLS NEXT Flex fixtures cannot end level: a regulation draw is decided on
  // penalties, and showing 1-1 alone claims a draw the competition does not
  // allow (SB-1020).
  const shootout = (overrides = {}) =>
    createCompletedMatch({
      home_score: 1,
      away_score: 1,
      home_penalty_score: 4,
      away_penalty_score: 2,
      ...overrides,
    });

  beforeEach(() => {
    mockAuthStore = createMockAuthStore();
    vi.clearAllMocks();
  });

  const mountWith = async match => {
    mockAuthStore.apiRequest = createMockApiRequestForMatch(match);
    const wrapper = mountMatchDetailView();
    await flushPromises();
    return wrapper;
  };

  it('shows the shootout alongside the regulation score', async () => {
    const wrapper = await mountWith(shootout());

    const pens = wrapper.find('[data-testid="penalty-display"]');
    expect(pens.exists()).toBe(true);
    expect(pens.text()).toContain('4');
    expect(pens.text()).toContain('2');
    expect(pens.text()).toContain('pk');
    expect(wrapper.find('[data-testid="home-score"]').text()).toBe('1');
  });

  it('shows nothing extra on a match that never went to penalties', async () => {
    const wrapper = await mountWith(createCompletedMatch());

    expect(wrapper.find('[data-testid="penalty-display"]').exists()).toBe(
      false
    );
  });

  it('ignores half a shootout', async () => {
    const wrapper = await mountWith(shootout({ away_penalty_score: null }));

    expect(wrapper.find('[data-testid="penalty-display"]').exists()).toBe(
      false
    );
  });

  describe('kick by kick (SB-2133)', () => {
    // #12853: IFA (away) won 3-1 on pens, kicking first.
    const kick = (id, team_id, penalty_scored, player_name = null) => ({
      id,
      event_type: 'penalty_kick',
      team_id,
      penalty_scored,
      player_name,
      created_at: `2026-12-12T16:0${id}:00Z`,
    });
    const kicksFor = m => [
      // Newest first, as /live/events returns them: the page reorders.
      kick(5, m.away_team_id, true, 'Saverio Z'),
      kick(4, m.home_team_id, false),
      kick(3, m.away_team_id, true, 'Tomoya M'),
      kick(2, m.home_team_id, true),
      kick(1, m.away_team_id, true, 'Eddie L'),
    ];
    const mountWithKicks = async (match, events) => {
      mockAuthStore.apiRequest = createMockApiRequestForMatch(match, events);
      const wrapper = mountMatchDetailView();
      await flushPromises();
      return wrapper;
    };
    const pensMatch = () =>
      shootout({ home_penalty_score: 1, away_penalty_score: 3 });

    it('lists each side in kick order, an unrecorded kicker as a dash', async () => {
      const m = pensMatch();
      const wrapper = await mountWithKicks(m, kicksFor(m));

      const away = wrapper
        .findAll('[data-testid="match-shootout-away"]')
        .map(r => r.text());
      expect(away).toEqual(['✓ Eddie L', '✓ Tomoya M', '✓ Saverio Z']);
      const home = wrapper
        .findAll('[data-testid="match-shootout-home"]')
        .map(r => r.text());
      expect(home).toEqual(['— ✓', '— ✕']);
    });

    it('a saved kick names the keeper (SB-2134)', async () => {
      const m = pensMatch();
      const events = kicksFor(m).map(k =>
        k.id === 4 ? { ...k, saved_by_player_name: 'Cole R' } : k
      );
      const wrapper = await mountWithKicks(m, events);
      const home = wrapper
        .findAll('[data-testid="match-shootout-home"]')
        .map(r => r.text().replace(/\s+/g, ' '));
      expect(home).toEqual(['— ✓', 'saved by Cole R · — ✕']);
      expect(
        wrapper.findAll('[data-testid="match-shootout-save"]')
      ).toHaveLength(1);
    });

    it('kicks are not goals', async () => {
      const m = pensMatch();
      const wrapper = await mountWithKicks(m, kicksFor(m));
      expect(wrapper.text()).not.toMatch(/Eddie L \d/);
      expect(
        wrapper.findAll('[data-testid="match-shootout-away"]')
      ).toHaveLength(3);
    });

    it('no section for a PK score with no kicks recorded', async () => {
      const wrapper = await mountWithKicks(pensMatch(), []);
      expect(wrapper.find('[data-testid="match-shootout"]').exists()).toBe(
        false
      );
      expect(wrapper.find('[data-testid="penalty-display"]').exists()).toBe(
        true
      );
    });

    it('no section for kicks without a PK score', async () => {
      const m = createCompletedMatch();
      const wrapper = await mountWithKicks(m, kicksFor(m));
      expect(wrapper.find('[data-testid="match-shootout"]').exists()).toBe(
        false
      );
    });
  });

  it('shows no shootout on a match with no result yet', async () => {
    const wrapper = await mountWith(
      createMockMatch({ home_penalty_score: 4, away_penalty_score: 2 })
    );

    expect(wrapper.find('[data-testid="penalty-display"]').exists()).toBe(
      false
    );
  });

  // ===========================================================================
  // TESTS: MATCH OF THE WEEK SECTION (SB-1577)
  // ===========================================================================

  describe('match of the week section (SB-1577)', () => {
    const mountMotw = async props => {
      const match = createMockMatch();
      mockAuthStore.apiRequest = createMockApiRequestForMatch(match);
      const wrapper = mountMatchDetailView({ props });
      await flushPromises();
      return wrapper;
    };

    it('renders nothing when the match is not the pick', async () => {
      const w = await mountMotw({
        isMotw: false,
        motwBlurb: 'x',
        motwReasons: [{ text: 'y' }],
      });
      expect(w.find('[data-testid="motw-detail"]').exists()).toBe(false);
    });

    it('renders nothing when the pick has no blurb and no reasons', async () => {
      const w = await mountMotw({ isMotw: true, motwReasons: [] });
      expect(w.find('[data-testid="motw-detail"]').exists()).toBe(false);
    });

    it('shows the blurb alone when reasons are null', async () => {
      const w = await mountMotw({
        isMotw: true,
        motwBlurb: 'Top two collide',
        motwReasons: null,
      });
      expect(w.find('[data-testid="motw-detail-blurb"]').text()).toBe(
        'Top two collide'
      );
      expect(w.find('[data-testid="motw-reasons"]').exists()).toBe(false);
    });

    it('shows the reasons with their markers', async () => {
      const w = await mountMotw({
        isMotw: true,
        motwReasons: [
          { text: '1st vs 3rd', kind: 'standings' },
          { text: 'Unbeaten', kind: 'form' },
        ],
      });
      expect(w.find('[data-testid="motw-detail"]').exists()).toBe(true);
      expect(w.findAll('[data-testid="motw-reason"]')).toHaveLength(2);
    });
  });
});

describe('MatchDetailView — live-scoring hint (SB-1800)', () => {
  const mountAs = async (matchOverrides, authOverrides = {}) => {
    mockAuthStore = createMockAuthStore({
      isAdmin: { value: false },
      ...authOverrides,
    });
    mockAuthStore.apiRequest = createMockApiRequestForMatch(
      createMockMatch({ home_team_id: 1, away_team_id: 2, ...matchOverrides })
    );
    const wrapper = mountMatchDetailView();
    await flushPromises();
    return wrapper;
  };
  const hint = w => w.find('[data-testid="live-scoring-hint"]');

  beforeEach(() => vi.clearAllMocks());

  it('shows only the small toggle on a tournament match', async () => {
    const w = await mountAs({ match_type_name: 'Tournament' });
    expect(hint(w).exists()).toBe(true);
    expect(w.find('[data-testid="live-scoring-hint-panel"]').exists()).toBe(
      false
    );
  });

  it('reveals the line and the roles link on tap, with no request action', async () => {
    const w = await mountAs({ match_type_name: 'Tournament' });
    await w.get('[data-testid="live-scoring-hint-toggle"]').trigger('click');
    const panel = w.get('[data-testid="live-scoring-hint-panel"]');
    expect(panel.text()).toContain('Team managers can live score matches');
    expect(panel.text()).toContain('Learn about manager roles');
    expect(panel.findAll('button')).toHaveLength(1);
    expect(panel.text()).not.toMatch(/claim|request|apply/i);
  });

  it('opens the shared Manager roles page from the link', async () => {
    const { useManagerRolesPage } =
      await import('@/composables/useManagerRolesPage');
    useManagerRolesPage().close();
    const w = await mountAs({ match_type_name: 'Tournament' });
    await w.get('[data-testid="live-scoring-hint-toggle"]').trigger('click');
    await w.get('[data-testid="live-scoring-hint-roles"]').trigger('click');
    expect(useManagerRolesPage().isOpen.value).toBe(true);
    useManagerRolesPage().close();
  });

  it('is not shown on league matches', async () => {
    const w = await mountAs({ match_type_name: 'League' });
    expect(hint(w).exists()).toBe(false);
  });

  it('is not shown to a manager of either team (they have the controls)', async () => {
    const w = await mountAs(
      { match_type_name: 'Tournament' },
      { isTeamManager: { value: true }, userTeamId: { value: 2 } }
    );
    expect(hint(w).exists()).toBe(false);
  });
});
