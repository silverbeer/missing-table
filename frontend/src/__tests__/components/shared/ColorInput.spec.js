import { describe, it, expect } from 'vitest';
import { mount } from '@vue/test-utils';
import ColorInput from '@/components/shared/ColorInput.vue';

const type = async text => {
  const w = mount(ColorInput, {
    props: { label: 'Primary Color', modelValue: '#112233' },
  });
  await w.find('input:not([type="color"])').setValue(text);
  return w.emitted('update:modelValue')?.[0]?.[0];
};

describe('ColorInput', () => {
  it('adds the # nobody types', async () => {
    expect(await type('AABBCC')).toBe('#AABBCC');
  });

  it('lets a half-typed code through, and nothing that is not hex', async () => {
    expect(await type('#A1')).toBe('#A1');
    expect(await type('red')).toBeUndefined();
  });

  it('labels the box', () => {
    const w = mount(ColorInput, { props: { label: 'Text Color' } });
    const label = w.find('label');
    expect(label.text()).toBe('Text Color');
    expect(w.find(`#${label.attributes('for')}`).exists()).toBe(true);
  });
});
