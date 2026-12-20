/**
 * NotificationsCard.vue — focused tests for the SB-57 preferences section.
 *
 * The rest of the card (enable/disable, devices, follows) is exercised
 * via manual + smoke tests; here we only validate the new "What to notify
 * me about" toggles wire through to useNotificationPreferences correctly.
 */

import { describe, it, expect, vi, beforeEach } from 'vitest';
import { mount, flushPromises } from '@vue/test-utils';
import { ref, computed } from 'vue';

// Stub usePushNotifications so the component can mount without browser APIs.
vi.mock('@/composables/usePushNotifications', () => ({
  usePushNotifications: () => ({
    isSupported: ref(true),
    isEnabled: ref(true),
    isBlocked: ref(false),
    isIosBlocked: ref(false),
    loading: ref(false),
    lastError: ref(null),
    enable: vi.fn(),
    disable: vi.fn(),
    listSubscriptions: vi.fn().mockResolvedValue([]),
    sendTest: vi.fn(),
  }),
}));

// Stub useTeamFollows. SB-65 tests below populate `mockFollows` to verify
// the new label rendering.
let mockFollows;
vi.mock('@/composables/useTeamFollows', () => ({
  useTeamFollows: () => ({
    follows: computed(() => mockFollows.value),
    refresh: vi.fn().mockResolvedValue(),
  }),
}));

// Stub useBracketFollows. Tests populate `mockBracketFollows` to verify the
// "Brackets you follow" section + unfollow wiring.
let mockBracketFollows;
let unfollowBracketMock;
vi.mock('@/composables/useBracketFollows', () => ({
  useBracketFollows: () => ({
    follows: computed(() => mockBracketFollows.value),
    loading: ref(false),
    ensureLoaded: vi.fn().mockResolvedValue(),
    unfollow: unfollowBracketMock,
  }),
}));

// Stub useNotificationPreferences with a controllable mock.
let mockPrefs;
let setPreferenceMock;
let setCardsMock;
let ensureLoadedMock;

vi.mock('@/composables/useNotificationPreferences', () => ({
  useNotificationPreferences: () => ({
    preferences: computed(() => mockPrefs.value),
    cardsEnabled: computed(
      () => mockPrefs.value.yellow_card || mockPrefs.value.red_card
    ),
    loaded: ref(true),
    loading: ref(false),
    error: ref(null),
    ensureLoaded: ensureLoadedMock,
    setPreference: setPreferenceMock,
    setCards: setCardsMock,
  }),
}));

import NotificationsCard from '@/components/notifications/NotificationsCard.vue';

beforeEach(() => {
  mockPrefs = ref({
    kickoff: true,
    goal: true,
    halftime: true,
    fulltime: true,
    yellow_card: false,
    red_card: false,
  });
  setPreferenceMock = vi.fn().mockResolvedValue({ success: true });
  setCardsMock = vi.fn().mockResolvedValue({ success: true });
  ensureLoadedMock = vi.fn().mockResolvedValue();
  mockFollows = ref([]);
  mockBracketFollows = ref([]);
  unfollowBracketMock = vi.fn().mockResolvedValue({ success: true });
});

