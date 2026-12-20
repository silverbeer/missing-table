/**
 * MatchEditModal.vue Tests
 *
 * Tests for the match edit modal component.
 * Focus areas: Form rendering, field population, form submission
 */

import { describe, it, expect, vi, beforeEach } from 'vitest';
import { config, mount, flushPromises } from '@vue/test-utils';
import MatchEditModal from '@/components/MatchEditModal.vue';
import { openPicker, pickedText } from '../helpers/picker';
import {
  createMockAuthStore,
  createMockMatch,
  createMockTeams,
  createMockSeasons,
  createMockMatchTypes,
  createMockAgeGroups,
} from '../helpers/matchFactories';

// =============================================================================
// TEST SETUP
// =============================================================================

config.global.stubs = { teleport: true };

let mockAuthStore;

// Mock the auth store module
vi.mock('@/stores/auth', () => ({
  useAuthStore: () => mockAuthStore,
}));

// Mock API config
vi.mock('@/config/api', () => ({
  getApiBaseUrl: () => 'http://localhost:8000',
}));

/**
 * Helper to mount MatchEditModal with default options
 */
const mountMatchEditModal = (options = {}) => {
  const defaultMatch = createMockMatch();
  return mount(MatchEditModal, {
    props: {
      show: true,
      match: defaultMatch,
      teams: createMockTeams(),
      seasons: createMockSeasons(),
      matchTypes: createMockMatchTypes(),
      ageGroups: createMockAgeGroups(),
      ...options.props,
    },
    ...options,
  });
};

// =============================================================================
// TESTS: VISIBILITY
// =============================================================================

