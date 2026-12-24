/**
 * Losing a session removes the session and nothing else (SB-245).
 *
 * Every path that ends a session used to call localStorage.clear(), so an
 * expired login also threw away the theme, saved filters and dismissed
 * prompts. Each path below must remove the auth keys and keep the rest.
 */
import { describe, it, expect, beforeEach, afterEach, vi } from 'vitest';
import { useAuthStore, AUTH_STORAGE_KEYS } from '@/stores/auth';

// Device state that belongs to no session.
const DEVICE_STATE = {
  'mt-theme': 'dark',
  'mt.filters.v1.table.u-1': '{"age":"U15"}',
  'mt.filterPanel.v1.table': 'open',
  'mt.changelog.lastSeenVersion': '1.215.6',
  'mt.followPrompt.dismissed.9': '1',
};

const SUPABASE_KEY = 'sb-abcdefgh-auth-token';

const seed = () => {
  AUTH_STORAGE_KEYS.forEach(key => localStorage.setItem(key, 'x'));
  localStorage.setItem(SUPABASE_KEY, '{}');
  Object.entries(DEVICE_STATE).forEach(([k, v]) => localStorage.setItem(k, v));
  sessionStorage.setItem('mt_return_path', '/tournaments/12');
};

const expectOnlyAuthCleared = () => {
  AUTH_STORAGE_KEYS.forEach(key =>
    expect(localStorage.getItem(key)).toBeNull()
  );
  expect(localStorage.getItem(SUPABASE_KEY)).toBeNull();
  Object.entries(DEVICE_STATE).forEach(([k, v]) =>
    expect(localStorage.getItem(k)).toBe(v)
  );
};

const jsonResponse = (status, body = {}) => ({
  ok: status >= 200 && status < 300,
  status,
  json: async () => body,
});

describe('auth store — session loss keeps device state (SB-245)', () => {
  let store;

  beforeEach(() => {
    store = useAuthStore();
    store.forceLogout();
    localStorage.clear();
    sessionStorage.clear();
    global.fetch.mockReset();
    seed();
  });

  afterEach(() => {
    vi.restoreAllMocks();
    store.forceLogout();
    localStorage.clear();
    sessionStorage.clear();
  });

  it('logout', async () => {
    global.fetch.mockResolvedValue(jsonResponse(200));
    await store.logout();
    expectOnlyAuthCleared();
  });

  it('forceLogout, which also keeps the login return path', () => {
    store.forceLogout();
    expectOnlyAuthCleared();
    expect(sessionStorage.getItem('mt_return_path')).toBe('/tournaments/12');
  });

  it('a rejected refresh token', async () => {
    global.fetch.mockResolvedValue(jsonResponse(401));
    const result = await store.refreshSession();
    expect(result).toMatchObject({ success: false, transient: false });
    expectOnlyAuthCleared();
  });

  it('page load with an expired token and no refresh token', async () => {
    localStorage.removeItem('refresh_token');
    global.fetch.mockResolvedValue(jsonResponse(401));
    await store.initialize();
    expectOnlyAuthCleared();
  });

  it('page load when /api/auth/me fails', async () => {
    global.fetch.mockResolvedValue(jsonResponse(500));
    await store.initialize();
    expectOnlyAuthCleared();
  });

  it('page load when the request throws', async () => {
    vi.spyOn(console, 'error').mockImplementation(() => {});
    global.fetch.mockRejectedValue(new Error('boom'));
    await store.initialize();
    expectOnlyAuthCleared();
  });
});