describe('NotificationsCard preferences section (SB-57)', () => {
  it('renders all five toggles when push is supported', async () => {
    const wrapper = mount(NotificationsCard);
    await flushPromises();

    expect(wrapper.find('[data-testid="pref-toggle-kickoff"]').exists()).toBe(
      true
    );
    expect(wrapper.find('[data-testid="pref-toggle-goal"]').exists()).toBe(
      true
    );
    expect(wrapper.find('[data-testid="pref-toggle-halftime"]').exists()).toBe(
      true
    );
    expect(wrapper.find('[data-testid="pref-toggle-fulltime"]').exists()).toBe(
      true
    );
    expect(wrapper.find('[data-testid="pref-toggle-cards"]').exists()).toBe(
      true
    );
  });

  it('reflects current preferences as checkbox state', async () => {
    mockPrefs.value = {
      kickoff: true,
      goal: false,
      halftime: true,
      fulltime: true,
      yellow_card: true,
      red_card: false,
    };
    const wrapper = mount(NotificationsCard);
    await flushPromises();

    expect(
      wrapper.find('[data-testid="pref-toggle-goal"]').element.checked
    ).toBe(false);
    expect(
      wrapper.find('[data-testid="pref-toggle-kickoff"]').element.checked
    ).toBe(true);
    // Cards toggle is true because yellow_card is true.
    expect(
      wrapper.find('[data-testid="pref-toggle-cards"]').element.checked
    ).toBe(true);
  });

  it('toggling an individual event calls setPreference', async () => {
    const wrapper = mount(NotificationsCard);
    await flushPromises();

    const goalToggle = wrapper.find('[data-testid="pref-toggle-goal"]');
    await goalToggle.setValue(false);
    await flushPromises();

    expect(setPreferenceMock).toHaveBeenCalledWith('goal', false);
  });

  it('toggling cards calls setCards once for both event types', async () => {
    const wrapper = mount(NotificationsCard);
    await flushPromises();

    const cardsToggle = wrapper.find('[data-testid="pref-toggle-cards"]');
    await cardsToggle.setValue(true);
    await flushPromises();

    expect(setCardsMock).toHaveBeenCalledWith(true);
    // Each event isn't separately toggled — that's the whole point of the
    // combined UI control.
    expect(setPreferenceMock).not.toHaveBeenCalled();
  });

  it('calls ensureLoaded on mount so the section hydrates', async () => {
    mount(NotificationsCard);
    await flushPromises();

    expect(ensureLoadedMock).toHaveBeenCalled();
  });
});

describe('NotificationsCard "Teams you follow" labels (SB-65)', () => {
  it('renders "team · league · division" when all fields are present', async () => {
    mockFollows.value = [
      {
        team_id: 19,
        team: {
          id: 19,
          name: 'IFA',
          club: { id: 1, name: 'IFA' },
          division: {
            id: 1,
            name: 'Northeast',
            leagues: { id: 1, name: 'Homegrown' },
          },
        },
      },
    ];

    const wrapper = mount(NotificationsCard);
    await flushPromises();

    const primary = wrapper.find('[data-testid="row-title"]');
    expect(primary.text()).toBe('IFA · Homegrown · Northeast');
  });

  it('names the squad on a squad follow, one row per squad (SB-1608)', async () => {
    const team = { id: 19, name: 'IFA', club: { id: 1, name: 'IFA' } };
    mockFollows.value = [
      { team_id: 19, age_group_id: 3, age_group: { id: 3, name: 'U15' }, team },
      { team_id: 19, age_group_id: 4, age_group: { id: 4, name: 'U16' }, team },
    ];

    const wrapper = mount(NotificationsCard);
    await flushPromises();

    expect(wrapper.find('[data-testid="follow-item-19-3"]').exists()).toBe(
      true
    );
    expect(
      wrapper.findAll('[data-testid="row-note"]').map(s => s.text())
    ).toEqual(['U15 only', 'U16 only']);
  });

  it('hides the follows list where a Match alerts card already shows it (SB-1678)', async () => {
    const team = { id: 19, name: 'IFA', club: { id: 1, name: 'IFA' } };
    mockFollows.value = [
      { team_id: 19, age_group_id: 3, age_group: { id: 3, name: 'U15' }, team },
    ];

    const shown = mount(NotificationsCard);
    const hidden = mount(NotificationsCard, { props: { showFollows: false } });
    await flushPromises();

    expect(shown.find('[data-testid="your-match-alerts"]').exists()).toBe(true);
    expect(hidden.find('[data-testid="your-match-alerts"]').exists()).toBe(
      false
    );
    expect(hidden.find('[data-testid="notifications-card"]').exists()).toBe(
      true
    );
  });

  it('shows the "Showing all age groups" subtitle on a whole-team follow', async () => {
    mockFollows.value = [
      {
        team_id: 19,
        team: {
          id: 19,
          name: 'IFA',
          club: { id: 1, name: 'IFA' },
          division: {
            id: 1,
            name: 'Northeast',
            leagues: { id: 1, name: 'Homegrown' },
          },
        },
      },
    ];

    const wrapper = mount(NotificationsCard);
    await flushPromises();

    expect(wrapper.find('[data-testid="row-note"]').text()).toBe(
      'Showing all age groups'
    );
  });

  it('falls back gracefully when league + division join data is missing', async () => {
    mockFollows.value = [
      {
        team_id: 99,
        team: {
          id: 99,
          name: 'Mystery Team',
          club: { id: 99, name: 'Mystery Team' },
          // No division field — backend was unable to join it.
        },
      },
    ];

    const wrapper = mount(NotificationsCard);
    await flushPromises();

    const primary = wrapper.find('[data-testid="row-title"]');
    expect(primary.text()).toBe('Mystery Team');
    // No "undefined" leaks.
    expect(primary.text()).not.toMatch(/undefined/);
  });

  it('suppresses the redundant club name on the right when it duplicates the team name', async () => {
    mockFollows.value = [
      {
        team_id: 19,
        team: {
          id: 19,
          name: 'IFA',
          club: { id: 1, name: 'IFA' },
          division: {
            id: 1,
            name: 'Northeast',
            leagues: { id: 1, name: 'Homegrown' },
          },
        },
      },
    ];

    const wrapper = mount(NotificationsCard);
    await flushPromises();

    // IFA / IFA looked duplicative before SB-65. Now the club tag is hidden
    // when it would be redundant.
    const item = wrapper.find('[data-testid="follow-item-19"]');
    expect(item.findAll('[data-testid="follow-club"]').length).toBe(0);
  });

  it('keeps the club name on the right when it differs from the team name', async () => {
    mockFollows.value = [
      {
        team_id: 7,
        team: {
          id: 7,
          name: 'Bayside U14',
          club: { id: 5, name: 'Bayside FC' },
          division: {
            id: 1,
            name: 'Northeast',
            leagues: { id: 1, name: 'Homegrown' },
          },
        },
      },
    ];

    const wrapper = mount(NotificationsCard);
    await flushPromises();

    const item = wrapper.find('[data-testid="follow-item-7"]');
    expect(item.find('[data-testid="follow-club"]').text()).toBe('Bayside FC');
  });
});

