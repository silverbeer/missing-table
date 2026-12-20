/**
 * /oauth/consent in App.vue (SB-1970): Supabase sends a connector's user here.
 * Signed out, the login modal opens and the link is kept for a Google sign-in's
 * round trip; signed in, the consent page shows instead of the app.
 */
import { mountWithRouter } from '../helpers/mountWithRouter';
import { describe, it, expect, beforeEach, afterEach, vi } from 'vitest';
import { flushPromises } from '@vue/test-utils';
import { createUnauthenticatedStore } from '../helpers/matchFactories';

let mockAuthStore;
vi.mock('@/stores/auth', () => ({ useAuthStore: () => mockAuthStore }));
vi.mock('@/composables/usePwaUpdate', () => ({ usePwaUpdate: () => ({}) }));

const CHROME_STUBS = {
  teleport: true, // the dialogs, kept in the tree
  AuthNav: true,
  VersionFooter: true,
  InstallBanner: true,
  NotificationSetupGuide: true,
  OfflineIndicator: true,
  UpdateAvailablePrompt: true,
  LeagueTable: true,
  LandingPreview: true,
  LoginForm: { template: '<div data-testid="login-form" />' },
  OAuthConsent: { template: '<div data-testid="oauth-consent" />' },
};

const store = () => {
  const s = createUnauthenticatedStore();
  s.userRole = { value: null };
  s.initialize = vi.fn(() => Promise.resolve());
  s.handleOAuthCallback = vi.fn();
  s.clearError = vi.fn();
  return s;
};

const mountAppAt = async (pathname, search = '') => {
  window.location.pathname = pathname;
  window.location.search = search;
  window.location.hash = '';
  const { default: App } = await import('@/App.vue');
  const wrapper = (
    await mountWithRouter(App, {
      path: window.location.pathname + (window.location.search || ''),
      global: { stubs: CHROME_STUBS },
    })
  ).wrapper;
  await flushPromises();
  return wrapper;
};

describe('/oauth/consent', () => {
  beforeEach(() => {
    vi.resetModules();
    window.sessionStorage.clear();
    global.fetch = vi.fn(() =>
      Promise.resolve({ ok: true, json: () => Promise.resolve({}) })
    );
  });

  afterEach(() => {
    delete window.location.pathname;
    delete window.location.hash;
    vi.restoreAllMocks();
  });

  it('signed out: opens the login and keeps the link', async () => {
    mockAuthStore = store();
    const wrapper = await mountAppAt('/oauth/consent', '?authorization_id=a1');

    expect(wrapper.find('[data-testid="login-form"]').exists()).toBe(true);
    expect(wrapper.find('[data-testid="oauth-consent"]').exists()).toBe(false);
    expect(window.sessionStorage.getItem('mt_return_path')).toBe(
      '/oauth/consent?authorization_id=a1'
    );
  });

  it('elsewhere: no login prompt, no stored link', async () => {
    mockAuthStore = store();
    const wrapper = await mountAppAt('/');

    expect(wrapper.find('[data-testid="login-form"]').exists()).toBe(false);
    expect(window.sessionStorage.getItem('mt_return_path')).toBeNull();
  });
});
