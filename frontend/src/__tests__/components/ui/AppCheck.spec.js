import { describe, expect, it } from 'vitest';
import { defineComponent, ref } from 'vue';
import { mount } from '@vue/test-utils';
import AppCheck from '@/components/ui/AppCheck.vue';

const host = (template, initial) =>
  mount(
    defineComponent({
      components: { AppCheck },
      setup: () => ({ v: ref(initial) }),
      template,
    })
  );

describe('AppCheck', () => {
  it('is a tick box for a boolean', async () => {
    const w = host('<AppCheck v-model="v">Goals</AppCheck>', false);
    await w.find('input').setValue(true);
    expect(w.vm.v).toBe(true);
    expect(w.find('label').text()).toBe('Goals');
  });

  it('adds to and takes from a list, as a plain one does', async () => {
    const w = host('<AppCheck v-model="v" value="goal">Goals</AppCheck>', [
      'kickoff',
    ]);
    await w.find('input').setValue(true);
    expect(w.vm.v).toEqual(['kickoff', 'goal']);
    await w.find('input').setValue(false);
    expect(w.vm.v).toEqual(['kickoff']);
  });

  it('is a radio, with attributes on the control and class on the label', async () => {
    const w = host(
      '<AppCheck v-model="v" type="radio" value="b" class="x" data-testid="b" disabled>B</AppCheck>',
      'a'
    );
    const input = w.find('input');
    expect(input.attributes()).toMatchObject({
      type: 'radio',
      'data-testid': 'b',
      disabled: '',
    });
    expect(input.classes()).not.toContain('x');
    expect(w.find('label').classes()).toContain('x');
  });
});
