/** Logging out asks first, in the app's own dialog (SB-2255). */
import { describe, it, expect, vi, beforeEach } from 'vitest';
import { flushPromises, mount } from '@vue/test-utils';
import { answer, messages } from '@/composables/useMessages';

const logout = vi.hoisted(() => vi.fn());
vi.mock('@/stores/auth', () => ({
  useAuthStore: () => ({
    logout,
    state: { profile: { role: 'team-fan', display_name: 'Sam' } },
  }),
}));

import BaseProfile from '@/components/profiles/BaseProfile.vue';

const pressLogOut = async () => {
  const w = mount(BaseProfile, { shallow: false });
  await w
    .findAll('button')
    .find(b => /log ?out/i.test(b.text()))
    .trigger('click');
  return w;
};

describe('BaseProfile — log out', () => {
  beforeEach(() => logout.mockReset());

  it('stays signed in on no', async () => {
    const w = await pressLogOut();
    expect(messages.question.title).toBe('Log out?');
    answer(false);
    await flushPromises();
    expect(logout).not.toHaveBeenCalled();
    expect(w.emitted('logout')).toBeUndefined();
  });

  it('logs out on yes', async () => {
    const w = await pressLogOut();
    answer(true);
    await flushPromises();
    expect(logout).toHaveBeenCalledOnce();
    expect(w.emitted('logout')).toHaveLength(1);
  });
});
