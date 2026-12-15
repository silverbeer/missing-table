/**
 * PlayerDetailView — where it fetches from (SB-2176).
 *
 * It fetched a relative `/api/...`, which only works where the page and the
 * API share a host (prod's ingress). Locally the page is on :8080 and the API
 * on :8000, so every player page said "Unable to connect to server". It now
 * goes through the shared API base URL like every other view.
 */

import { afterEach, beforeEach, describe, it, expect, vi } from 'vitest';
import { flushPromises, mount } from '@vue/test-utils';
import PlayerDetailView from '@/components/profiles/PlayerDetailView.vue';
import { getApiBaseUrl } from '@/config/api';

vi.mock('@/stores/auth', () => ({
  useAuthStore: () => ({ accessToken: 'tok', state: { profile: null } }),
}));
vi.mock('@/components/profiles/PlayerPhotoOverlay.vue', () => ({
  default: { template: '<div />' },
}));

const PLAYER = '0b6f3c1e-2a4d-4e8f-9c1b-7d5e3f2a1b0c';

const respond = (status, body = {}) =>
  vi.fn().mockResolvedValue({
    ok: status >= 200 && status < 300,
    status,
    json: () => Promise.resolve(body),
  });

const mountView = () =>
  mount(PlayerDetailView, { props: { playerId: PLAYER } });

describe('PlayerDetailView fetch (SB-2176)', () => {
  beforeEach(() => {
    global.fetch = respond(404);
  });

  afterEach(() => {
    vi.restoreAllMocks();
  });

  it('fetches the profile from the API base URL, not the page host', async () => {
    mountView();
    await flushPromises();

    expect(global.fetch).toHaveBeenCalledTimes(1);
    const [url, opts] = global.fetch.mock.calls[0];
    expect(url).toBe(`${getApiBaseUrl()}/api/players/${PLAYER}/profile`);
    expect(url.startsWith('http')).toBe(true);
    expect(opts.headers.Authorization).toBe('Bearer tok');
  });

  it('says the player was not found on a 404', async () => {
    const wrapper = mountView();
    await flushPromises();

    expect(wrapper.text()).toContain('Player not found');
    expect(wrapper.text()).not.toContain('Unable to connect');
  });

  it('says it cannot connect only when the request itself fails', async () => {
    vi.spyOn(console, 'error').mockImplementation(() => {});
    global.fetch = vi.fn().mockRejectedValue(new TypeError('Failed to fetch'));
    const wrapper = mountView();
    await flushPromises();

    expect(wrapper.text()).toContain('Unable to connect to server');
  });
});
