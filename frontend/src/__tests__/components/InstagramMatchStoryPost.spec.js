/**
 * InstagramMatchStoryPost (SB-2099): an admin posts any Fest match's Story
 * card, in the modal's mode, to the MissingTable Instagram Story.
 */
import { describe, it, expect, vi, beforeEach } from 'vitest';
import { mount, flushPromises } from '@vue/test-utils';

const apiRequest = vi.hoisted(() => vi.fn());
vi.mock('@/stores/auth', () => ({ useAuthStore: () => ({ apiRequest }) }));
vi.mock('@/config/api', () => ({ getApiBaseUrl: () => 'http://api' }));

import InstagramMatchStoryPost from '@/components/InstagramMatchStoryPost.vue';

const URL_ = 'http://api/api/matches/501/instagram-story';

const mountWith = async (get, post, props = {}) => {
  apiRequest.mockImplementation(async (url, opts) => {
    if (opts?.method === 'POST') return post();
    return typeof get === 'function' ? get(url) : get;
  });
  const w = mount(InstagramMatchStoryPost, {
    props: { matchId: 501, mode: 'preview', ...props },
  });
  await flushPromises();
  return w;
};

const find = (w, id) => w.find(`[data-testid="${id}"]`);

beforeEach(() => {
  apiRequest.mockReset();
});

describe('InstagramMatchStoryPost', () => {
  it('asks for the mode it is showing', async () => {
    await mountWith({ available: true, posted_at: null }, null, {
      mode: 'result',
    });
    expect(apiRequest).toHaveBeenCalledWith(`${URL_}?mode=result`);
  });

  it('shows nothing to someone who may not post', async () => {
    const w = await mountWith({ available: false, posted_at: null });
    expect(find(w, 'ig-match-story').exists()).toBe(false);
  });

  it('shows nothing when the check fails', async () => {
    apiRequest.mockImplementation(async () => {
      throw new Error('boom');
    });
    const w = mount(InstagramMatchStoryPost, {
      props: { matchId: 501, mode: 'preview' },
    });
    await flushPromises();
    expect(find(w, 'ig-match-story').exists()).toBe(false);
  });

  it('confirms, then posts the mode', async () => {
    const post = vi.fn(() => ({
      media_id: 'm1',
      posted_at: '2026-12-09T15:00:00Z',
    }));
    const w = await mountWith({ available: true, posted_at: null }, post, {
      mode: 'result',
    });
    await find(w, 'ig-match-story-open').trigger('click');
    expect(find(w, 'ig-match-story-confirm').text()).toBe('Post');
    expect(w.text()).toContain('Post this result card');
    await find(w, 'ig-match-story-confirm').trigger('click');
    await flushPromises();
    const [url, opts] = apiRequest.mock.calls.at(-1);
    expect(url).toBe(URL_);
    expect(opts.method).toBe('POST');
    expect(JSON.parse(opts.body)).toEqual({ mode: 'result' });
    expect(find(w, 'ig-match-story-posted').text()).toContain(
      'Result last posted to the Story'
    );
    // A result can go out again as the score moves.
    expect(find(w, 'ig-match-story-open').text()).toBe(
      'Post to Instagram Story again'
    );
  });

  it('cancel posts nothing', async () => {
    const post = vi.fn();
    const w = await mountWith({ available: true, posted_at: null }, post);
    await find(w, 'ig-match-story-open').trigger('click');
    await find(w, 'ig-match-story-cancel').trigger('click');
    expect(post).not.toHaveBeenCalled();
    expect(find(w, 'ig-match-story-open').exists()).toBe(true);
  });

  it("shows the server's reason when it fails", async () => {
    const w = await mountWith({ available: true, posted_at: null }, () => {
      throw new Error('This card was just posted. Try again in a few minutes.');
    });
    await find(w, 'ig-match-story-open').trigger('click');
    await find(w, 'ig-match-story-confirm').trigger('click');
    await flushPromises();
    expect(find(w, 'ig-match-story-error').text()).toBe(
      'This card was just posted. Try again in a few minutes.'
    );
  });

  it('is disabled while a photo is on the card', async () => {
    const w = await mountWith({ available: true, posted_at: null }, null, {
      photoChosen: true,
    });
    expect(find(w, 'ig-match-story-open').attributes('disabled')).toBeDefined();
    expect(find(w, 'ig-match-story-photo-hint').exists()).toBe(true);
  });

  it('asks again when the mode changes', async () => {
    const w = await mountWith(url =>
      String(url).includes('mode=result')
        ? { available: false, posted_at: null }
        : { available: true, posted_at: null }
    );
    expect(find(w, 'ig-match-story').exists()).toBe(true);
    await w.setProps({ mode: 'result' });
    await flushPromises();
    expect(find(w, 'ig-match-story').exists()).toBe(false);
  });
});
