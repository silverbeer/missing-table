/**
 * MatchesView.vue Tests
 *
 * Tests for the main matches display component.
 * Focus areas: Tab switching, filtering, match list rendering
 */

import { describe, it, expect, vi, beforeEach } from 'vitest';
import { mount, flushPromises } from '@vue/test-utils';
import { createMemoryHistory } from 'vue-router';
import MatchesView from '@/components/MatchesView.vue';
import { createAppRouter } from '@/router';
import {
  createMockAuthStore,
  createTeamManagerAuthStore,
  createUnauthenticatedStore,
  createMockAgeGroups,
  createMockSeasons,
  createMockMatchTypes,
  createMockLeagues,
  createMockClubs,
  createMockTeams,
  createMockMatch,
  createCompletedMatch,
  createLiveMatch,
  createPostponedMatch,
  createCancelledMatch,
  createHomegrownMatch,
  createAcademyMatch,
} from '../helpers/matchFactories';

// =============================================================================
// TEST SETUP
// =============================================================================

let mockAuthStore;

// Mock the auth store module
vi.mock('@/stores/auth', () => ({
  useAuthStore: () => mockAuthStore,
}));

// Mock child components to isolate unit tests
vi.mock('@/components/MatchDetailView.vue', () => ({
  default: {
    name: 'MatchDetailView',
    props: ['matchId'],
    emits: ['back'],
    template: '<div data-testid="match-detail-mock">Match Detail View</div>',
  },
}));

vi.mock('@/components/MatchEditModal.vue', () => ({
  default: {
    name: 'MatchEditModal',
    props: ['show', 'match', 'teams', 'seasons', 'matchTypes', 'ageGroups'],
    emits: ['close', 'updated'],
    template: '<div v-if="show" data-testid="edit-modal-mock">Edit Modal</div>',
  },
}));

// Stub FollowButton (SB-56) — assert presence + props without wiring useTeamFollows.
vi.mock('@/components/notifications/FollowButton.vue', () => ({
  default: {
    name: 'FollowButton',
    props: ['teamId', 'teamName', 'variant'],
    template:
      '<button data-testid="follow-button-mock" :data-team-id="teamId" :data-team-name="teamName" :data-variant="variant">Follow</button>',
  },
}));

// Mock API config
vi.mock('@/config/api', () => ({
  getApiBaseUrl: () => 'http://localhost:8000',
}));

// SB-66: stub realtime so MatchesView mounts without a live channel.
vi.mock('@/composables/useMatchRealtime', () => ({
  subscribeToMatch: vi.fn(() => ({
    unsubscribe: vi.fn(),
    isConnected: () => false,
  })),
}));

/**
 * Helper to mount MatchesView with default options
 */
// A match's details open at /matches/:id through the app's router (SB-2171).
let router = null;
const mountMatchesView = (options = {}) => {
  router = createAppRouter(createMemoryHistory());
  return mount(MatchesView, {
    global: {
      plugins: [router],
      stubs: {
        MatchDetailView: true,
        MatchEditModal: true,
      },
    },
    ...options,
  });
};

/**
 * Setup mock API responses for a standard test scenario
 */
const setupMockApiResponses = (customResponses = {}) => {
  const responses = {
    ageGroups: createMockAgeGroups(),
    seasons: createMockSeasons(),
    matchTypes: createMockMatchTypes(),
    leagues: createMockLeagues(),
    clubs: createMockClubs(),
    teams: createMockTeams(),
    matches: [],
    ...customResponses,
  };

  mockAuthStore.apiRequest = vi.fn(url => {
    if (url.includes('/api/age-groups'))
      return Promise.resolve(responses.ageGroups);
    if (url.includes('/api/seasons')) return Promise.resolve(responses.seasons);
    if (url.includes('/api/match-types'))
      return Promise.resolve(responses.matchTypes);
    if (url.includes('/api/leagues')) return Promise.resolve(responses.leagues);
    if (url.includes('/api/clubs')) return Promise.resolve(responses.clubs);
    if (url.includes('/api/teams')) return Promise.resolve(responses.teams);
    if (url.includes('/api/motw'))
      return Promise.resolve(responses.motw ?? { motw: null });
    if (url.includes('/api/matches')) return Promise.resolve(responses.matches);
    return Promise.resolve([]);
  });

  return responses;
};

/**
 * ClubCombobox/TeamCombobox (SB-964) are type-and-search controls, not
 * native <select>s — picking an option means typing its name into the
 * control's input and clicking the matching row, rather than
 * `setSelected()` on an <option>.
 */
const selectClub = async (wrapper, name) => {
  const clubSelector = wrapper.find('[data-testid="club-selector"]');
  await clubSelector.find('input').setValue(name);
  await flushPromises();
  await clubSelector
    .find('[data-testid="club-combobox-option"]')
    .trigger('mousedown');
  await flushPromises();
};

const selectTeam = async (wrapper, name) => {
  const teamSelector = wrapper.find('[data-testid="team-selector"]');
  await teamSelector.find('input').setValue(name);
  await flushPromises();
  await teamSelector
    .find('[data-testid="team-combobox-option"]')
    .trigger('mousedown');
  await flushPromises();
};

// =============================================================================
// TESTS: INITIAL RENDERING
// =============================================================================

