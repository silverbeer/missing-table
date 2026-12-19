/**
 * SearchSelect.vue tests (SB-964).
 *
 * The generic combobox shell TeamCombobox and ClubCombobox both wrap: it owns
 * the query text, open state and keyboard handling, and takes an
 * already-filtered/capped `options` array from the parent so it stays
 * domain-agnostic.
 *
 * Covers:
 * - Rendering the parent-supplied, already-filtered options (no filtering
 *   logic of its own)
 * - Typing never changes the choice; leaving puts its name back (SB-2230)
 * - The "none" row, the empty and "more" notes, disabled and required
 * - Keyboard: arrows move, Enter selects, Escape closes
 * - Custom #option/#selected slots render instead of the plain label
 */

import { describe, it, expect } from 'vitest';
import { mount } from '@vue/test-utils';
import { h } from 'vue';

import SearchSelect from '@/components/ui/SearchSelect.vue';

const OPTIONS = [
  { id: 1, name: 'Alpha' },
  { id: 2, name: 'Beta' },
  { id: 3, name: 'Gamma' },
];

// Mounted as a form would: the choice comes back in as the new value.
const withModel = (component, props) => {
  const wrapper = mount(component, {
    props: {
      ...props,
      'onUpdate:modelValue': modelValue => wrapper.setProps({ modelValue }),
    },
  });
  return wrapper;
};

const inputText = wrapper =>
  wrapper.find('[data-testid="search-select-input"]').element.value;
const optionLabels = wrapper =>
  wrapper.findAll('[data-testid="search-select-option"]').map(r => r.text());

const mountBox = (props = {}) =>
  withModel(SearchSelect, {
    options: OPTIONS,
    testidPrefix: 'search-select',
    ...props,
  });

const type = async (wrapper, text) => {
  const input = wrapper.find('[data-testid="search-select-input"]');
  await input.setValue(text);
  return input;
};

describe('SearchSelect rendering', () => {
  it('renders the options it is given, unfiltered', async () => {
    const wrapper = mountBox();
    await type(wrapper, 'anything'); // opens the list; filtering is the parent's job

    const rows = wrapper.findAll('[data-testid="search-select-option"]');
    expect(rows.map(r => r.text())).toEqual(['Alpha', 'Beta', 'Gamma']);
  });

  it('stays closed until the input is focused or edited', () => {
    const wrapper = mountBox();
    expect(wrapper.find('[data-testid="search-select-list"]').exists()).toBe(
      false
    );
  });
});

describe('SearchSelect selection', () => {
  it('emits the option id and fills the input with its label', async () => {
    const wrapper = mountBox();
    await type(wrapper, 'be');
    await wrapper
      .findAll('[data-testid="search-select-option"]')[1]
      .trigger('mousedown');

    expect(wrapper.emitted('update:modelValue').at(-1)).toEqual([2]);
    expect(
      wrapper.find('[data-testid="search-select-input"]').element.value
    ).toBe('Beta');
  });

  it('shows the selected option', () => {
    expect(inputText(mountBox({ modelValue: 3 }))).toBe('Gamma');
    expect(inputText(mountBox({ modelValue: '3' }))).toBe('Gamma');
  });

  it('keeps the choice, and its name, when someone types and leaves', async () => {
    const wrapper = mountBox({ modelValue: 1 });
    const input = await type(wrapper, 'Alphabet');
    expect(wrapper.emitted('update:modelValue')).toBeUndefined();

    await input.trigger('blur');

    expect(inputText(wrapper)).toBe('Alpha');
    expect(wrapper.emitted('update:modelValue')).toBeUndefined();
  });

  it('clears the choice when the field is emptied', async () => {
    const wrapper = mountBox({ modelValue: 1 });
    await type(wrapper, '');

    expect(wrapper.emitted('update:modelValue')).toEqual([[null]]);
    expect(wrapper.emitted('change')).toEqual([[null]]);
  });

  it('drops text that was never chosen, so it cannot look chosen', async () => {
    const wrapper = mountBox({ required: true });
    const input = await type(wrapper, 'Alph');
    await input.trigger('blur');

    expect(inputText(wrapper)).toBe('');
    expect(input.element.validity.valueMissing).toBe(true);
  });

  it('says change only when the choice really changed', async () => {
    const wrapper = mountBox({ modelValue: 1 });
    const pick = async i => {
      await wrapper.find('input').trigger('focus');
      await wrapper
        .findAll('[data-testid="search-select-option"]')
        [i].trigger('mousedown');
      await wrapper.find('input').trigger('blur');
    };
    await pick(0);
    expect(wrapper.emitted('change')).toBeUndefined();
    await pick(1);
    expect(wrapper.emitted('change')).toEqual([[2]]);
  });

  it('follows a form that resets', async () => {
    const wrapper = mountBox({ modelValue: 1 });
    await wrapper.setProps({ modelValue: '' });
    expect(inputText(wrapper)).toBe('');
  });

  it('emits the typed text via update:query', async () => {
    const wrapper = mountBox();
    await type(wrapper, 'gam');

    expect(wrapper.emitted('update:query').at(-1)).toEqual(['gam']);
  });
});

