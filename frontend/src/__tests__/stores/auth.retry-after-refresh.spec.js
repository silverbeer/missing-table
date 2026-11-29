/**
 * apiCall's retry after a successful token refresh (SB-1768).
 *
 * apiRequest puts the (expired) Authorization header in options.headers. The
 * retry used to spread those headers last, so the stale token overrode the
 * refreshed one, the retry 401'd again, and apiCall logged the user out even
 * though the refresh had succeeded. A fan returning to a backgrounded
 * tournament page hit this on every refetch once those reads required login.
 */
import { describe, it, expect, beforeEach, afterEach } from 'vitest';
import { useAuthStore } from '@/stores/auth';

const jsonResponse = (body = {}, status = 200) => ({
  ok: status >= 200 && status < 300,
  status,
  headers: { get: () => null },
  json: async () => body,
});

const authOf = call => call[1]?.headers?.Authorization;
const urlOf = call => String(call[0]);

describe('auth store — retry after refresh (SB-1768)', () => {
  let store;

  beforeEach(() => {
    store = useAuthStore();
    store.forceLogout();
    global.fetch.mockReset();
    store.setSession({ access_token: 'expired', refresh_token: 'r1' });
  });

  afterEach(() => {
    store.forceLogout();
  });

  it('retries with the refreshed token and keeps the session', async () => {
    global.fetch
      .mockResolvedValueOnce(jsonResponse({ detail: 'expired' }, 401))
      // POST /api/auth/refresh
      .mockResolvedValueOnce(
        jsonResponse({
          session: { access_token: 'fresh', refresh_token: 'r2' },
        })
      )
      .mockResolvedValueOnce(jsonResponse({ id: 12, name: 'Fest' }));

    const data = await store.apiRequest('/api/tournaments/12');

    expect(data).toEqual({ id: 12, name: 'Fest' });
    const calls = global.fetch.mock.calls;
    expect(calls).toHaveLength(3);
    expect(authOf(calls[0])).toBe('Bearer expired');
    expect(urlOf(calls[1])).toContain('/api/auth/refresh');
    expect(authOf(calls[2])).toBe('Bearer fresh');
    // No logout: no logout call, session and token intact.
    expect(calls.some(c => urlOf(c).includes('/api/auth/logout'))).toBe(false);
    expect(store.isAuthenticated.value).toBe(true);
    expect(localStorage.getItem('auth_token')).toBe('fresh');
  });

  it('does not log out when the retry still 401s after a good refresh', async () => {
    global.fetch
      .mockResolvedValueOnce(jsonResponse({ detail: 'expired' }, 401))
      .mockResolvedValueOnce(
        jsonResponse({
          session: { access_token: 'fresh', refresh_token: 'r2' },
        })
      )
      .mockResolvedValueOnce(jsonResponse({ detail: 'nope' }, 401));

    await expect(store.apiRequest('/api/tournaments/12')).rejects.toMatchObject(
      { status: 401 }
    );

    const calls = global.fetch.mock.calls;
    expect(calls.some(c => urlOf(c).includes('/api/auth/logout'))).toBe(false);
    expect(localStorage.getItem('auth_token')).toBe('fresh');
    expect(localStorage.getItem('refresh_token')).toBe('r2');
  });

  it('still logs out when the refresh itself is rejected', async () => {
    global.fetch
      .mockResolvedValueOnce(jsonResponse({ detail: 'expired' }, 401))
      .mockResolvedValueOnce(jsonResponse({ detail: 'bad refresh' }, 401));

    await expect(store.apiRequest('/api/tournaments/12')).rejects.toThrow(
      'Session expired'
    );
    expect(localStorage.getItem('auth_token')).toBeNull();
    expect(localStorage.getItem('refresh_token')).toBeNull();
  });
});
