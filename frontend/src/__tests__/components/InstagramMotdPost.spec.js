/**
 * InstagramMotdPost (SB-2082): an admin posts the Match of the Day card to
 * the MissingTable Instagram Story from the share modal.
 */
import { describe, it, expect, vi, beforeEach } from 'vitest';
import { mount, flushPromises } from '@vue/test-utils';

const apiRequest = vi.hoisted(() => vi.fn());
vi.mock('@/stores/auth', () => ({ useAuthStore: () => ({ apiRequest }) }));
vi.mock('@/config/api', () => ({ getApiBaseUrl: () => 'http://api' }));

import InstagramMotdPost from '@/components/InstagramMotdPost.vue';

const URL_ = 'http://api/api/matches/501/instagram-motd-story';

const mountWith = async (get, post, props = {}) => {
  apiRequest.mockImplementation(async (url, opts) => {
    if (opts?.method === 'POST') return post();
    return get;
  });
  const w = mount(InstagramMotdPost, { props: { matchId: 501, ...props } });
  await flushPromises();
  return w;
};

const find = (w, id) => w.find(`[data-testid="${id}"]`);

beforeEach(() => apiRequest.mockReset());

describe('InstagramMotdPost', () => {
  it('shows nothing to someone who may not post', async () => {
    const w = await mountWith({ available: false, posted_at: null });
    expect(find(w, 'ig-motd-post').exists()).toBe(false);
  });

  it('shows nothing when the check gives no answer', async () => {
    const w = await mountWith(null);
    expect(find(w, 'ig-motd-post').exists()).toBe(false);
  });

  it('asks before posting, then posts once confirmed', async () => {
    const post = vi.fn(async () => ({
      media_id: 'm1',
      posted_at: '2026-12-08T17:00:00+00:00',
    }));
    const w = await mountWith({ available: true, posted_at: null }, post);

    await find(w, 'ig-motd-open').trigger('click');
    // Nothing goes out on the first tap.
    expect(post).not.toHaveBeenCalled();
    expect(w.text()).toContain(
      'Post this card to the MissingTable Instagram Story?'
    );

    await find(w, 'ig-motd-confirm').trigger('click');
    await flushPromises();

    expect(apiRequest).toHaveBeenCalledWith(URL_, { method: 'POST' });
    expect(find(w, 'ig-motd-posted').exists()).toBe(true);
    expect(find(w, 'ig-motd-open').exists()).toBe(false);
  });

  it('can be cancelled', async () => {
    const post = vi.fn();
    const w = await mountWith({ available: true, posted_at: null }, post);
    await find(w, 'ig-motd-open').trigger('click');
    await find(w, 'ig-motd-cancel').trigger('click');
    expect(post).not.toHaveBeenCalled();
    expect(find(w, 'ig-motd-open').exists()).toBe(true);
  });

  it('says when it already posted, and offers no second post', async () => {
    const w = await mountWith({
      available: true,
      posted_at: '2026-12-08T17:00:00+00:00',
    });
    expect(find(w, 'ig-motd-posted').exists()).toBe(true);
    expect(find(w, 'ig-motd-open').exists()).toBe(false);
  });

  it('shows why it did not post, and lets the admin try again', async () => {
    const post = vi.fn(async () => {
      throw new Error("Instagram's daily posting limit is nearly used up.");
    });
    const w = await mountWith({ available: true, posted_at: null }, post);
    await find(w, 'ig-motd-open').trigger('click');
    await find(w, 'ig-motd-confirm').trigger('click');
    await flushPromises();

    expect(find(w, 'ig-motd-error').text()).toContain('daily posting limit');
    expect(find(w, 'ig-motd-confirm').attributes('disabled')).toBeUndefined();
  });

  it('will not post a card with a photo on it, which the Story cannot carry', async () => {
    const w = await mountWith({ available: true, posted_at: null }, vi.fn(), {
      photoChosen: true,
    });
    expect(find(w, 'ig-motd-open').attributes('disabled')).toBeDefined();
    expect(find(w, 'ig-motd-photo-hint').exists()).toBe(true);
  });
});