describe('NotificationsCard "Brackets you follow" section', () => {
  it('shows the empty state when no bracket follows', async () => {
    const wrapper = mount(NotificationsCard);
    await flushPromises();

    expect(wrapper.text()).toContain('Brackets you follow');
    expect(wrapper.text()).toContain(
      "aren't following any tournament brackets"
    );
  });

  it('renders a row labeled "tournament · bracket · age"', async () => {
    mockBracketFollows.value = [
      {
        tournament_id: 7,
        tournament_group: 'Bracket A',
        age_group_id: 2,
        tournament: { id: 7, name: 'TSC Bracket Test Cup' },
        age_group: { id: 2, name: 'U14' },
      },
    ];

    const wrapper = mount(NotificationsCard);
    await flushPromises();

    const item = wrapper.find('[data-testid="bracket-follow-item-7-2"]');
    expect(item.exists()).toBe(true);
    expect(item.find('[data-testid="row-title"]').text()).toBe(
      'TSC Bracket Test Cup · Bracket A · U14'
    );
  });

  it('clicking Unfollow calls unfollow with the composite key', async () => {
    mockBracketFollows.value = [
      {
        tournament_id: 7,
        tournament_group: 'Bracket A',
        age_group_id: 2,
        tournament: { id: 7, name: 'TSC Bracket Test Cup' },
        age_group: { id: 2, name: 'U14' },
      },
    ];

    const wrapper = mount(NotificationsCard);
    await flushPromises();

    const item = wrapper.find('[data-testid="bracket-follow-item-7-2"]');
    await item.find('[data-testid="unfollow-bracket"]').trigger('click');
    await flushPromises();

    expect(unfollowBracketMock).toHaveBeenCalledWith(7, 'Bracket A', 2);
  });
});
