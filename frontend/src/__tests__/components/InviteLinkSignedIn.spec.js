/**
 * `?code=` at the App level, signed in (SB-1864).
 *
 * Signup never changes an existing account, so a signed-in user who opens an
 * invite link gets InviteAcceptDialog instead of the signup form. Once the
 * dialog is done, the code is stripped from the URL so a refresh does not
 * offer it again. Signed out, the login modal opens as before.
 *
 * Harness follows TournamentDeepLink.spec.js.
 */

import { describe, it, expect, beforeEach, afterEach, vi } from 'vitest';
import { mount, flushPromises } from '@vue/test-utils';
import { reactive, ref } from 'vue';

let mockAuthStore;
vi.mock('@/stores/auth', () => ({ useAuthStore: () => mockAuthStore }));
vi.mock('@/config/api', () => ({
  getApiBaseUrl: () => 'http://localhost:8000',
}));
vi.mock('@/faro', () => ({
  recordPageView: vi.fn(),
  recordInviteRequest: vi.fn(),
  recordHttpRequest: vi.fn(),
}));
vi.mock('@/composables/usePwaUpdate', () => ({ usePwaUpdate: () => ({}) }));
vi.mock('@/composables/useNotificationSetup', () => ({
  useNotificationSetup: () => ({
    ensureFollowsLoaded: vi.fn(),
    shouldPromptUnprompted: { value: false },
    open: vi.fn(),
  }),
}));

const STUBS = {
  AuthNav: true,
  VersionFooter: true,
  InstallBanner: true,
  NotificationSetupGuide: true,
  OfflineIndicator: true,
  UpdateAvailablePrompt: true,
  LeagueTable: true,
  LandingPreview: true,
  MatchDetailView: true,
  LoginForm: { template: '<div data-testid="login-form-stub" />' },
  InviteAcceptDialog: {
    props: ['code'],
    emits: ['done'],
    template:
      '<button data-testid="invite-dialog-stub" @click="$emit(\'done\')">{{ code }}</button>',
  },
};

const makeStore = ({ signedIn }) => ({
  state: reactive({
    loading: false,
    error: null,
    user: signedIn ? { id: 1 } : null,
    session: signedIn ? { access_token: 'test-token' } : null,
    profile: signedIn ? { role: 'admin' } : null,
  }),
  isAuthenticated: ref(signedIn),
  isAdmin: { value: false },
  isTeamManager: { value: false },
  isClubManager: { value: false },
  canBrowseAll: { value: false },
  userRole: { value: signedIn ? 'admin' : null },
  userTeamId: null,
  userClubId: null,
  apiRequest: vi.fn(() => Promise.resolve([])),
  initialize: vi.fn(() => Promise.resolve()),
  handleOAuthCallback: vi.fn(),
  clearError: vi.fn(),
});

let wrapper = null;
let replaceState;

const mountApp = async search => {
  window.location.pathname = '/';
  window.location.hash = '';
  window.location.search = search;
  const { default: App } = await import('@/App.vue');
  wrapper = mount(App, { global: { stubs: STUBS } });
  await flushPromises();
  return wrapper;
};

describe('an invite link', () => {
  beforeEach(() => {
    vi.resetModules();
    global.fetch = vi.fn(() =>
      Promise.resolve({ ok: true, json: () => Promise.resolve({}) })
    );
    replaceState = vi
      .spyOn(window.history, 'replaceState')
      .mockImplementation((_s, _t, url) => {
        const [path, query] = url.split('?');
        window.location.pathname = path;
        window.location.search = query ? `?${query}` : '';
      });
  });

  afterEach(() => {
    if (wrapper) wrapper.unmount();
    wrapper = null;
    vi.restoreAllMocks();
    delete window.location.pathname;
    delete window.location.hash;
    window.location.search = '';
  });

  it('signed in, offers to accept the invite instead of the signup form', async () => {
    mockAuthStore = makeStore({ signedIn: true });
    const w = await mountApp('?code=ABCDEFGHJKLM');

    const dialog = w.find('[data-testid="invite-dialog-stub"]');
    expect(dialog.exists()).toBe(true);
    expect(dialog.text()).toBe('ABCDEFGHJKLM');
    expect(w.find('[data-testid="login-form-stub"]').exists()).toBe(false);
  });

  it('strips the code from the URL once the dialog is done', async () => {
    mockAuthStore = makeStore({ signedIn: true });
    const w = await mountApp('?code=ABCDEFGHJKLM&tab=x');

    await w.find('[data-testid="invite-dialog-stub"]').trigger('click');
    await flushPromises();

    expect(replaceState).toHaveBeenLastCalledWith({}, '', '/?tab=x');
    expect(w.find('[data-testid="invite-dialog-stub"]').exists()).toBe(false);
  });

  it('signed out, opens the login modal and no accept dialog', async () => {
    mockAuthStore = makeStore({ signedIn: false });
    const w = await mountApp('?code=ABCDEFGHJKLM');

    expect(w.find('[data-testid="login-form-stub"]').exists()).toBe(true);
    expect(w.find('[data-testid="invite-dialog-stub"]').exists()).toBe(false);
  });
});
