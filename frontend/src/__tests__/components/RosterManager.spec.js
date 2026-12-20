/**
 * RosterManager.vue — bulk age-group assignment (SB-69).
 *
 * Covers:
 * - Each player row renders an age-group select reflecting its current value
 *   (NULL shows "Not set").
 * - Select-all + bulk "Assign Age Group" PATCHes every selected player with the
 *   chosen age group and season.
 * - The per-row inline select PATCHes just that one player (quick assign).
 */
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';
import { config, flushPromises, mount } from '@vue/test-utils';
import { answer, dismiss, messages } from '@/composables/useMessages';

config.global.stubs = { teleport: true };

const apiRequestMock = vi.fn();

vi.mock('@/stores/auth', () => ({
  useAuthStore: () => ({ apiRequest: apiRequestMock }),
}));

vi.mock('@/config/api', () => ({
  getApiBaseUrl: () => 'http://test.example',
}));

import RosterManager from '@/components/roster/RosterManager.vue';

const AGE_GROUPS = [
  { id: 2, name: 'U14' },
  { id: 3, name: 'U15' },
];

const SEASONS = [
  { id: 3, name: '2025-2026' },
  { id: 2, name: '2024-2025' },
];

// Player 1 is untagged (age_group_id null), player 2 already tagged U15.
const ROSTER = [
  { id: 1, jersey_number: 7, display_name: 'Kid Seven', age_group_id: null },
  { id: 2, jersey_number: 10, display_name: 'Kid Ten', age_group_id: 3 },
];

const wireMock = () => {
  apiRequestMock.mockImplementation(url => {
    if (url.includes('/players/age-group')) {
      return Promise.resolve({ success: true, updated_count: 2 });
    }
    if (url.endsWith('/api/age-groups')) {
      return Promise.resolve([...AGE_GROUPS]);
    }
    if (url.endsWith('/api/seasons')) {
      return Promise.resolve([...SEASONS]);
    }
    if (url.includes('/roster')) {
      return Promise.resolve({ roster: ROSTER.map(p => ({ ...p })) });
    }
    return Promise.resolve({});
  });
};

const mountManager = async () => {
  const wrapper = mount(RosterManager, {
    props: { teamId: 42, teamName: 'IFA U14', seasonId: 3 },
  });
  await flushPromises();
  return wrapper;
};

const patchCall = () =>
  apiRequestMock.mock.calls.find(c => c[0].includes('/players/age-group'));

beforeEach(() => {
  apiRequestMock.mockReset();
  wireMock();
});

describe('RosterManager age-group column (SB-69)', () => {
  it('renders an age-group select per row reflecting the current value', async () => {
    const wrapper = await mountManager();

    const untagged = wrapper.find('[data-testid="row-age-group-1"]');
    const tagged = wrapper.find('[data-testid="row-age-group-2"]');
    expect(untagged.exists()).toBe(true);
    expect(untagged.element.value).toBe(''); // NULL → "Not set"
    expect(tagged.element.value).toBe('3'); // already U15
  });

  it('fetches age groups on mount', async () => {
    await mountManager();
    expect(
      apiRequestMock.mock.calls.some(c => c[0].endsWith('/api/age-groups'))
    ).toBe(true);
  });
});

describe('RosterManager bulk assign (SB-69)', () => {
  it('assigns the chosen age group to all selected players', async () => {
    const wrapper = await mountManager();

    // Select all, then choose U14 (id 2) and click Assign.
    await wrapper.find('[data-testid="select-all-checkbox"]').setValue(true);
    await wrapper.find('[data-testid="bulk-age-group-select"]').setValue('2');
    await wrapper
      .find('[data-testid="assign-age-group-button"]')
      .trigger('click');
    await flushPromises();

    const call = patchCall();
    expect(call).toBeTruthy();
    expect(call[1].method).toBe('PATCH');
    const body = JSON.parse(call[1].body);
    expect(body.player_ids.sort()).toEqual([1, 2]);
    expect(body.age_group_id).toBe(2);
    expect(body.season_id).toBe(3);
  });

  it('does not show the bulk bar until a row is selected', async () => {
    const wrapper = await mountManager();
    expect(wrapper.find('[data-testid="bulk-age-group-bar"]').exists()).toBe(
      false
    );
    await wrapper.find('[data-testid="select-player-1"]').setValue(true);
    expect(wrapper.find('[data-testid="bulk-age-group-bar"]').exists()).toBe(
      true
    );
  });
});

