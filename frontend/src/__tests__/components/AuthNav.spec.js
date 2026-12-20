import { beforeEach, describe, expect, it, vi } from 'vitest';
import { mount } from '@vue/test-utils';
import { computed, reactive, ref } from 'vue';

const logout = vi.fn(() => Promise.resolve({ success: true }));
const role = ref('club_manager');
const signedIn = ref(true);
const state = reactive({
  loading: false,
  profile: { display_name: 'Pat', club: { name: 'IFA' } },
});
vi.mock('@/stores/auth', () => ({
  useAuthStore: () => ({
    state,
    userRole: computed(() => role.value),
    isAuthenticated: computed(() => signedIn.value),
    logout,
  }),
}));

import AuthNav from '@/components/AuthNav.vue';

const id = name => `[data-testid="${name}"]`;
const mountNav = () => mount(AuthNav, { attachTo: document.body });

beforeEach(() => {
  document.body.innerHTML = '';
  signedIn.value = true;
  logout.mockClear();
});

describe('AuthNav', () => {
  it('names the club a manager manages', () => {
    const w = mountNav();
    expect(w.find(id('user-name')).text()).toBe('Pat');
    expect(w.find(id('user-role')).text()).toBe('IFA Manager');
  });

  it('opens the menu, and closes it on Escape or a click elsewhere', async () => {
    const w = mountNav();
    const button = w.find(id('user-dropdown'));
    await button.trigger('click');
    expect(w.find(id('dropdown-menu')).exists()).toBe(true);
    expect(button.attributes('aria-expanded')).toBe('true');
    await button.trigger('keydown', { key: 'Escape' });
    expect(w.find(id('dropdown-menu')).exists()).toBe(false);

    await button.trigger('click');
    document.body.click();
    await w.vm.$nextTick();
    expect(w.find(id('dropdown-menu')).exists()).toBe(false);
  });

  it('logs out', async () => {
    const w = mountNav();
    await w.find(id('user-dropdown')).trigger('click');
    await w.find(id('logout-button')).trigger('click');
    expect(logout).toHaveBeenCalledOnce();
    expect(w.emitted('logout')).toHaveLength(1);
  });

  it('signed out, offers Login instead', async () => {
    signedIn.value = false;
    const w = mountNav();
    expect(w.find(id('user-menu')).exists()).toBe(false);
    await w.find(id('nav-login-button')).trigger('click');
    expect(w.emitted('show-login')).toHaveLength(1);
  });
});