describe('SearchSelect keyboard', () => {
  it('moves through options with the arrow keys and selects with Enter', async () => {
    const wrapper = mountBox();
    const input = await type(wrapper, 'a');

    await input.trigger('keydown', { key: 'ArrowDown' });
    await input.trigger('keydown', { key: 'Enter' });

    expect(wrapper.emitted('update:modelValue').at(-1)).toEqual([2]);
  });

  it('wraps backwards with the up arrow', async () => {
    const wrapper = mountBox();
    const input = await type(wrapper, 'a');

    // From the default active index (0), one step up should wrap to the
    // last option (Gamma, id 3) rather than going negative.
    await input.trigger('keydown', { key: 'ArrowUp' });
    await input.trigger('keydown', { key: 'Enter' });

    expect(wrapper.emitted('update:modelValue').at(-1)).toEqual([3]);
  });

  it('closes the list on Escape without selecting', async () => {
    const wrapper = mountBox();
    const input = await type(wrapper, 'a');

    await input.trigger('keydown', { key: 'Escape' });

    expect(wrapper.find('[data-testid="search-select-list"]').exists()).toBe(
      false
    );
    expect(wrapper.emitted('update:modelValue')).toBeUndefined();
  });
});

describe('SearchSelect list', () => {
  it('opens on the whole list, at the current choice', async () => {
    const wrapper = mountBox({ modelValue: 2 });
    await wrapper.find('input').trigger('focus');

    expect(optionLabels(wrapper)).toEqual(['Alpha', 'Beta', 'Gamma']);
    expect(wrapper.emitted('update:query')).toBeUndefined();
    expect(wrapper.find('[aria-selected="true"]').text()).toBe('Beta');
  });

  it('moves the highlight when the mouse moves, not when rows scroll under it', async () => {
    const wrapper = mountBox({ modelValue: 2 });
    await wrapper.find('input').trigger('focus');
    const active = () => wrapper.find('[aria-selected="true"]').text();
    const last = wrapper.findAll('[role="option"]')[2];

    await last.trigger('mouseenter');
    expect(active()).toBe('Beta');
    await last.trigger('mousemove');
    expect(active()).toBe('Gamma');
  });

  it('offers a "none" row until something is typed', async () => {
    const wrapper = mountBox({ modelValue: 2, clearLabel: 'All clubs' });
    const input = wrapper.find('input');
    await input.trigger('focus');
    await wrapper
      .find('[data-testid="search-select-clear"]')
      .trigger('mousedown');

    expect(wrapper.emitted('update:modelValue')).toEqual([[null]]);
    expect(input.attributes('placeholder')).toBe('All clubs');

    await type(wrapper, 'a');
    expect(wrapper.find('[data-testid="search-select-clear"]').exists()).toBe(
      false
    );
  });

  it('says when nothing matches, and when there is nothing at all', async () => {
    const wrapper = mountBox({ options: [], emptyText: 'No clubs yet.' });
    await wrapper.find('input').trigger('focus');
    const note = () => wrapper.find('[data-testid="search-select-empty"]');
    expect(note().text()).toBe('No clubs yet.');

    await type(wrapper, 'zzz');
    expect(note().text()).toBe('No match for “zzz”');
  });

  it('says how many matches are not shown', async () => {
    const wrapper = mountBox({ hiddenCount: 212 });
    await wrapper.find('input').trigger('focus');
    expect(wrapper.find('[data-testid="search-select-more"]').text()).toContain(
      '212 more'
    );
  });

  it('lets a second Escape reach the pop-up around it', async () => {
    const wrapper = mountBox();
    let reached = 0;
    const host = document.createElement('div');
    host.addEventListener('keydown', () => reached++);
    host.append(wrapper.element);
    const input = wrapper.find('input');
    await input.trigger('focus');

    await input.trigger('keydown', { key: 'Escape' });
    expect(reached).toBe(0);
    await input.trigger('keydown', { key: 'Escape' });
    expect(reached).toBe(1);
  });

  it('passes id, label and disabled to the input', async () => {
    const wrapper = mountBox({
      inputId: 'club-picker',
      label: 'Club',
      disabled: true,
    });
    const input = wrapper.find('#club-picker');
    expect(input.attributes('aria-label')).toBe('Club');
    expect(input.attributes('disabled')).toBeDefined();
  });
});