describe('RosterManager per-row quick assign (SB-69)', () => {
  it('PATCHes a single player when its inline select changes', async () => {
    const wrapper = await mountManager();

    await wrapper.find('[data-testid="row-age-group-1"]').setValue('2');
    await flushPromises();

    const call = patchCall();
    expect(call).toBeTruthy();
    const body = JSON.parse(call[1].body);
    expect(body.player_ids).toEqual([1]);
    expect(body.age_group_id).toBe(2);
  });
});

describe('RosterManager age-group + season scoping (SB-286 roster view)', () => {
  const mountScoped = async () => {
    const wrapper = mount(RosterManager, {
      props: {
        teamId: 42,
        teamName: 'IFA',
        seasonId: 3,
        teamAgeGroups: AGE_GROUPS,
      },
    });
    await flushPromises();
    return wrapper;
  };

  it('shows all players by default, then filters to one age group', async () => {
    const wrapper = await mountScoped();

    // Default "All age groups": both rows visible.
    expect(wrapper.find('[data-testid="roster-row-1"]').exists()).toBe(true);
    expect(wrapper.find('[data-testid="roster-row-2"]').exists()).toBe(true);

    // Filter to U15 (id 3): only the tagged player remains.
    await wrapper.find('[data-testid="roster-age-group-filter"]').setValue('3');
    expect(wrapper.find('[data-testid="roster-row-2"]').exists()).toBe(true);
    expect(wrapper.find('[data-testid="roster-row-1"]').exists()).toBe(false);

    // "Unassigned" shows only the untagged player.
    await wrapper
      .find('[data-testid="roster-age-group-filter"]')
      .setValue('none');
    expect(wrapper.find('[data-testid="roster-row-1"]').exists()).toBe(true);
    expect(wrapper.find('[data-testid="roster-row-2"]').exists()).toBe(false);
  });

  it('Add Player defaults its age group to the active filter', async () => {
    const wrapper = await mountScoped();
    const ageOfNew = async filter => {
      await wrapper
        .find('[data-testid="roster-age-group-filter"]')
        .setValue(filter);
      await wrapper.find('[data-testid="add-player-button"]').trigger('click');
      const { selectedOptions } = wrapper.find(
        '[data-testid="add-player-age-group"]'
      ).element;
      const { text } = selectedOptions[0];
      await wrapper.find('[data-testid="record-cancel"]').trigger('click');
      return text.trim();
    };
    expect(await ageOfNew('3')).toBe('U15');
    // Back to "All" clears the default.
    expect(await ageOfNew('')).toBe('No age group');
  });

  it('refetches the roster when the season changes', async () => {
    const wrapper = await mountScoped();
    const before = apiRequestMock.mock.calls.filter(c =>
      c[0].includes('/roster?season_id=')
    ).length;
    await wrapper.find('[data-testid="roster-season-select"]').setValue('2');
    await flushPromises();
    const rosterCalls = apiRequestMock.mock.calls.filter(c =>
      c[0].includes('/roster?season_id=')
    );
    expect(rosterCalls.length).toBe(before + 1);
    expect(rosterCalls.at(-1)[0]).toContain('season_id=2');
  });
});

