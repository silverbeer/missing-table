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

const apiRequest = vi.fn();
vi.mock('@/stores/auth', () => ({
  useAuthStore: () => ({ apiRequest, state: { profile: null } }),
}));
vi.mock('@/components/profiles/PlayerPhotoOverlay.vue', () => ({
  default: { template: '<div />' },
}));

const PLAYER = '0b6f3c1e-2a4d-4e8f-9c1b-7d5e3f2a1b0c';

const refused = status => Object.assign(new Error('no'), { status });

const mountView = async () => {
  const wrapper = mount(PlayerDetailView, { props: { playerId: PLAYER } });
  await flushPromises();
  return wrapper;
};

describe('PlayerDetailView', () => {
  beforeEach(() => {
    apiRequest.mockReset();
    vi.spyOn(console, 'error').mockImplementation(() => {});
  });

  afterEach(() => {
    vi.restoreAllMocks();
  });

  // Through the store, which adds the login. It used to send a token the store
  // does not have, so every page was refused (SB-2250).
  it("asks the API base URL with the store's request helper", async () => {
    apiRequest.mockRejectedValue(refused(404));
    await mountView();

    expect(apiRequest).toHaveBeenCalledExactlyOnceWith(
      `${getApiBaseUrl()}/api/players/${PLAYER}/profile`
    );
  });

  it.each([
    [404, 'Player not found'],
    [403, 'You can only view profiles of your teammates'],
    [500, 'Failed to load player profile'],
    [undefined, 'Unable to connect to server'],
  ])('words a %s failure', async (status, words) => {
    apiRequest.mockRejectedValue(refused(status));
    const wrapper = await mountView();

    expect(wrapper.text()).toContain(words);
    expect(wrapper.text()).toContain('Try Again');
  });

  it('shows the player, and only the details and networks they gave', async () => {
    apiRequest.mockResolvedValue({
      success: true,
      player: {
        display_name: 'Sam',
        player_number: 9,
        positions: '["ST","LW"]',
        tiktok_handle: 'sam9',
      },
      recent_games: [
        {
          id: 1,
          match_date: '2026-11-21',
          home_team: { name: 'IFA' },
          away_team: { name: 'Bayside' },
          home_score: null,
          away_score: null,
        },
      ],
    });
    const wrapper = await mountView();

    expect(wrapper.findAll('dt').map(d => d.text())).toEqual([
      'Number',
      'Positions',
    ]);
    expect(wrapper.text()).toContain('ST, LW');
    expect(wrapper.findAll('a').map(a => a.attributes('href'))).toEqual([
      'https://tiktok.com/@sam9',
    ]);
    expect(wrapper.text()).toContain('- - -');
  });
});