describe('SearchSelect resolveOption', () => {
  // The parent's `options` are searched and capped, so the chosen option is not
  // always among them (SB-964).
  const elsewhere = {
    options: [{ id: 1, name: 'Alpha' }],
    modelValue: 99,
    resolveOption: id => (id === 99 ? { id: 99, name: 'Past the cap' } : null),
  };

  it('names a choice that is not in the options', () => {
    expect(inputText(mountBox(elsewhere))).toBe('Past the cap');
  });

  it('falls back to the options when it finds nothing', () => {
    const wrapper = mountBox({ modelValue: 2, resolveOption: () => null });
    expect(inputText(wrapper)).toBe('Beta');
  });

  it('leaves what is being typed alone when the options change', async () => {
    const wrapper = mountBox(elsewhere);
    await type(wrapper, 'x');
    await wrapper.setProps({ options: [] });
    expect(inputText(wrapper)).toBe('x');
  });

  it('updates the name when new options come with a new one', async () => {
    let name = 'Old name';
    const wrapper = mountBox({
      modelValue: 1,
      resolveOption: () => ({ id: 1, name }),
    });
    expect(inputText(wrapper)).toBe('Old name');

    name = 'New name';
    await wrapper.setProps({ options: [...OPTIONS] });
    expect(inputText(wrapper)).toBe('New name');
  });
});

describe('SearchSelect dark mode', () => {
  // SB-964 replaced a bare native <select> (no dark-mode styling at all,
  // SB-940) with this control specifically so Matches -> My Club picks up
  // theming. Assert the input and option rows use theme tokens (bg-card,
  // text-fg, border-line, bg-brand-*) rather than hardcoded Tailwind grays
  // that would only look right in light mode.
  it('styles the input with theme tokens, not hardcoded colors', () => {
    const wrapper = mountBox();
    const input = wrapper.find('[data-testid="search-select-input"]');

    expect(input.classes()).toEqual(
      expect.arrayContaining(['bg-card', 'text-fg', 'border-line'])
    );
    expect(input.classes().join(' ')).not.toMatch(/bg-white|bg-gray-\d/);
  });

  it('styles the active option row with a dark-mode variant', async () => {
    const wrapper = mountBox();
    const input = await type(wrapper, 'a');
    await input.trigger('keydown', { key: 'ArrowDown' });

    const active = wrapper.findAll('[data-testid="search-select-option"]')[1];
    expect(active.classes().join(' ')).toMatch(/dark:bg-brand-500\/15/);
  });
});

describe('SearchSelect slots', () => {
  it('renders custom #option and #leading content', async () => {
    const wrapper = mount(SearchSelect, {
      props: {
        options: OPTIONS,
        testidPrefix: 'search-select',
        modelValue: 1,
        hasLeading: o => o.id === 1,
      },
      slots: {
        option: props => h('span', `Row: ${props.option.name}`),
        leading: props => h('i', `Crest: ${props.option.name}`),
      },
    });
    expect(wrapper.text()).toContain('Crest: Alpha');

    await type(wrapper, 'a');
    expect(wrapper.text()).toContain('Row: Alpha');
    expect(wrapper.text()).not.toContain('Crest: Alpha');
  });
});
