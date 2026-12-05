/**
 * InstagramStoriesSwitch (SB-2021): the scorer's per-match switch for live
 * Instagram Stories, and the composable call behind it.
 */

import { describe, it, expect, vi } from 'vitest';
import { mount, flushPromises } from '@vue/test-utils';

const apiRequest = vi.fn();

vi.mock('@/config/supabase', () => ({
  supabase: {
    channel: vi.fn(() => ({
      on: vi.fn().mockReturnThis(),
      subscribe: vi.fn(),
    })),
    removeChannel: vi.fn(),
  },
}));
vi.mock('@/stores/auth', () => ({
  useAuthStore: () => ({
    isAuthenticated: { value: true },
    isAdmin: { value: true },
    isClubManager: { value: false },
    isTeamManager: { value: false },
    userTeamId: { value: null },
    apiRequest,
  }),
}));
vi.mock('@/config/api', () => ({ getApiBaseUrl: () => 'http://test.example' }));

import InstagramStoriesSwitch from '@/components/live/InstagramStoriesSwitch.vue';
import { useLiveMatch } from '@/composables/useLiveMatch';

describe('InstagramStoriesSwitch', () => {
  it('shows the current setting', () => {
    const on = mount(InstagramStoriesSwitch, {
      props: { enabled: true, setEnabled: vi.fn() },
    });
    expect(
      on.find('[data-testid="instagram-stories-input"]').element.checked
    ).toBe(true);
    const off = mount(InstagramStoriesSwitch, {
      props: { enabled: false, setEnabled: vi.fn() },
    });
    expect(
      off.find('[data-testid="instagram-stories-input"]').element.checked
    ).toBe(false);
  });

  it('asks for the new setting when flipped', async () => {
    const setEnabled = vi.fn().mockResolvedValue({ success: true });
    const w = mount(InstagramStoriesSwitch, {
      props: { enabled: false, setEnabled },
    });
    await w.find('[data-testid="instagram-stories-input"]').setValue(true);
    await flushPromises();
    expect(setEnabled).toHaveBeenCalledWith(true);
    expect(w.find('[role="alert"]').exists()).toBe(false);
  });

  it('flips back and says so when the server refuses', async () => {
    const setEnabled = vi
      .fn()
      .mockResolvedValue({ success: false, error: 'x' });
    const w = mount(InstagramStoriesSwitch, {
      props: { enabled: false, setEnabled },
    });
    const input = w.find('[data-testid="instagram-stories-input"]');
    await input.setValue(true);
    await flushPromises();
    expect(input.element.checked).toBe(false);
    expect(w.find('[role="alert"]').text()).toContain('Could not change');
  });
});

// useLiveMatch makes other requests of its own; answer only the switch's.
const storiesAnswer = answer =>
  apiRequest.mockImplementation(async url =>
    url.includes('instagram-stories') ? answer() : null
  );

describe('useLiveMatch — Instagram Stories switch', () => {
  it('is off and unavailable until the server says otherwise', () => {
    const live = useLiveMatch(7);
    expect(live.instagramStories.value).toEqual({
      available: false,
      enabled: false,
    });
  });

  it('PUTs the setting and keeps the answer', async () => {
    storiesAnswer(() => ({ available: true, enabled: true }));
    const live = useLiveMatch(7);
    const result = await live.setInstagramStories(true);
    expect(result.success).toBe(true);
    const [url, opts] = apiRequest.mock.calls.find(([u]) =>
      u.includes('instagram-stories')
    );
    expect(url).toBe(
      'http://test.example/api/matches/7/live/instagram-stories'
    );
    expect(opts.method).toBe('PUT');
    expect(JSON.parse(opts.body)).toEqual({ enabled: true });
    expect(live.instagramStories.value).toEqual({
      available: true,
      enabled: true,
    });
  });

  it('reports a failure and keeps the old setting', async () => {
    storiesAnswer(() => {
      throw new Error('403');
    });
    const live = useLiveMatch(7);
    const result = await live.setInstagramStories(true);
    expect(result.success).toBe(false);
    expect(live.instagramStories.value.enabled).toBe(false);
  });
});
