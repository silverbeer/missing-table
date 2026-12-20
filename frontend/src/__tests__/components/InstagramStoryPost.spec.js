/**
 * InstagramStoryPost (SB-2106): an admin posts the card on screen — any
 * card, exactly as the modal drew it — to the Instagram Story.
 */
import { describe, it, expect, vi, beforeEach } from 'vitest';
import { config, mount, flushPromises } from '@vue/test-utils';

const apiRequest = vi.hoisted(() => vi.fn());
vi.mock('@/stores/auth', () => ({ useAuthStore: () => ({ apiRequest }) }));
vi.mock('@/config/api', () => ({ getApiBaseUrl: () => 'http://api' }));

import InstagramStoryPost from '@/components/InstagramStoryPost.vue';

config.global.stubs = { teleport: true };

const URL_ = 'http://api/api/matches/501/instagram-story/image';
const PNG = new Blob(['png'], { type: 'image/png' });

const mountWith = async ({ get, post, props = {} } = {}) => {
  apiRequest.mockImplementation(async (url, opts) => {
    if (opts?.method === 'POST') return post ? post(opts) : {};
    return get ?? { available: true, posted_at: null };
  });
  const capture = props.capture ?? vi.fn(async () => PNG);
  const w = mount(InstagramStoryPost, {
    props: { matchId: 501, template: 'fest-photo', ...props, capture },
  });
  await flushPromises();
  return { w, capture };
};

const find = (w, id) => w.find(`[data-testid="${id}"]`);

beforeEach(() => {
  apiRequest.mockReset();
});

describe('InstagramStoryPost', () => {
  it('asks about the card on screen', async () => {
    await mountWith({ props: { template: 'stadium' } });
    expect(apiRequest).toHaveBeenCalledWith(`${URL_}?template=stadium`);
  });

  it('shows nothing to someone who may not post', async () => {
    const { w } = await mountWith({ get: { available: false } });
    expect(find(w, 'ig-story-post').exists()).toBe(false);
  });

  it('shows nothing when the check fails', async () => {
    apiRequest.mockImplementation(async () => {
      throw new Error('500');
    });
    const w = mount(InstagramStoryPost, {
      props: { matchId: 501, template: 'fest', capture: vi.fn() },
    });
    await flushPromises();
    expect(find(w, 'ig-story-post').exists()).toBe(false);
  });

  it('confirms, then posts the drawn card with its name', async () => {
    const post = vi.fn(() => ({ posted_at: '2026-12-10T15:00:00Z' }));
    const { w, capture } = await mountWith({ post });
    await find(w, 'ig-story-post-open').trigger('click');
    expect(capture).not.toHaveBeenCalled();
    await find(w, 'ig-story-post-confirm').trigger('click');
    await flushPromises();
    expect(capture).toHaveBeenCalledTimes(1);
    const [url, opts] = apiRequest.mock.calls.at(-1);
    expect(url).toBe(URL_);
    expect(opts.body).toBeInstanceOf(FormData);
    expect(opts.body.get('template')).toBe('fest-photo');
    expect(opts.body.get('file')).toBeInstanceOf(Blob);
    expect(find(w, 'ig-story-post-posted').exists()).toBe(true);
    expect(find(w, 'ig-story-post-open').text()).toBe(
      'Post to Instagram Story again'
    );
  });

  it('cancel draws and posts nothing', async () => {
    const post = vi.fn();
    const { w, capture } = await mountWith({ post });
    await find(w, 'ig-story-post-open').trigger('click');
    await find(w, 'ig-story-post-cancel').trigger('click');
    expect(capture).not.toHaveBeenCalled();
    expect(post).not.toHaveBeenCalled();
  });

  it('a card that cannot be drawn posts nothing and says so', async () => {
    const post = vi.fn();
    const { w } = await mountWith({
      post,
      props: {
        capture: vi.fn(async () => {
          throw new Error('Capture card not mounted');
        }),
      },
    });
    await find(w, 'ig-story-post-open').trigger('click');
    await find(w, 'ig-story-post-confirm').trigger('click');
    await flushPromises();
    expect(post).not.toHaveBeenCalled();
    expect(find(w, 'ig-story-post-error').exists()).toBe(true);
  });

  it("shows the server's reason when it fails", async () => {
    const { w } = await mountWith({
      post: () => {
        throw new Error(
          'This card was just posted. Try again in a few minutes.'
        );
      },
    });
    await find(w, 'ig-story-post-open').trigger('click');
    await find(w, 'ig-story-post-confirm').trigger('click');
    await flushPromises();
    expect(find(w, 'ig-story-post-error').text()).toBe(
      'This card was just posted. Try again in a few minutes.'
    );
  });

  it('is disabled while the card is not ready', async () => {
    const { w } = await mountWith({ props: { disabled: true } });
    expect(find(w, 'ig-story-post-open').attributes('disabled')).toBeDefined();
  });

  it('asks again when the card changes', async () => {
    const { w } = await mountWith();
    await w.setProps({ template: 'fest-post' });
    await flushPromises();
    expect(apiRequest.mock.calls.at(-1)[0]).toBe(`${URL_}?template=fest-post`);
  });
});