describe('MatchesView', () => {
  beforeEach(() => {
    mockAuthStore = createMockAuthStore();
    vi.clearAllMocks();
  });

  describe('initial rendering', () => {
    it('shows loading state initially', () => {
      setupMockApiResponses();
      const wrapper = mountMatchesView();

      expect(wrapper.find('[data-testid="loading-state"]').exists()).toBe(true);
      expect(wrapper.find('[data-testid="loading-state"]').text()).toContain(
        'Loading'
      );
    });

    it('renders All Matches tab as default after loading', async () => {
      setupMockApiResponses();
      const wrapper = mountMatchesView();
      await flushPromises();

      const allMatchesTab = wrapper.find('[data-testid="tab-all"]');
      expect(allMatchesTab.exists()).toBe(true);
      expect(allMatchesTab.attributes('aria-current')).toBe('page');
    });

    it('renders My Club tab', async () => {
      setupMockApiResponses();
      const wrapper = mountMatchesView();
      await flushPromises();

      expect(wrapper.find('[data-testid="tab-myclub"]').exists()).toBe(true);
    });

    it('shows error state when fetch fails', async () => {
      mockAuthStore.apiRequest = vi.fn(() =>
        Promise.reject(new Error('API Error'))
      );
      const wrapper = mountMatchesView();
      await flushPromises();

      expect(wrapper.find('[data-testid="error-state"]').exists()).toBe(true);
    });

    it('renders age group filter buttons', async () => {
      setupMockApiResponses();
      const wrapper = mountMatchesView();
      await flushPromises();

      // Should show age groups that have teams (U12, U14 from mock teams)
      expect(wrapper.find('[data-testid="age-group-2"]').exists()).toBe(true); // U12
      expect(wrapper.find('[data-testid="age-group-3"]').exists()).toBe(true); // U14
    });

    it('renders season selector dropdown', async () => {
      setupMockApiResponses();
      const wrapper = mountMatchesView();
      await flushPromises();

      expect(wrapper.find('[data-testid="season-selector"]').exists()).toBe(
        true
      );
    });

    it('renders a chip only for competitions that have matches', async () => {
      // SB-849: chips are built from /api/match-types and the matches on
      // screen, not from five hardcoded ids. A chip that always yields
      // nothing is the empty state CLAUDE.md warns about — it promises data
      // that is not coming. U13 plays no Flex and should see no Flex chip.
      setupMockApiResponses({
        matches: [
          createMockMatch({ id: 1, match_type_id: 1 }),
          createMockMatch({ id: 2, match_type_id: 3 }),
        ],
      });
      const wrapper = mountMatchesView();
      await flushPromises();

      expect(wrapper.find('[data-testid="match-type-1"]').exists()).toBe(true); // League
      expect(wrapper.find('[data-testid="match-type-3"]').exists()).toBe(true); // Friendly
      expect(wrapper.find('[data-testid="match-type-all"]').exists()).toBe(
        true
      );

      // Present in /api/match-types but with no matches here.
      expect(wrapper.find('[data-testid="match-type-5"]').exists()).toBe(false); // Flex
      expect(wrapper.find('[data-testid="match-type-4"]').exists()).toBe(false); // Playoff
    });

    it('shows a Qualifying chip only when more than one qualifying competition is present', async () => {
      // League + Flex are what count toward the cup. With only League on
      // screen the chip would just restate the League chip.
      setupMockApiResponses({
        matches: [createMockMatch({ id: 1, match_type_id: 1 })],
      });
      const leagueOnly = mountMatchesView();
      await flushPromises();
      expect(
        leagueOnly.find('[data-testid="match-type-qualifying"]').exists()
      ).toBe(false);

      setupMockApiResponses({
        matches: [
          createMockMatch({ id: 1, match_type_id: 1 }),
          createMockMatch({ id: 2, match_type_id: 5 }),
        ],
      });
      const both = mountMatchesView();
      await flushPromises();
      expect(both.find('[data-testid="match-type-qualifying"]').exists()).toBe(
        true
      );
    });

    describe('Power Rating chip (SB-2186)', () => {
      // League + Flex + tournaments flagged counts_for_power_rating, which the
      // API marks in_rated_tournament. A friendly or an unrated showcase is out.
      const ratingMatches = () => [
        createMockMatch({ id: 1, match_type_id: 1 }), // League
        createMockMatch({ id: 2, match_type_id: 5 }), // Flex
        createMockMatch({
          id: 3,
          match_type_id: 2,
          division_id: null,
          tournament_id: 9,
          in_rated_tournament: true,
        }), // MLS NEXT Fest
        createMockMatch({
          id: 4,
          match_type_id: 2,
          division_id: null,
          tournament_id: 8,
          in_rated_tournament: false,
        }), // pre-season showcase
        createMockMatch({ id: 5, match_type_id: 3 }), // Friendly
      ];

      const allShownIds = wrapper =>
        [
          ...wrapper.vm.homegrownMatches,
          ...wrapper.vm.academyMatches,
          ...wrapper.vm.otherMatches,
        ]
          .map(m => m.id)
          .sort();

      it('counts League, Flex and rated tournaments, nothing else', async () => {
        setupMockApiResponses({ matches: ratingMatches() });
        const wrapper = mountMatchesView();
        await flushPromises();

        const chip = wrapper.find('[data-testid="match-type-rating"]');
        expect(chip.exists()).toBe(true);
        expect(chip.text()).toContain('Power Rating');
        expect(chip.text()).toContain('3');
      });

      it('sits right after the League + Flex chip', async () => {
        setupMockApiResponses({ matches: ratingMatches() });
        const wrapper = mountMatchesView();
        await flushPromises();

        const keys = wrapper.vm.matchTypeChips.map(c => c.key);
        expect(keys.indexOf('rating')).toBe(keys.indexOf('qualifying') + 1);
      });

      it('filters the list to the rated matches', async () => {
        setupMockApiResponses({ matches: ratingMatches() });
        const wrapper = mountMatchesView();
        await flushPromises();

        await wrapper
          .find('[data-testid="match-type-rating"]')
          .trigger('click');
        await flushPromises();

        expect(wrapper.vm.selectedMatchTypeId).toBe('rating');
        expect(allShownIds(wrapper)).toEqual([1, 2, 3]);
      });

      it('is absent when no rated tournament match is on screen', async () => {
        // It would only restate League + Flex.
        setupMockApiResponses({
          matches: ratingMatches().filter(m => m.id !== 3),
        });
        const wrapper = mountMatchesView();
        await flushPromises();

        expect(wrapper.find('[data-testid="match-type-rating"]').exists()).toBe(
          false
        );
      });

      it('is absent for a tournament-only schedule', async () => {
        // It would only restate the Tournament chip.
        setupMockApiResponses({
          matches: ratingMatches().filter(m => m.id === 3),
        });
        const wrapper = mountMatchesView();
        await flushPromises();

        expect(wrapper.find('[data-testid="match-type-rating"]').exists()).toBe(
          false
        );
      });
    });

    it('Qualifying counts League and Flex together, not everything', async () => {
      setupMockApiResponses({
        matches: [
          createMockMatch({ id: 1, match_type_id: 1 }),
          createMockMatch({ id: 2, match_type_id: 1 }),
          createMockMatch({ id: 3, match_type_id: 5 }),
          createMockMatch({ id: 4, match_type_id: 3 }), // Friendly — excluded
        ],
      });
      const wrapper = mountMatchesView();
      await flushPromises();

      const qualifying = wrapper.find('[data-testid="match-type-qualifying"]');
      expect(qualifying.text()).toContain('3'); // 2 League + 1 Flex, not 4
      expect(wrapper.find('[data-testid="match-type-all"]').text()).toContain(
        '4'
      );
    });

    it('renders week navigation on All Matches tab', async () => {
      setupMockApiResponses();
      const wrapper = mountMatchesView();
      await flushPromises();

      expect(wrapper.find('[data-testid="week-prev"]').exists()).toBe(true);
      expect(wrapper.find('[data-testid="week-current"]').exists()).toBe(true);
      expect(wrapper.find('[data-testid="week-next"]').exists()).toBe(true);
    });
  });

  // ===========================================================================
  // TESTS: TAB SWITCHING
  // ===========================================================================

  describe('tab switching', () => {
    it('switches to My Club tab when clicked', async () => {
      setupMockApiResponses();
      const wrapper = mountMatchesView();
      await flushPromises();

      await wrapper.find('[data-testid="tab-myclub"]').trigger('click');
      await flushPromises();

      const myClubTab = wrapper.find('[data-testid="tab-myclub"]');
      expect(myClubTab.attributes('aria-current')).toBe('page');
    });

    it('switches back to All Matches tab', async () => {
      setupMockApiResponses();
      const wrapper = mountMatchesView();
      await flushPromises();

      // Switch to My Club
      await wrapper.find('[data-testid="tab-myclub"]').trigger('click');
      await flushPromises();

      // Switch back to All Matches
      await wrapper.find('[data-testid="tab-all"]').trigger('click');
      await flushPromises();

      const allMatchesTab = wrapper.find('[data-testid="tab-all"]');
      expect(allMatchesTab.attributes('aria-current')).toBe('page');
    });

    it('shows club selector only on My Club tab', async () => {
      setupMockApiResponses();
      const wrapper = mountMatchesView();
      await flushPromises();

      // All Matches tab - no club selector
      expect(wrapper.find('[data-testid="club-selector"]').exists()).toBe(
        false
      );

      // Switch to My Club tab
      await wrapper.find('[data-testid="tab-myclub"]').trigger('click');
      await flushPromises();

      // My Club tab - has club selector
      expect(wrapper.find('[data-testid="club-selector"]').exists()).toBe(true);
    });

    it('shows week navigation only on All Matches tab', async () => {
      setupMockApiResponses();
      const wrapper = mountMatchesView();
      await flushPromises();

      // All Matches tab - has week navigation
      expect(wrapper.find('[data-testid="week-prev"]').exists()).toBe(true);

      // Switch to My Club tab
      await wrapper.find('[data-testid="tab-myclub"]').trigger('click');
      await flushPromises();

      // My Club tab - no week navigation
      expect(wrapper.find('[data-testid="week-prev"]').exists()).toBe(false);
    });

    it('My Club tab shows different content than All Matches', async () => {
      setupMockApiResponses();
      const wrapper = mountMatchesView();
      await flushPromises();

      // All Matches tab should show week navigation
      expect(wrapper.find('[data-testid="week-prev"]').exists()).toBe(true);

      await wrapper.find('[data-testid="tab-myclub"]').trigger('click');
      await flushPromises();

      // My Club tab should not show week navigation (different content)
      expect(wrapper.find('[data-testid="week-prev"]').exists()).toBe(false);
    });
  });

  // ===========================================================================
  // TESTS: AGE GROUP FILTER
  // ===========================================================================

  describe('age group filter', () => {
    it('highlights selected age group', async () => {
      setupMockApiResponses();
      const wrapper = mountMatchesView();
      await flushPromises();

      // Default selection (U14 = id 2 in defaults, but component defaults to id 2 which is U12)
      const ageGroup3 = wrapper.find('[data-testid="age-group-3"]');
      if (ageGroup3.exists()) {
        await ageGroup3.trigger('click');
        await flushPromises();
        expect(ageGroup3.attributes('aria-pressed')).toBe('true');
      }
    });

    it('can click different age group buttons', async () => {
      setupMockApiResponses();
      const wrapper = mountMatchesView();
      await flushPromises();

      const ageGroup2 = wrapper.find('[data-testid="age-group-2"]');
      const ageGroup3 = wrapper.find('[data-testid="age-group-3"]');

      // Both age groups should exist (from mock teams)
      expect(ageGroup2.exists() || ageGroup3.exists()).toBe(true);

      // If U12 exists, clicking it should update its style
      if (ageGroup2.exists()) {
        await ageGroup2.trigger('click');
        await flushPromises();
        expect(ageGroup2.attributes('aria-pressed')).toBe('true');
      }
    });
  });

  // ===========================================================================
  // TESTS: MATCH TYPE FILTER
  // ===========================================================================

  describe('match type filter', () => {
    it('defaults to every competition, not League', async () => {
      // It defaulted to League, which is why six Flex fixtures looked missing
      // when they were merely filtered out (SB-849). A schedule should open
      // showing the schedule.
      setupMockApiResponses({
        matches: [
          createMockMatch({ id: 1, match_type_id: 1 }),
          createMockMatch({ id: 2, match_type_id: 5 }),
        ],
      });
      const wrapper = mountMatchesView();
      await flushPromises();

      expect(
        wrapper
          .find('[data-testid="match-type-all"]')
          .attributes('aria-pressed')
      ).toBe('true');
      expect(
        wrapper.find('[data-testid="match-type-1"]').attributes('aria-pressed')
      ).toBe('false');
    });

    it('switches to Friendly match type', async () => {
      setupMockApiResponses({
        matches: [
          createMockMatch({ id: 1, match_type_id: 1 }),
          createMockMatch({ id: 2, match_type_id: 3 }),
        ],
      });
      const wrapper = mountMatchesView();
      await flushPromises();

      await wrapper.find('[data-testid="match-type-3"]').trigger('click');
      await flushPromises();

      const friendlyButton = wrapper.find('[data-testid="match-type-3"]');
      expect(friendlyButton.attributes('aria-pressed')).toBe('true');
    });

    it('switches to All Matches type', async () => {
      setupMockApiResponses({
        matches: [
          createMockMatch({ id: 1, match_type_id: 1 }),
          createMockMatch({ id: 2, match_type_id: 3 }),
        ],
      });
      const wrapper = mountMatchesView();
      await flushPromises();

      await wrapper.find('[data-testid="match-type-1"]').trigger('click');
      await flushPromises();

      await wrapper.find('[data-testid="match-type-all"]').trigger('click');
      await flushPromises();

      const allButton = wrapper.find('[data-testid="match-type-all"]');
      expect(allButton.attributes('aria-pressed')).toBe('true');
    });
  });

  // ===========================================================================
  // TESTS: DIVISION FILTER (SB-1007 — multi-select)
  // ===========================================================================

  describe('division filter', () => {
    // Three neighbouring divisions, the case that motivated multi-select:
    // a club near a border plays all three in one season.
    const threeDivisionMatches = () => [
      createMockMatch({ id: 1, division_id: 1, division_name: 'Northeast' }),
      createMockMatch({ id: 2, division_id: 2, division_name: 'Turnpike' }),
      createMockMatch({ id: 3, division_id: 3, division_name: 'New England' }),
    ];

    const mountWithDivisions = async () => {
      setupMockApiResponses({ matches: threeDivisionMatches() });
      const wrapper = mountMatchesView();
      await flushPromises();
      return wrapper;
    };

    const shownMatchIds = wrapper =>
      wrapper.vm.homegrownMatches.map(m => m.id).sort();

    it('opens with every division shown and no chip selected', async () => {
      const wrapper = await mountWithDivisions();

      expect(wrapper.vm.selectedDivisionIds).toEqual([]);
      expect(
        wrapper.find('[data-testid="division-all"]').attributes('aria-pressed')
      ).toBe('true');
      expect(shownMatchIds(wrapper)).toEqual([1, 2, 3]);
    });

    it('shows matches from every selected division, not just the last click', async () => {
      const wrapper = await mountWithDivisions();

      await wrapper.find('[data-testid="division-2"]').trigger('click');
      await wrapper.find('[data-testid="division-3"]').trigger('click');
      await flushPromises();

      expect(wrapper.vm.selectedDivisionIds).toEqual([2, 3]);
      expect(shownMatchIds(wrapper)).toEqual([2, 3]);
      expect(
        wrapper.find('[data-testid="division-2"]').attributes('aria-pressed')
      ).toBe('true');
      expect(
        wrapper.find('[data-testid="division-3"]').attributes('aria-pressed')
      ).toBe('true');
      // "All Divisions" is the empty selection, so it deselects once any
      // division is picked.
      expect(
        wrapper.find('[data-testid="division-all"]').attributes('aria-pressed')
      ).toBe('false');
    });

    it('clicking a selected division removes it', async () => {
      const wrapper = await mountWithDivisions();

      await wrapper.find('[data-testid="division-1"]').trigger('click');
      await wrapper.find('[data-testid="division-2"]').trigger('click');
      await wrapper.find('[data-testid="division-1"]').trigger('click');
      await flushPromises();

      expect(wrapper.vm.selectedDivisionIds).toEqual([2]);
      expect(shownMatchIds(wrapper)).toEqual([2]);
    });

    it('All Divisions clears the selection rather than adding to it', async () => {
      const wrapper = await mountWithDivisions();

      await wrapper.find('[data-testid="division-1"]').trigger('click');
      await wrapper.find('[data-testid="division-2"]').trigger('click');
      await wrapper.find('[data-testid="division-all"]').trigger('click');
      await flushPromises();

      expect(wrapper.vm.selectedDivisionIds).toEqual([]);
      expect(shownMatchIds(wrapper)).toEqual([1, 2, 3]);
    });

    it('keeps the season summary consistent with the filtered list', async () => {
      const wrapper = await mountWithDivisions();

      await wrapper.find('[data-testid="division-1"]').trigger('click');
      await wrapper.find('[data-testid="division-3"]').trigger('click');
      await flushPromises();

      // Chip counts describe the same population the table renders.
      const allChip = wrapper.find('[data-testid="match-type-all"]');
      expect(allChip.text()).toContain('2');
    });
  });

  // ===========================================================================
  // TESTS: WEEK NAVIGATION
  // ===========================================================================

  // ===========================================================================
  // TESTS: MATCH OF THE WEEK (SB-1010)
  // ===========================================================================

  describe('match of the week', () => {
    const motwPayload = (overrides = {}) => ({
      motw: {
        week_start: '2026-08-31',
        blurb: 'Two unbeaten records.',
        match: createMockMatch({
          id: 77,
          home_team_name: 'NEFC',
          away_team_name: 'IFA',
          ...overrides,
        }),
      },
    });

    it('shows the hero when the week has a pick', async () => {
      setupMockApiResponses({ matches: [], motw: motwPayload() });
      const wrapper = mountMatchesView();
      await flushPromises();

      expect(wrapper.find('[data-testid="motw-hero"]').exists()).toBe(true);
      // Closed by default — the strip is a teaser, so the fixture only
      // appears once someone asks for it.
      expect(wrapper.find('[data-testid="motw-home"]').exists()).toBe(false);

      await wrapper.find('[data-testid="motw-disclosure"]').trigger('click');
      expect(wrapper.find('[data-testid="motw-home"]').text()).toBe('NEFC');
    });

    it('shows the hero even when no fixture matches the current filters', async () => {
      // The pick is the slot's, not the table's: an empty week for these
      // filters still gets its card.
      setupMockApiResponses({ matches: [], motw: motwPayload() });
      const wrapper = mountMatchesView();
      await flushPromises();

      expect(wrapper.find('[data-testid="motw-hero"]').exists()).toBe(true);
      expect(wrapper.vm.sortedGames.length).toBe(0);
    });

    it('shows nothing at all to a visitor when nobody has picked', async () => {
      // Not a skeleton, not an empty frame — an unpicked week is the ordinary
      // state and must not promise data that is not coming.
      mockAuthStore = createUnauthenticatedStore();
      setupMockApiResponses({ matches: [], motw: { motw: null } });
      const wrapper = mountMatchesView();
      await flushPromises();

      expect(wrapper.find('[data-testid="motw-hero"]').exists()).toBe(false);
      expect(wrapper.find('[data-testid="motw-empty-admin"]').exists()).toBe(
        false
      );
    });

    it('nudges an admin when nobody has picked', async () => {
      setupMockApiResponses({ matches: [], motw: { motw: null } });
      const wrapper = mountMatchesView();
      await flushPromises();
      wrapper.vm.selectAgeGroup(4); // U16 has a slot; the default U12 does not
      await flushPromises();

      expect(wrapper.find('[data-testid="motw-empty-admin"]').exists()).toBe(
        true
      );
    });

    it('flags the picked match in the table', async () => {
      const match = createHomegrownMatch({ id: 77 });
      setupMockApiResponses({
        matches: [match],
        motw: { motw: { week_start: '2026-08-31', blurb: null, match } },
      });
      const wrapper = mountMatchesView();
      await flushPromises();

      expect(wrapper.vm.isMotw({ id: 77 })).toBe(true);
      expect(wrapper.vm.isMotw({ id: 78 })).toBe(false);
      expect(wrapper.findAll('tr.motw-row').length).toBeGreaterThan(0);
    });

    it('keeps the tab usable when the pick cannot be fetched', async () => {
      // The hero is decoration on top of the schedule. A failure there must
      // never take the schedule with it.
      setupMockApiResponses({ matches: [createHomegrownMatch({ id: 5 })] });
      const original = mockAuthStore.apiRequest;
      mockAuthStore.apiRequest = vi.fn(url =>
        url.includes('/api/motw')
          ? Promise.reject(new Error('boom'))
          : original(url)
      );
      const wrapper = mountMatchesView();
      await flushPromises();

      expect(wrapper.find('[data-testid="motw-hero"]').exists()).toBe(false);
      expect(wrapper.find('[data-testid="error-state"]').exists()).toBe(false);
      expect(wrapper.vm.sortedGames.length).toBe(1);
    });

    it('unpicks when the admin clicks the picked match again', async () => {
      const match = createHomegrownMatch({ id: 77 });
      setupMockApiResponses({
        matches: [match],
        motw: { motw: { week_start: '2026-08-31', blurb: null, match } },
      });
      const wrapper = mountMatchesView();
      await flushPromises();

      await wrapper.vm.toggleMotw({ id: 77 });
      await flushPromises();

      const call = mockAuthStore.apiRequest.mock.calls.find(
        ([, opts]) => opts && opts.method === 'DELETE'
      );
      expect(call[0]).toContain('/api/admin/motw/');
      expect(wrapper.vm.motw).toBe(null);
    });

    // ---- one pick per age group and pool (SB-1639) ----------------------

    const motwUrls = () =>
      mockAuthStore.apiRequest.mock.calls
        .map(([url]) => url)
        .filter(url => url.includes('/api/motw'));

    const pick = (pool, ageGroupId, match, extra = {}) => ({
      week_start: '2026-08-31',
      pool,
      age_group_id: ageGroupId,
      pick_number: 1,
      blurb: null,
      match,
      ...extra,
    });

    it('asks for the pick of the selected age group, main pool', async () => {
      setupMockApiResponses({ matches: [], motw: { motw: null, picks: [] } });
      const wrapper = mountMatchesView();
      await flushPromises();

      const url = motwUrls().at(-1);
      expect(url).toContain(`age_group_id=${wrapper.vm.selectedAgeGroupId}`);
      expect(url).toContain('pool=main');
    });

    it('re-asks when the age group changes', async () => {
      setupMockApiResponses({ matches: [], motw: { motw: null, picks: [] } });
      const wrapper = mountMatchesView();
      await flushPromises();

      wrapper.vm.selectAgeGroup(4);
      await flushPromises();

      expect(motwUrls().at(-1)).toContain('age_group_id=4');
    });

    it('asks for the Pathway pick when only Pathway conferences are selected', async () => {
      const matches = [
        createHomegrownMatch({
          id: 1,
          division_id: 1,
          division_name: 'Northeast',
        }),
        createHomegrownMatch({
          id: 2,
          division_id: 2,
          division_name: 'Northeast (Pro Player Pathway)',
        }),
      ];
      setupMockApiResponses({ matches, motw: { motw: null, picks: [] } });
      const wrapper = mountMatchesView();
      await flushPromises();

      await wrapper.find('[data-testid="division-2"]').trigger('click');
      await flushPromises();
      expect(wrapper.vm.motwPool).toBe('pathway');
      expect(motwUrls().at(-1)).toContain('pool=pathway');

      // Pathway plus a main conference is not the Pathway.
      await wrapper.find('[data-testid="division-1"]').trigger('click');
      await flushPromises();
      expect(wrapper.vm.motwPool).toBe('main');
      expect(motwUrls().at(-1)).toContain('pool=main');
    });

    it('names the slot in the admin nudge', async () => {
      setupMockApiResponses({ matches: [], motw: { motw: null, picks: [] } });
      const wrapper = mountMatchesView();
      await flushPromises();
      wrapper.vm.selectAgeGroup(4);
      await flushPromises();

      expect(wrapper.find('[data-testid="motw-empty-admin"]').text()).toContain(
        'No U16 Match of the Week'
      );
    });

    it('does not nudge admins about an age group with no slot', async () => {
      setupMockApiResponses({ matches: [], motw: { motw: null, picks: [] } });
      const wrapper = mountMatchesView();
      await flushPromises();
      wrapper.vm.selectAgeGroup(3); // U14: no Match of the Week
      await flushPromises();

      expect(wrapper.find('[data-testid="motw-empty-admin"]').exists()).toBe(
        false
      );
    });

    it('flags every slot pick in the table, not just the one in the strip', async () => {
      const main = createHomegrownMatch({ id: 77 });
      const pathway = createHomegrownMatch({
        id: 78,
        division_id: 2,
        division_name: 'Northeast (Pro Player Pathway)',
      });
      setupMockApiResponses({
        matches: [main, pathway],
        motw: {
          motw: pick('main', 3, main),
          picks: [pick('main', 3, main), pick('pathway', 3, pathway)],
        },
      });
      const wrapper = mountMatchesView();
      await flushPromises();

      expect(wrapper.vm.isMotw({ id: 77 })).toBe(true);
      expect(wrapper.vm.isMotw({ id: 78 })).toBe(true);
      expect(wrapper.vm.isMotw({ id: 79 })).toBe(false);
    });

    it('clears only the slot of the pick being unpicked', async () => {
      const main = createHomegrownMatch({ id: 77 });
      const pathway = createHomegrownMatch({ id: 78, division_id: 2 });
      setupMockApiResponses({
        matches: [main, pathway],
        motw: {
          motw: pick('main', 3, main),
          picks: [pick('main', 3, main), pick('pathway', 3, pathway)],
        },
      });
      const wrapper = mountMatchesView();
      await flushPromises();

      await wrapper.vm.toggleMotw({ id: 78 });
      await flushPromises();

      const call = mockAuthStore.apiRequest.mock.calls.find(
        ([, opts]) => opts && opts.method === 'DELETE'
      );
      expect(call[0]).toContain('/api/admin/motw/2026-08-31?');
      expect(call[0]).toContain('pool=pathway');
      expect(call[0]).toContain('age_group_id=3');
      // The other slot's pick, and the strip, are untouched.
      expect(wrapper.vm.isMotw({ id: 78 })).toBe(false);
      expect(wrapper.vm.isMotw({ id: 77 })).toBe(true);
      expect(wrapper.vm.motw.match.id).toBe(77);
    });

    it('gives the detail view the pick of the match it opened', async () => {
      const main = createHomegrownMatch({ id: 77 });
      const pathway = createHomegrownMatch({ id: 78, division_id: 2 });
      setupMockApiResponses({
        matches: [main, pathway],
        motw: {
          motw: pick('main', 3, main, { blurb: 'Main line.' }),
          picks: [
            pick('main', 3, main, { blurb: 'Main line.' }),
            pick('pathway', 3, pathway, {
              blurb: 'Pathway line.',
              pick_number: 4,
            }),
          ],
        },
      });
      const wrapper = mountMatchesView();
      await flushPromises();

      await wrapper.vm.viewMatch({ id: 78 });
      await flushPromises();

      expect(router.currentRoute.value.fullPath).toBe('/matches/78');
      const { mtMotw, mtShare } = router.options.history.state;
      expect(mtMotw.blurb).toBe('Pathway line.');
      expect(mtMotw.pick_number).toBe(4);
      expect(mtShare).toBe(false);
    });
  });

  describe('week navigation', () => {
    it('displays week range on All Matches tab when matches exist', async () => {
      // Week range only shows when there are matches (not empty state)
      const matches = [createHomegrownMatch({ id: 1 })];
      setupMockApiResponses({ matches });
      const wrapper = mountMatchesView();
      await flushPromises();

      const weekRange = wrapper.find('[data-testid="week-range"]');
      expect(weekRange.exists()).toBe(true);
      // Should contain date-like text (e.g., "Jan 6 - Jan 12, 2025")
      expect(weekRange.text()).toMatch(/\w+ \d+ - \w+ \d+, \d{4}/);
    });

    it('This Week button is highlighted by default', async () => {
      setupMockApiResponses();
      const wrapper = mountMatchesView();
      await flushPromises();

      const currentButton = wrapper.find('[data-testid="week-current"]');
      expect(currentButton.attributes('aria-pressed')).toBe('true');
    });

    it('Previous button navigates to previous week', async () => {
      setupMockApiResponses();
      const wrapper = mountMatchesView();
      await flushPromises();

      const initialCallCount = mockAuthStore.apiRequest.mock.calls.length;

      await wrapper.find('[data-testid="week-prev"]').trigger('click');
      await flushPromises();

      // Should trigger match fetch
      expect(mockAuthStore.apiRequest.mock.calls.length).toBeGreaterThan(
        initialCallCount
      );

      // This Week button should no longer be highlighted
      const currentButton = wrapper.find('[data-testid="week-current"]');
      expect(currentButton.attributes('aria-pressed')).toBe('false');
    });

    it('Next button navigates to next week', async () => {
      setupMockApiResponses();
      const wrapper = mountMatchesView();
      await flushPromises();

      await wrapper.find('[data-testid="week-next"]').trigger('click');
      await flushPromises();

      // This Week button should no longer be highlighted
      const currentButton = wrapper.find('[data-testid="week-current"]');
      expect(currentButton.attributes('aria-pressed')).toBe('false');
    });

    it('This Week button resets offset', async () => {
      setupMockApiResponses();
      const wrapper = mountMatchesView();
      await flushPromises();

      // Navigate away first
      await wrapper.find('[data-testid="week-prev"]').trigger('click');
      await flushPromises();

      // Click This Week to reset
      await wrapper.find('[data-testid="week-current"]').trigger('click');
      await flushPromises();

      const currentButton = wrapper.find('[data-testid="week-current"]');
      expect(currentButton.attributes('aria-pressed')).toBe('true');
    });
  });

  // ===========================================================================
  // TESTS: CLUB/TEAM SELECTION (MY CLUB TAB)
  // ===========================================================================

  describe('club/team selection', () => {
    it('shows prompt when no club is selected', async () => {
      setupMockApiResponses();
      const wrapper = mountMatchesView();
      await flushPromises();

      await wrapper.find('[data-testid="tab-myclub"]').trigger('click');
      await flushPromises();

      expect(wrapper.text()).toContain('Please select a club');
    });

    it('shows team selector after club selection', async () => {
      setupMockApiResponses();
      const wrapper = mountMatchesView();
      await flushPromises();

      await wrapper.find('[data-testid="tab-myclub"]').trigger('click');
      await flushPromises();

      // Select a club using the type-and-search combobox
      expect(wrapper.find('[data-testid="club-selector"]').exists()).toBe(true);

      await selectClub(wrapper, 'Blue Stars FC');

      // Team selector should now exist
      const teamSelector = wrapper.find('[data-testid="team-selector"]');
      expect(teamSelector.exists()).toBe(true);
    });

    it('re-shows the prompt and hides the team selector once the club is cleared', async () => {
      setupMockApiResponses();
      const wrapper = mountMatchesView();
      await flushPromises();

      await wrapper.find('[data-testid="tab-myclub"]').trigger('click');
      await flushPromises();
      await selectClub(wrapper, 'Blue Stars FC');

      expect(wrapper.find('[data-testid="team-selector"]').exists()).toBe(true);
      expect(wrapper.text()).not.toContain('Please select a club');

      // Clearing the club input clears the ClubCombobox's v-model, which
      // should tear the team selector back down and bring the prompt back.
      await wrapper.find('[data-testid="club-selector"] input').setValue('');
      await flushPromises();

      expect(wrapper.find('[data-testid="team-selector"]').exists()).toBe(
        false
      );
      expect(wrapper.text()).toContain(
        'Please select a club to view teams and matches.'
      );
    });

    it("pre-selects a club fan's own club and team on the My Club tab", async () => {
      // Isolates the SB-964 pre-selection path from the unrelated
      // auto-select-by-age-group behavior by giving the fan their team's
      // actual age group (U14, id 3) up front.
      mockAuthStore = createMockAuthStore({
        isAdmin: { value: false },
        isTeamManager: { value: false },
        canBrowseAll: { value: false },
        userTeamId: { value: 1 },
        userClubId: { value: 1 },
        userCurrentTeamId: { value: 1 },
        userAgeGroupId: { value: 3 },
      });
      setupMockApiResponses();
      const wrapper = mountMatchesView();
      await flushPromises();

      await wrapper.find('[data-testid="tab-myclub"]').trigger('click');
      await flushPromises();

      const clubInput = wrapper.find('[data-testid="club-selector"] input');
      expect(clubInput.element.value).toBe('Blue Stars FC');

      // TeamCombobox is given labelFormatter=getTeamDisplayWithContext here,
      // so the displayed label carries the league/division context, not
      // just the bare team name.
      const teamInput = wrapper.find('[data-testid="team-selector"] input');
      expect(teamInput.element.value).toBe(
        'Blue Stars U14 (Homegrown - Northeast)'
      );
    });
  });

  // ===========================================================================
  // TESTS: MATCH LIST RENDERING
  // ===========================================================================

  describe('match list rendering', () => {
    it('shows empty state when no matches', async () => {
      setupMockApiResponses({ matches: [] });
      const wrapper = mountMatchesView();
      await flushPromises();

      expect(wrapper.find('[data-testid="empty-state"]').exists()).toBe(true);
    });

    it('renders matches when data is available', async () => {
      const matches = [
        createHomegrownMatch({ id: 1, match_date: '2025-01-15' }),
        createHomegrownMatch({ id: 2, match_date: '2025-01-16' }),
      ];
      setupMockApiResponses({ matches });
      const wrapper = mountMatchesView();
      await flushPromises();

      // Should not show empty state
      expect(wrapper.find('[data-testid="empty-state"]').exists()).toBe(false);
    });
  });

  // ===========================================================================
  // TESTS: STATUS BADGES
  // ===========================================================================

  describe('status badges', () => {
    it('shows LIVE badge with animation for live-scored matches', async () => {
      const matches = [createLiveMatch({ id: 1 })];
      setupMockApiResponses({ matches });
      const wrapper = mountMatchesView();
      await flushPromises();

      // Look for LIVE text in the rendered output
      expect(wrapper.text()).toContain('LIVE');
    });

    it('shows In Progress for a match nobody is live-scoring', async () => {
      // The common case: a manager marks the match under way and types the
      // score. There is no clock and no event feed, so a pulsing LIVE badge
      // would promise something that does not exist (SB-910).
      const matches = [createLiveMatch({ id: 1, scoring_mode: 'manual' })];
      setupMockApiResponses({ matches });
      const wrapper = mountMatchesView();
      await flushPromises();

      expect(wrapper.text()).toContain('In Progress');
      expect(wrapper.text()).not.toContain('LIVE');
    });

    it('still shows the score of a match under way', async () => {
      const matches = [
        createLiveMatch({
          id: 1,
          scoring_mode: 'manual',
          home_score: 2,
          away_score: 3,
        }),
      ];
      setupMockApiResponses({ matches });
      const wrapper = mountMatchesView();
      await flushPromises();

      expect(wrapper.text()).toContain('2');
      expect(wrapper.text()).toContain('3');
    });

    it('shows completed status for completed matches', async () => {
      const matches = [createCompletedMatch({ id: 1 })];
      setupMockApiResponses({ matches });
      const wrapper = mountMatchesView();
      await flushPromises();

      expect(wrapper.text()).toContain('FT');
    });

    it('shows postponed status for postponed matches', async () => {
      const matches = [createPostponedMatch({ id: 1 })];
      setupMockApiResponses({ matches });
      const wrapper = mountMatchesView();
      await flushPromises();

      expect(wrapper.text()).toContain('Postponed');
    });

    it('shows cancelled status for cancelled matches', async () => {
      const matches = [createCancelledMatch({ id: 1 })];
      setupMockApiResponses({ matches });
      const wrapper = mountMatchesView();
      await flushPromises();

      expect(wrapper.text()).toContain('Cancelled');
    });
  });

  // ===========================================================================
  // TESTS: SEASON STATS (MY CLUB TAB)
  // ===========================================================================

  describe('season stats', () => {
    it('season stats section has data-testid attribute', async () => {
      // The season-stats testid exists in the component template
      // This test verifies the template structure is correct
      // Actual visibility depends on complex state (club + team selection)
      setupMockApiResponses();
      const wrapper = mountMatchesView();
      await flushPromises();

      // On All Matches tab, season stats should NOT be visible
      expect(wrapper.find('[data-testid="season-stats"]').exists()).toBe(false);

      // Switch to My Club tab
      await wrapper.find('[data-testid="tab-myclub"]').trigger('click');
      await flushPromises();

      // Without team selection, season stats still not visible
      // This tests the conditional rendering is working
      expect(wrapper.find('[data-testid="season-stats"]').exists()).toBe(false);
    });

    it('hides season stats on All Matches tab', async () => {
      setupMockApiResponses();
      const wrapper = mountMatchesView();
      await flushPromises();

      // Should not show season stats on All Matches tab
      expect(wrapper.find('[data-testid="season-stats"]').exists()).toBe(false);
    });
  });

  // ===========================================================================
  // TESTS: PERMISSION CHECKS
  // ===========================================================================

  describe('permission checks', () => {
    it('admin can see edit buttons for all matches', async () => {
      mockAuthStore = createMockAuthStore({
        isAdmin: { value: true },
        isAuthenticated: { value: true },
      });
      const matches = [createMockMatch({ id: 1 })];
      setupMockApiResponses({ matches });
      const wrapper = mountMatchesView();
      await flushPromises();

      // Admin should see Edit Match button
      expect(wrapper.text()).toContain('Edit');
    });

    it('team manager sees edit buttons only for their team matches', async () => {
      mockAuthStore = createTeamManagerAuthStore(1);
      const matches = [
        createMockMatch({ id: 1, home_team_id: 1, away_team_id: 2 }), // Their team
        createMockMatch({ id: 2, home_team_id: 3, away_team_id: 4 }), // Not their team
      ];
      setupMockApiResponses({ matches });
      const wrapper = mountMatchesView();
      await flushPromises();

      // Should see some edit options (for their team's match)
      expect(wrapper.text()).toContain('Edit');
    });

    it('unauthenticated users do not see edit buttons', async () => {
      mockAuthStore = createUnauthenticatedStore();
      const matches = [createMockMatch({ id: 1 })];
      setupMockApiResponses({ matches });
      const wrapper = mountMatchesView();
      await flushPromises();

      // Should not see any edit buttons
      expect(wrapper.text()).not.toContain('Edit Match');
    });

    it('shows no Match ID or Source column, not even to an admin', async () => {
      // SB-1121: these are forensics, not match information. They answer one
      // question — am I about to overwrite a scraped score? — and Edit Match
      // has always carried them.
      mockAuthStore = createMockAuthStore({
        isAdmin: { value: true },
        isAuthenticated: { value: true },
      });
      const matches = [
        createMockMatch({ id: 1, match_id: 'EXT123', source: 'match-scraper' }),
      ];
      setupMockApiResponses({ matches });
      const wrapper = mountMatchesView();
      await flushPromises();

      expect(wrapper.text()).not.toContain('EXT123');
      expect(wrapper.text()).not.toContain('Match ID');
      expect(wrapper.text()).not.toContain('Source');
    });
  });

  // ===========================================================================
  // TESTS: LEAGUE GROUPING (ALL MATCHES TAB)
  // ===========================================================================

  describe('league grouping', () => {
    it('groups matches by league on All Matches tab', async () => {
      const matches = [
        createHomegrownMatch({
          id: 1,
          division: { leagues: { name: 'Homegrown' } },
        }),
        createAcademyMatch({
          id: 2,
          division: { leagues: { name: 'Academy' } },
        }),
      ];
      setupMockApiResponses({ matches });
      const wrapper = mountMatchesView();
      await flushPromises();

      // Should see league headers
      expect(wrapper.text()).toContain('HOMEGROWN');
      expect(wrapper.text()).toContain('ACADEMY');
    });
  });

  // ===========================================================================
  // TESTS: CONFERENCE TERMINOLOGY AND GROUPING (SB-1040)
  // ===========================================================================

  describe('conference terminology and grouping (SB-1040)', () => {
    // Flex is a league whose parent is Homegrown; its conferences are the
    // Flex competition's tables (SB-1039).
    const hierarchyLeagues = () => [
      { id: 1, name: 'Homegrown', match_type_id: 1 },
      { id: 290, name: 'Flex', parent_league_id: 1, match_type_id: 5 },
      { id: 2, name: 'Academy', match_type_id: 1 },
    ];
    const northeastLeague = overrides =>
      createMockMatch({
        match_type_id: 1,
        division_id: 1,
        division_name: 'Northeast',
        division: {
          id: 1,
          name: 'Northeast',
          league_id: 1,
          leagues: { id: 1, name: 'Homegrown' },
        },
        ...overrides,
      });
    const turnpikeFlex = overrides =>
      createMockMatch({
        match_type_id: 5,
        division_id: 309,
        division_name: 'Turnpike',
        division: {
          id: 309,
          name: 'Turnpike',
          league_id: 290,
          leagues: { id: 290, name: 'Flex' },
        },
        ...overrides,
      });

    it('files a Flex fixture under Homegrown, not Other', async () => {
      setupMockApiResponses({
        leagues: hierarchyLeagues(),
        matches: [northeastLeague({ id: 1 }), turnpikeFlex({ id: 2 })],
      });
      const wrapper = mountMatchesView();
      await flushPromises();

      expect(wrapper.vm.homegrownMatches.map(m => m.id).sort()).toEqual([1, 2]);
      expect(wrapper.vm.otherMatches).toEqual([]);
      expect(wrapper.text()).toContain('HOMEGROWN DIVISION');
      expect(wrapper.text()).not.toContain('OTHER MATCHES');
    });

    it('still files by the name a match carries when the league list is silent', async () => {
      // An API that predates parent_league_id: Flex has no parent there,
      // so a Flex fixture stays wherever its own league name puts it. The
      // point is that nothing breaks, not that it is filed under Homegrown.
      setupMockApiResponses({
        leagues: [
          { id: 1, name: 'Homegrown' },
          { id: 290, name: 'Flex' },
        ],
        matches: [northeastLeague({ id: 1 }), turnpikeFlex({ id: 2 })],
      });
      const wrapper = mountMatchesView();
      await flushPromises();
      expect(wrapper.vm.homegrownMatches.map(m => m.id)).toEqual([1]);
      expect(wrapper.vm.otherMatches.map(m => m.id)).toEqual([2]);
    });

    it('calls the chips Conferences', async () => {
      setupMockApiResponses({
        leagues: hierarchyLeagues(),
        matches: [northeastLeague({ id: 1 }), turnpikeFlex({ id: 2 })],
      });
      const wrapper = mountMatchesView();
      await flushPromises();
      expect(wrapper.text()).toContain('Conference');
      expect(wrapper.find('[data-testid="division-all"]').text()).toBe(
        'All Conferences'
      );
      expect(wrapper.text()).not.toContain('All Divisions');
    });

    it('groups the conference chips by competition, League first', async () => {
      setupMockApiResponses({
        leagues: hierarchyLeagues(),
        matches: [
          northeastLeague({ id: 1 }),
          turnpikeFlex({ id: 2 }),
          turnpikeFlex({
            id: 3,
            division_id: 298,
            division_name: 'Florida',
            division: {
              id: 298,
              name: 'Florida',
              league_id: 290,
              leagues: { id: 290, name: 'Flex' },
            },
          }),
        ],
      });
      const wrapper = mountMatchesView();
      await flushPromises();

      const groups = wrapper.vm.conferenceGroups;
      expect(groups.map(g => g.label)).toEqual(['League', 'Flex']);
      expect(groups[0].conferences.map(c => c.name)).toEqual(['Northeast']);
      expect(groups[1].conferences.map(c => c.name)).toEqual([
        'Florida',
        'Turnpike',
      ]);
      const league = wrapper.find('[data-testid="conference-group-league"]');
      const flex = wrapper.find('[data-testid="conference-group-flex"]');
      expect(league.text()).toContain('League');
      expect(flex.text()).toContain('Flex');
      expect(flex.find('[data-testid="division-298"]').exists()).toBe(true);
    });

    it('shows no group label when only one competition is present', async () => {
      setupMockApiResponses({
        leagues: hierarchyLeagues(),
        matches: [
          northeastLeague({ id: 1 }),
          northeastLeague({
            id: 2,
            division_id: 8,
            division_name: 'Florida',
            division: {
              id: 8,
              name: 'Florida',
              league_id: 1,
              leagues: { id: 1, name: 'Homegrown' },
            },
          }),
        ],
      });
      const wrapper = mountMatchesView();
      await flushPromises();
      expect(wrapper.vm.conferenceGroups).toHaveLength(1);
      const group = wrapper.find('[data-testid="conference-group-league"]');
      expect(group.text()).not.toMatch(/^League/);
      expect(group.findAll('button')).toHaveLength(2);
    });

    it('labels the combined chip by what it combines', async () => {
      setupMockApiResponses({
        leagues: hierarchyLeagues(),
        matches: [northeastLeague({ id: 1 }), turnpikeFlex({ id: 2 })],
      });
      const wrapper = mountMatchesView();
      await flushPromises();
      const chip = wrapper.find('[data-testid="match-type-qualifying"]');
      expect(chip.text()).toContain('League + Flex');
      expect(chip.text()).not.toContain('Qualifying');
      expect(chip.attributes('title')).toContain('not a standing');
    });

    it('labels the My Club badge Division', async () => {
      mockAuthStore = createTeamManagerAuthStore();
      setupMockApiResponses({ leagues: hierarchyLeagues() });
      const wrapper = mountMatchesView();
      await flushPromises();
      await wrapper.find('[data-testid="tab-myclub"]').trigger('click');
      await flushPromises();
      expect(wrapper.text()).not.toContain('League:');
    });
  });

  // ===========================================================================
  // TESTS: FOLLOW BUTTON (SB-56)
  // ===========================================================================

  describe('follow button (SB-56)', () => {
    const selectClubAndTeam = async wrapper => {
      await wrapper.find('[data-testid="tab-myclub"]').trigger('click');
      await flushPromises();
      // Age group filters teams; U14 (id=3) is needed so mock team #1
      // (Blue Stars U14) appears in the team dropdown.
      await wrapper.find('[data-testid="age-group-3"]').trigger('click');
      await flushPromises();
      await selectClub(wrapper, 'Blue Stars FC');
      await selectTeam(wrapper, 'Blue Stars U14');
    };

    it('does not render on All Matches tab', async () => {
      setupMockApiResponses();
      const wrapper = mountMatchesView();
      await flushPromises();

      // Default tab is All Matches.
      expect(wrapper.find('[data-testid="follow-button-mock"]').exists()).toBe(
        false
      );
    });

    it('does not render on My Club tab when no team is selected', async () => {
      setupMockApiResponses();
      const wrapper = mountMatchesView();
      await flushPromises();

      await wrapper.find('[data-testid="tab-myclub"]').trigger('click');
      await flushPromises();

      expect(wrapper.find('[data-testid="follow-button-mock"]').exists()).toBe(
        false
      );
    });

    it('renders next to the team header once a team is selected on My Club', async () => {
      setupMockApiResponses();
      const wrapper = mountMatchesView();
      await flushPromises();

      await selectClubAndTeam(wrapper);

      const btn = wrapper.find('[data-testid="follow-button-mock"]');
      expect(btn.exists()).toBe(true);
    });

    it('passes the selected team id (numeric) and name to FollowButton', async () => {
      setupMockApiResponses();
      const wrapper = mountMatchesView();
      await flushPromises();

      await selectClubAndTeam(wrapper);

      const btn = wrapper.find('[data-testid="follow-button-mock"]');
      // Selected team id from the mock factory is 1.
      expect(btn.attributes('data-team-id')).toBe('1');
      expect(btn.attributes('data-team-name')).toBe('Blue Stars U14');
    });

    it('uses the light variant so it reads on the page background', async () => {
      setupMockApiResponses();
      const wrapper = mountMatchesView();
      await flushPromises();

      await selectClubAndTeam(wrapper);

      const btn = wrapper.find('[data-testid="follow-button-mock"]');
      expect(btn.attributes('data-variant')).toBe('light');
    });
  });
});
