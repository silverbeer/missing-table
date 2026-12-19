/**
 * ClubCombobox.vue tests (SB-964).
 *
 * Matches → My Club replaced its bare native <select> with this type-and-search
 * control (the same pattern as TeamCombobox/Add Match), which is also how this
 * screen picks up dark-mode theming it never had as a native <select> (SB-940).
 *
 * Covers:
 * - Filtering by typed text, case-insensitive, with a capped option list
 * - Selecting a club emits its id and fills the input with its name
 * - Clearing the input clears the selection
 * - Keyboard: arrows move the active option, Enter selects, Escape closes
 */

import { describe, it, expect } from 'vitest';
import { mount } from '@vue/test-utils';

import ClubCombobox from '@/components/ui/ClubCombobox.vue';

const CLUBS = [
  { id: 1, name: 'Blue Stars FC' },
  { id: 2, name: 'Red Hawks SC' },
  { id: 3, name: 'Green Valley United' },
];

const mountBox = (props = {}) => {
  const wrapper = mount(ClubCombobox, {
    props: {
      clubs: CLUBS,
      'onUpdate:modelValue': modelValue => wrapper.setProps({ modelValue }),
      ...props,
    },
  });
  return wrapper;
};

const optionText = wrapper =>
  wrapper
    .findAll('[data-testid="club-combobox-option"]')
    .map(n => n.text().trim());

const type = async (wrapper, text) => {
  const input = wrapper.find('[data-testid="club-combobox-input"]');
  await input.setValue(text);
  return input;
};

describe('ClubCombobox filtering', () => {
  it('stays closed until the input is focused or edited', () => {
    const wrapper = mountBox();
    expect(wrapper.find('[data-testid="club-combobox-list"]').exists()).toBe(
      false
    );
  });

  it('lists every club once opened with nothing typed', async () => {
    const wrapper = mountBox();
    await type(wrapper, '');

    expect(optionText(wrapper)).toEqual([
      'Blue Stars FC',
      'Red Hawks SC',
      'Green Valley United',
    ]);
  });

  it('filters clubs matching the typed text, case-insensitively', async () => {
    const wrapper = mountBox();
    await type(wrapper, 'star');

    expect(optionText(wrapper)).toEqual(['Blue Stars FC']);
  });

  it('caps the number of options offered', async () => {
    const manyClubs = Array.from({ length: 12 }, (_, i) => ({
      id: i + 1,
      name: `Club ${i + 1}`,
    }));
    const wrapper = mountBox({ clubs: manyClubs, maxOptions: 5 });
    await type(wrapper, 'club');

    expect(wrapper.findAll('[data-testid="club-combobox-option"]').length).toBe(
      5
    );
  });
});

describe('ClubCombobox search', () => {
  const clubs = [
    { id: 1, name: 'Albion SC', city: 'San Diego' },
    { id: 2, name: 'CF Montréal', city: 'Montréal' },
    { id: 3, name: 'Real Albion', city: 'Boulder', logo_url: '/crest.png' },
  ];

  it('finds a club by city, and ignores accents', async () => {
    const wrapper = mountBox({ clubs });
    await type(wrapper, 'san diego');
    expect(optionText(wrapper)).toEqual(['Albion SC']);
    await type(wrapper, 'montreal');
    expect(optionText(wrapper)).toEqual(['CF Montréal']);
  });

  it('lists names that start with the search first', async () => {
    const wrapper = mountBox({ clubs: [...clubs].reverse() });
    await type(wrapper, 'albion');
    expect(optionText(wrapper)).toEqual(['Albion SC', 'Real Albion']);
  });

  it('counts what it leaves out', async () => {
    const wrapper = mountBox({ clubs, maxOptions: 1 });
    await wrapper.find('input').trigger('focus');
    expect(wrapper.find('[data-testid="club-combobox-more"]').text()).toContain(
      '2 more'
    );
  });

  it('shows the crest of the chosen club', () => {
    const wrapper = mountBox({ clubs, modelValue: 3 });
    expect(wrapper.find('img').attributes('alt')).toBe('Real Albion logo');
  });
});

describe('ClubCombobox pre-selection beyond the cap', () => {
  // Regression for a known SB-964 edge case: a club fan/manager can be
  // pre-selected (SB-599) into a club that sorts outside the first
  // `maxOptions` entries. SearchSelect resolves the displayed label from the
  // options array it is handed, so ClubCombobox must guarantee the selected
  // club is present in that array even before any query is typed — otherwise
  // the input renders blank despite the underlying id being correct.
  const manyClubs = Array.from({ length: 12 }, (_, i) => ({
    id: i + 1,
    name: `Club ${String(i + 1).padStart(2, '0')}`,
  }));

  it('shows the pre-selected club name even when it sorts past maxOptions', () => {
    const wrapper = mountBox({
      clubs: manyClubs,
      maxOptions: 8,
      modelValue: 12,
    });

    expect(
      wrapper.find('[data-testid="club-combobox-input"]').element.value
    ).toBe('Club 12');
  });

  it('still lists the pre-selected club in the open dropdown', async () => {
    const wrapper = mountBox({
      clubs: manyClubs,
      maxOptions: 8,
      modelValue: 12,
    });
    await wrapper.find('[data-testid="club-combobox-input"]').trigger('focus');

    expect(optionText(wrapper)).toContain('Club 12');
  });

  it('does not disturb the cap once the user starts typing', async () => {
    const wrapper = mountBox({
      clubs: manyClubs,
      maxOptions: 8,
      modelValue: 12,
    });
    await type(wrapper, 'club');

    expect(wrapper.findAll('[data-testid="club-combobox-option"]').length).toBe(
      8
    );
  });
});

describe('ClubCombobox selection', () => {
  it('emits the club id and fills the input with its name', async () => {
    const wrapper = mountBox();
    await type(wrapper, 'red');
    await wrapper
      .find('[data-testid="club-combobox-option"]')
      .trigger('mousedown');

    expect(wrapper.emitted('update:modelValue').at(-1)).toEqual([2]);
    expect(
      wrapper.find('[data-testid="club-combobox-input"]').element.value
    ).toBe('Red Hawks SC');
  });

  it('clearing the input clears the selection', async () => {
    const wrapper = mountBox({ modelValue: 2 });
    await type(wrapper, '');

    expect(wrapper.emitted('update:modelValue').at(-1)).toEqual([null]);
  });
});

describe('ClubCombobox keyboard', () => {
  it('moves through options with the arrow keys and selects with Enter', async () => {
    const wrapper = mountBox();
    const input = await type(wrapper, '');

    await input.trigger('keydown', { key: 'ArrowDown' });
    await input.trigger('keydown', { key: 'Enter' });

    expect(wrapper.emitted('update:modelValue').at(-1)).toEqual([2]);
  });

  it('closes the list on Escape without selecting', async () => {
    const wrapper = mountBox();
    const input = await type(wrapper, 'blue');

    await input.trigger('keydown', { key: 'Escape' });

    expect(wrapper.find('[data-testid="club-combobox-list"]').exists()).toBe(
      false
    );
    expect(wrapper.emitted('update:modelValue')).toBeUndefined();
  });
});
