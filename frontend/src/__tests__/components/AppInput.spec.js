import { describe, expect, it } from 'vitest';
import { mount } from '@vue/test-utils';
import AppInput from '@/components/ui/AppInput.vue';

const typed = async (attrs, value) => {
  const wrapper = mount(AppInput, { attrs });
  await wrapper.find('input').setValue(value);
  return wrapper.emitted('update:modelValue').at(-1)[0];
};

describe('AppInput', () => {
  it('gives text as typed', async () => {
    expect(await typed({ type: 'text' }, '07')).toBe('07');
  });

  it('gives a number from a number box, and empty stays empty', async () => {
    expect(await typed({ type: 'number' }, '7')).toBe(7);
    const wrapper = mount(AppInput, {
      props: { modelValue: 7 },
      attrs: { type: 'number' },
    });
    await wrapper.find('input').setValue('');
    expect(wrapper.emitted('update:modelValue').at(-1)[0]).toBe('');
  });

  it('is a textarea when multiline', () => {
    const wrapper = mount(AppInput, { props: { multiline: true } });
    expect(wrapper.element.tagName).toBe('TEXTAREA');
  });
});
