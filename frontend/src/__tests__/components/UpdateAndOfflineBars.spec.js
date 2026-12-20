/** The "new version" bar and the "offline" pill (SB-2255). */
import { describe, it, expect, vi } from 'vitest';
import { nextTick, ref } from 'vue';
import { mount } from '@vue/test-utils';

const pwa = vi.hoisted(() => ({ needsRefresh: null, reload: vi.fn() }));
vi.mock('@/composables/usePwaUpdate', () => ({ usePwaUpdate: () => pwa }));

import UpdateAvailablePrompt from '@/components/UpdateAvailablePrompt.vue';
import OfflineIndicator from '@/components/OfflineIndicator.vue';

const updateBar = () => {
  pwa.needsRefresh = ref(true);
  return mount(UpdateAvailablePrompt);
};

describe('UpdateAvailablePrompt', () => {
  it('reloads into the new version', async () => {
    const w = updateBar();
    expect(w.text()).toContain('A new version of MT is ready.');
    await w
      .findAll('button')
      .find(b => b.text() === 'Reload')
      .trigger('click');
    expect(pwa.reload).toHaveBeenCalledOnce();
  });

  it('can be dismissed, and comes back for the next version', async () => {
    const w = updateBar();
    await w.find('[data-testid="banner-close"]').trigger('click');
    expect(w.find('[role="dialog"]').exists()).toBe(false);
    pwa.needsRefresh.value = false;
    await nextTick();
    pwa.needsRefresh.value = true;
    await nextTick();
    expect(w.find('[role="dialog"]').exists()).toBe(true);
  });
});

describe('OfflineIndicator', () => {
  it('shows only while there is no connection', async () => {
    const w = mount(OfflineIndicator);
    expect(w.find('[role="status"]').exists()).toBe(false);
    window.dispatchEvent(new Event('offline'));
    await nextTick();
    expect(w.find('[role="status"]').text()).toContain('Offline');
    window.dispatchEvent(new Event('online'));
    await nextTick();
    expect(w.find('[role="status"]').exists()).toBe(false);
  });
});