describe('RosterManager changes (SB-2254)', () => {
  const fail = (part, message) => {
    const ok = apiRequestMock.getMockImplementation();
    apiRequestMock.mockImplementation((url, opts) =>
      url.includes(part) && opts?.method
        ? Promise.reject(new Error(message))
        : ok(url, opts)
    );
  };
  const sent = method =>
    apiRequestMock.mock.calls.find(([, opts]) => opts?.method === method);
  const click = (wrapper, id, n = 0) =>
    wrapper.findAll(`[data-testid="${id}"]`)[n].trigger('click');

  afterEach(() => {
    answer(false);
    dismiss();
  });

  it('never changes a ticked player the filter hides', async () => {
    const wrapper = await mountManager();
    await wrapper.find('[data-testid="select-all-checkbox"]').setValue(true);
    await wrapper.find('[data-testid="roster-age-group-filter"]').setValue('3');
    await wrapper.find('[data-testid="bulk-age-group-select"]').setValue('2');
    await click(wrapper, 'assign-age-group-button');
    expect(JSON.parse(patchCall()[1].body).player_ids).toEqual([2]);
  });

  it('invites a player for their own age group', async () => {
    const wrapper = await mountManager();
    await click(wrapper, 'send-invite-button', 1);
    await flushPromises();
    expect(JSON.parse(sent('POST')[1].body)).toMatchObject({
      age_group_id: 3,
      player_id: 2,
    });
    expect(
      wrapper.find('[data-testid="invite-success-message"]').exists()
    ).toBe(true);
  });

  it('asks for an age group before it invites someone without one', async () => {
    const wrapper = await mountManager();
    await click(wrapper, 'send-invite-button', 0);
    expect(sent('POST')).toBeUndefined();
    expect(JSON.stringify(messages)).toContain('Set an age group for #7');
  });

  it('asks before it removes a player', async () => {
    const wrapper = await mountManager();
    await click(wrapper, 'delete-player-button');
    expect(messages.question.message).toContain('#7 (Kid Seven)');
    expect(sent('DELETE')).toBeUndefined();
    answer(true);
    await flushPromises();
    expect(sent('DELETE')[0]).toContain('/teams/42/roster/1');
  });

  it('an emptied name is cleared, not kept', async () => {
    const wrapper = await mountManager();
    await click(wrapper, 'edit-player-button');
    await wrapper.find('[data-testid="first-name-input"]').setValue('');
    await wrapper.find('form').trigger('submit');
    await flushPromises();
    expect(JSON.parse(sent('PUT')[1].body)).toEqual({
      first_name: '',
      last_name: '',
      positions: [],
    });
  });

  it('a taken shirt number is said in the dialog, over the list', async () => {
    fail('/number', 'Shirt number 10 is already taken');
    const wrapper = await mountManager();
    await click(wrapper, 'change-number-button');
    await wrapper
      .find('[data-testid="new-jersey-number-input"]')
      .setValue('10');
    await wrapper.find('form').trigger('submit');
    await flushPromises();
    expect(wrapper.find('[data-testid="record-error"]').text()).toBe(
      'Shirt number 10 is already taken'
    );
    expect(wrapper.find('[data-testid="roster-row-1"]').exists()).toBe(true);
  });

  it('an age group that was not saved shows the old one again', async () => {
    fail('/players/age-group', 'Not allowed');
    const wrapper = await mountManager();
    await wrapper.find('[data-testid="row-age-group-2"]').setValue('2');
    await flushPromises();
    expect(wrapper.find('[data-testid="row-age-group-2"]').element.value).toBe(
      '3'
    );
  });

  it('imports nothing while a line makes no sense', async () => {
    const wrapper = await mountManager();
    await click(wrapper, 'bulk-import-button');
    const type = value =>
      wrapper.find('[data-testid="bulk-import-textarea"]').setValue(value);
    await type('7, Smith, Gabe\nGoalkeeper');
    await wrapper.find('form').trigger('submit');
    expect(wrapper.find('[data-testid="record-error"]').text()).toContain(
      'Goalkeeper'
    );
    expect(sent('POST')).toBeUndefined();
    await type('7, Smith, Gabe');
    await wrapper.find('form').trigger('submit');
    await flushPromises();
    expect(JSON.parse(sent('POST')[1].body).players).toEqual([
      { jersey_number: 7, last_name: 'Smith', first_name: 'Gabe' },
    ]);
  });

  it('a squad that could not be read is not an empty one', async () => {
    apiRequestMock.mockRejectedValue(new Error('down'));
    const wrapper = await mountManager();
    expect(wrapper.find('[data-testid="roster-error"]').text()).toContain(
      'down'
    );
    expect(wrapper.find('[data-testid="roster-empty"]').exists()).toBe(false);
  });
});
