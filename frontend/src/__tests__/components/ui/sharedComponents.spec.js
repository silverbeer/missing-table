/** The shared web components (SB-2225): what callers rely on, not their looks. */
import { describe, it, expect, vi } from 'vitest';
import { defineComponent, h, ref } from 'vue';
import { mount } from '@vue/test-utils';
import AppButton from '@/components/ui/AppButton.vue';
import AppChip from '@/components/ui/AppChip.vue';
import AppSelect from '@/components/ui/AppSelect.vue';
import AppTabs from '@/components/ui/AppTabs.vue';
import EmptyState from '@/components/ui/EmptyState.vue';

describe('AppButton', () => {
  it('never submits a form unless asked to', () => {
    expect(mount(AppButton).attributes('type')).toBe('button');
    const submit = mount(AppButton, { attrs: { type: 'submit' } });
    expect(submit.attributes('type')).toBe('submit');
  });

  it('passes clicks through once, and none while disabled', async () => {
    const onClick = vi.fn();
    const w = mount(AppButton, { attrs: { onClick } });
    await w.trigger('click');
    expect(onClick).toHaveBeenCalledTimes(1);

    const off = mount(AppButton, { attrs: { onClick, disabled: true } });
    await off.trigger('click');
    expect(onClick).toHaveBeenCalledTimes(1);
  });

  it('is a real link with href', () => {
    const w = mount(AppButton, { props: { href: 'https://x.test' } });
    expect(w.element.tagName).toBe('A');
    expect(w.attributes('href')).toBe('https://x.test');
    expect(w.attributes('type')).toBeUndefined();
  });
});

it('AppChip says whether it is selected', async () => {
  const w = mount(AppChip, { slots: { default: 'U15' } });
  expect(w.attributes('aria-pressed')).toBe('false');
  await w.setProps({ selected: true });
  expect(w.attributes('aria-pressed')).toBe('true');
});

it('AppTabs marks the current tab and asks for another', async () => {
  const w = mount(AppTabs, {
    props: {
      label: 'My Club',
      modelValue: 'squad',
      accent: '#ffc400',
      tabs: [
        { id: 'squad', label: 'Squad' },
        { id: 'boot', label: 'Golden Boot' },
      ],
    },
  });
  const [squad, boot] = w.findAll('button');
  expect(w.attributes('aria-label')).toBe('My Club');
  expect(squad.attributes('aria-current')).toBe('page');
  expect(boot.attributes('aria-current')).toBeUndefined();
  expect(boot.attributes('style')).toBeUndefined();
  await boot.trigger('click');
  expect(w.emitted('update:modelValue')).toEqual([['boot']]);
});

describe('AppSelect', () => {
  const host = (value, ids) =>
    mount(
      defineComponent({
        setup() {
          const model = ref(value);
          const options = ref(ids);
          return { model, options };
        },
        render() {
          return h(
            AppSelect,
            {
              modelValue: this.model,
              'onUpdate:modelValue': v => (this.model = v),
              'aria-label': 'Team',
            },
            () =>
              this.options.map(id =>
                h('option', { key: id, value: id }, `#${id}`)
              )
          );
        },
      })
    );

  it('keeps a number a number', async () => {
    const w = host(1, [1, 2]);
    // The DOM only knows '2'; the caller's number has to come back.
    await w.find('select').setValue('2');
    expect(w.vm.model).toBe(2);
  });

  it('shows the chosen option when the options arrive later', async () => {
    const w = host(2, []);
    w.vm.options = [1, 2];
    await w.vm.$nextTick();
    await w.vm.$nextTick();
    expect(w.find('select').element.selectedIndex).toBe(1);
  });
});

it('EmptyState shows only the parts it is given', () => {
  const bare = mount(EmptyState, { slots: { default: 'Loading...' } });
  expect(bare.find('h3').exists()).toBe(false);
  expect(bare.find('button').exists()).toBe(false);

  const full = mount(EmptyState, {
    props: { title: 'No squad added yet' },
    slots: { actions: '<button>Go</button>' },
  });
  expect(full.find('h3').text()).toBe('No squad added yet');
  expect(full.find('button').text()).toBe('Go');
});
