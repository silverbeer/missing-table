/** Questions and short messages (SB-2252). */
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';
import { mount } from '@vue/test-utils';
import AppMessages from '@/components/ui/AppMessages.vue';
import ConfirmModal from '@/components/ConfirmModal.vue';
import { ask, dismiss, tell } from '@/composables/useMessages';

let w;
beforeEach(() => {
  vi.useFakeTimers();
  w = mount(AppMessages, { global: { stubs: { teleport: true } } });
});
afterEach(() => {
  dismiss();
  w.unmount();
  vi.useRealTimers();
});

const message = () => w.find('[data-testid="app-message"]');

describe('ask', () => {
  it.each([
    ['confirm', true],
    ['cancel', false],
  ])('%s answers %s and closes', async (event, expected) => {
    const reply = ask({ title: 'Delete season?', danger: true });
    await w.vm.$nextTick();
    expect(w.text()).toContain('Delete season?');
    w.findComponent(ConfirmModal).vm.$emit(event);
    expect(await reply).toBe(expected);
    expect(w.findComponent(ConfirmModal).exists()).toBe(false);
  });

  it('a second question answers the first with no', async () => {
    const first = ask({ title: 'One?' });
    ask({ title: 'Two?' });
    expect(await first).toBe(false);
    await w.vm.$nextTick();
    expect(w.text()).toContain('Two?');
    w.findComponent(ConfirmModal).vm.$emit('cancel');
  });
});

describe('tell', () => {
  it('good news leaves by itself', async () => {
    tell('Season deleted.');
    await w.vm.$nextTick();
    expect(message().text()).toContain('Season deleted.');
    vi.advanceTimersByTime(5000);
    await w.vm.$nextTick();
    expect(message().exists()).toBe(false);
  });

  it('a failure stays until it is closed', async () => {
    tell('Failed', 'danger');
    vi.advanceTimersByTime(60000);
    await w.vm.$nextTick();
    expect(message().find('[role="alert"]').exists()).toBe(true);
    await w.find('[aria-label="Dismiss"]').trigger('click');
    expect(message().exists()).toBe(false);
  });
});