describe('MatchEditModal', () => {
  beforeEach(() => {
    mockAuthStore = createMockAuthStore();
    vi.clearAllMocks();
  });

  describe('visibility', () => {
    it('renders modal when show is true', () => {
      const wrapper = mountMatchEditModal();

      expect(wrapper.find('[data-testid="edit-modal"]').exists()).toBe(true);
    });

    it('does not render modal when show is false', () => {
      const wrapper = mountMatchEditModal({
        props: { show: false, match: null },
      });

      expect(wrapper.find('[data-testid="edit-modal"]').exists()).toBe(false);
    });

    it('emits close when clicking overlay', async () => {
      const wrapper = mountMatchEditModal();

      await wrapper.find('[data-testid="modal-overlay"]').trigger('click');

      expect(wrapper.emitted('close')).toBeTruthy();
    });
  });

  // ===========================================================================
  // TESTS: FORM FIELDS
  // ===========================================================================

  describe('form fields', () => {
    it('renders date input', () => {
      const wrapper = mountMatchEditModal();

      expect(wrapper.find('[data-testid="date-input"]').exists()).toBe(true);
    });

    it('renders match type select', () => {
      const wrapper = mountMatchEditModal();

      expect(wrapper.find('[data-testid="match-type-select"]').exists()).toBe(
        true
      );
    });

    it('renders home team select', () => {
      const wrapper = mountMatchEditModal();

      expect(wrapper.find('[data-testid="home-team-select"]').exists()).toBe(
        true
      );
    });

    it('renders away team select', () => {
      const wrapper = mountMatchEditModal();

      expect(wrapper.find('[data-testid="away-team-select"]').exists()).toBe(
        true
      );
    });

    it('renders status select', () => {
      const wrapper = mountMatchEditModal();

      expect(wrapper.find('[data-testid="status-select"]').exists()).toBe(true);
    });

    it('renders submit button', () => {
      const wrapper = mountMatchEditModal();

      expect(wrapper.find('[data-testid="record-save"]').exists()).toBe(true);
      expect(wrapper.find('[data-testid="record-save"]').text()).toContain(
        'Update Match'
      );
    });

    it('renders cancel button', () => {
      const wrapper = mountMatchEditModal();

      expect(wrapper.find('[data-testid="record-cancel"]').exists()).toBe(true);
      expect(wrapper.find('[data-testid="record-cancel"]').text()).toContain(
        'Cancel'
      );
    });
  });

  // ===========================================================================
  // TESTS: FORM POPULATION
  // ===========================================================================

  describe('form population', () => {
    it('populates date from match prop', async () => {
      const match = createMockMatch({ match_date: '2025-01-15' });
      const wrapper = mountMatchEditModal({
        props: {
          show: true,
          match,
          teams: createMockTeams(),
          seasons: createMockSeasons(),
          matchTypes: createMockMatchTypes(),
          ageGroups: createMockAgeGroups(),
        },
      });
      await flushPromises();
      await wrapper.vm.$nextTick();

      const dateInput = wrapper.find('[data-testid="date-input"]');
      expect(dateInput.exists()).toBe(true);
      expect(dateInput.element.value).toBe('2025-01-15');
    });

    it('populates status from match prop', async () => {
      const match = createMockMatch({ match_status: 'completed' });
      const wrapper = mountMatchEditModal({
        props: {
          show: true,
          match,
          teams: createMockTeams(),
          seasons: createMockSeasons(),
          matchTypes: createMockMatchTypes(),
          ageGroups: createMockAgeGroups(),
        },
      });
      await flushPromises();
      await wrapper.vm.$nextTick();

      const statusSelect = wrapper.find('[data-testid="status-select"]');
      expect(statusSelect.exists()).toBe(true);
      expect(statusSelect.element.value).toBe('completed');
    });

    it('renders form fields correctly', async () => {
      const wrapper = mountMatchEditModal();
      await flushPromises();

      // Verify all key form fields exist
      expect(wrapper.find('[data-testid="date-input"]').exists()).toBe(true);
      expect(wrapper.find('[data-testid="status-select"]').exists()).toBe(true);
      expect(wrapper.find('[data-testid="home-team-select"]').exists()).toBe(
        true
      );
      expect(wrapper.find('[data-testid="away-team-select"]').exists()).toBe(
        true
      );
    });
  });

  // ===========================================================================
  // TESTS: FORM SUBMISSION
  // ===========================================================================

  describe('form submission', () => {
    it('calls apiRequest with PATCH method on submit', async () => {
      mockAuthStore.apiRequest = vi.fn(() =>
        Promise.resolve(createMockMatch())
      );
      const wrapper = mountMatchEditModal();
      await flushPromises();

      await wrapper.find('form').trigger('submit');
      await flushPromises();

      expect(mockAuthStore.apiRequest).toHaveBeenCalled();
      const patchCall = mockAuthStore.apiRequest.mock.calls.find(
        call => call[1]?.method === 'PATCH'
      );
      expect(patchCall).toBeTruthy();
      expect(patchCall[0]).toContain('/api/matches/');
      expect(patchCall[1].method).toBe('PATCH');
    });

    it('emits updated and close on successful submit', async () => {
      const updatedMatch = createMockMatch({ id: 1, home_score: 5 });
      mockAuthStore.apiRequest = vi.fn(() => Promise.resolve(updatedMatch));
      const wrapper = mountMatchEditModal();
      await flushPromises();

      await wrapper.find('form').trigger('submit');
      await flushPromises();

      expect(wrapper.emitted('updated')).toBeTruthy();
      expect(wrapper.emitted('close')).toBeTruthy();
    });

    it('shows loading state during submission', async () => {
      mockAuthStore.apiRequest = vi.fn(() => new Promise(() => {})); // Never resolves
      const wrapper = mountMatchEditModal();
      await flushPromises();

      await wrapper.find('form').trigger('submit');

      expect(wrapper.find('[data-testid="record-save"]').text()).toContain(
        'Saving'
      );
    });

    it('shows error message on submission failure', async () => {
      mockAuthStore.apiRequest = vi.fn(() =>
        Promise.reject(new Error('Network error'))
      );
      const wrapper = mountMatchEditModal();
      await flushPromises();

      await wrapper.find('form').trigger('submit');
      await flushPromises();

      expect(wrapper.find('[data-testid="record-error"]').exists()).toBe(true);
    });

    it('shows session expired message for 401 error', async () => {
      mockAuthStore.apiRequest = vi.fn(() =>
        Promise.reject(new Error('401 Unauthorized'))
      );
      const wrapper = mountMatchEditModal();
      await flushPromises();

      await wrapper.find('form').trigger('submit');
      await flushPromises();

      expect(wrapper.text()).toContain('session');
    });
  });

  // ===========================================================================
  // TESTS: WHAT IS SENT (SB-2264)
  // ===========================================================================

  describe('what is sent', () => {
    const save = async match => {
      mockAuthStore.apiRequest = vi.fn(() => Promise.resolve([]));
      const wrapper = mountMatchEditModal({
        props: {
          show: true,
          match: createMockMatch(match),
          matchTypes: createMockMatchTypes(),
          ageGroups: createMockAgeGroups(),
        },
      });
      await flushPromises();
      return {
        wrapper,
        submit: async () => {
          await wrapper.find('form').trigger('submit');
          await flushPromises();
          const call = mockAuthStore.apiRequest.mock.calls.find(
            ([, opts]) => opts?.method === 'PATCH'
          );
          return call && JSON.parse(call[1].body);
        },
      };
    };

    it('a match nobody played gets no score, and keeps its status', async () => {
      const { submit } = await save({
        home_score: null,
        away_score: null,
        match_status: 'postponed',
      });
      expect(await submit()).toMatchObject({
        home_score: null,
        away_score: null,
        match_status: 'postponed',
      });
    });

    it('a goalless draw stays a goalless draw', async () => {
      const { submit } = await save({
        home_score: 0,
        away_score: 0,
        match_status: 'completed',
      });
      expect(await submit()).toMatchObject({
        home_score: 0,
        away_score: 0,
        match_status: 'completed',
      });
    });

    it('half a score is refused, not filled in', async () => {
      const { wrapper, submit } = await save({
        home_score: 2,
        away_score: null,
      });
      expect(await submit()).toBeUndefined();
      expect(wrapper.find('[data-testid="record-error"]').text()).toContain(
        'both teams'
      );
    });

    it('a forfeit can be shown, so it can be saved', async () => {
      const { wrapper } = await save({ match_status: 'forfeit' });
      expect(wrapper.find('[data-testid="status-select"]').element.value).toBe(
        'forfeit'
      );
    });

    it('a match that does not say who played up is not asked about it', async () => {
      const { wrapper, submit } = await save({
        match_type_id: 3,
        home_age_group_id: undefined,
      });
      expect(
        wrapper.find('[data-testid="edit-home-age-group-select"]').exists()
      ).toBe(false);
      expect(await submit()).not.toHaveProperty('home_age_group_id');
    });
  });

  // ===========================================================================
  // TESTS: CANCEL BUTTON
  // ===========================================================================

  describe('team dropdowns (SB-1011)', () => {
    const flexMatch = () =>
      createMockMatch({
        id: 5733,
        match_type_id: 5,
        home_team_id: 901,
        away_team_id: 902,
        home_team_name: 'New England Revolution',
        away_team_name: 'IFA',
      });

    const mountFlex = () =>
      mount(MatchEditModal, {
        props: {
          show: true,
          match: flexMatch(),
          teams: createMockTeams(),
          seasons: createMockSeasons(),
          matchTypes: createMockMatchTypes(),
          ageGroups: createMockAgeGroups(),
        },
      });

    const optionNames = async wrapper =>
      (await openPicker(wrapper, 'home-team-select')).map(row =>
        row.get('[data-testid="team-combobox-name"]').text()
      );

    it('keeps the match its own teams when the filter returns nothing', async () => {
      // No team in the database carries a Flex registration, so the filtered
      // endpoint answers []. A required field that cannot show the team it
      // holds looks empty, and Update Match does nothing.
      mockAuthStore.apiRequest = vi.fn(() => Promise.resolve([]));
      const wrapper = mountFlex();
      await flushPromises();

      expect(pickedText(wrapper, 'home-team-select')).toBe(
        'New England Revolution'
      );
      expect(pickedText(wrapper, 'away-team-select')).toBe('IFA');
      expect(await optionNames(wrapper)).toEqual([
        'IFA',
        'New England Revolution',
      ]);
    });

    it('does not duplicate a team the endpoint already returned', async () => {
      mockAuthStore.apiRequest = vi.fn(() =>
        Promise.resolve([{ id: 901, name: 'New England Revolution' }])
      );
      const wrapper = mountFlex();
      await flushPromises();

      expect(await optionNames(wrapper)).toEqual([
        'IFA',
        'New England Revolution',
      ]);
    });

    it('still holds the match teams when the request fails outright', async () => {
      mockAuthStore.apiRequest = vi.fn(() => Promise.reject(new Error('boom')));
      const wrapper = mountFlex();
      await flushPromises();

      expect(await optionNames(wrapper)).toEqual(
        expect.arrayContaining(['IFA', 'New England Revolution'])
      );
    });
  });

  describe('cancel button', () => {
    it('emits close when clicking cancel', async () => {
      const wrapper = mountMatchEditModal();

      await wrapper.find('[data-testid="record-cancel"]').trigger('click');

      expect(wrapper.emitted('close')).toBeTruthy();
    });
  });

  // ===========================================================================
  // TESTS: AUDIT TRAIL
  // ===========================================================================

  describe('audit trail info', () => {
    it('shows external match ID when present', async () => {
      const match = createMockMatch({ match_id: 'EXT123' });
      const wrapper = mountMatchEditModal({
        props: {
          show: true,
          match,
          teams: createMockTeams(),
          seasons: createMockSeasons(),
          matchTypes: createMockMatchTypes(),
          ageGroups: createMockAgeGroups(),
        },
      });
      await flushPromises();

      expect(wrapper.text()).toContain('EXT123');
    });

    it('shows source badge when present', async () => {
      const match = createMockMatch({ source: 'match-scraper' });
      const wrapper = mountMatchEditModal({
        props: {
          show: true,
          match,
          teams: createMockTeams(),
          seasons: createMockSeasons(),
          matchTypes: createMockMatchTypes(),
          ageGroups: createMockAgeGroups(),
        },
      });
      await flushPromises();

      expect(wrapper.text()).toContain('Auto-scraped');
    });
  });
});
