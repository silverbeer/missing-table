/**
 * BracketStoryPost (SB-2088): an admin posts the bracket Story card from
 * the share modal.
 */
import { describe, it, expect, vi, beforeEach } from 'vitest';
import { config, mount, flushPromises } from '@vue/test-utils';

const apiRequest = vi.hoisted(() => vi.fn());
vi.mock('@/stores/auth', () => ({ useAuthStore: () => ({ apiRequest }) }));
vi.mock('@/config/api', () => ({ getApiBaseUrl: () => 'http://api' }));

import BracketStoryPost from '@/components/BracketStoryPost.vue';

config.global.stubs = { teleport: true };

const URL_ = 'http://api/api/tournaments/9/instagram-bracket';
const GROUP = 'GA Cup Qualifier Bracket C';
const AVAILABLE = {
  available: true,
  subject: `U16 · ${GROUP}`,
  last_posted_at: null,
  anchor: { match_id: 601, side: 'home' },
};

const mountWith = async (get, post = vi.fn(async () => ({}))) => {
  apiRequest.mockImplementation(async (url, opts) =>
    opts?.method === 'POST' ? post(url, opts) : get
  );
  const w = mount(BracketStoryPost, {
    props: { tournamentId: 9, ageGroupId: 4, group: GROUP },
  });
  await flushPromises();
  return w;
};
const find = (w, id) => w.find(`[data-testid="${id}"]`);

beforeEach(() => apiRequest.mockReset());

describe('BracketStoryPost', () => {
  it('asks for the age group and the bracket', async () => {
    await mountWith(AVAILABLE);
    const u = new URL(apiRequest.mock.calls[0][0]);
    expect(`${u.origin}${u.pathname}`).toBe(URL_);
    expect(u.searchParams.get('age_group_id')).toBe('4');
    expect(u.searchParams.get('group')).toBe(GROUP);
  });

  it('shows nothing to someone who may not post', async () => {
    const w = await mountWith({ available: false });
    expect(find(w, 'bracket-post').exists()).toBe(false);
  });

  it('shows nothing without an answer', async () => {
    const w = await mountWith(null);
    expect(find(w, 'bracket-post').exists()).toBe(false);
  });

  it('asks before posting, then posts this bracket', async () => {
    const post = vi.fn(async () => ({
      media_id: 'm1',
      posted_at: '2026-12-08T19:14:00+00:00',
    }));
    const w = await mountWith(AVAILABLE, post);

    await find(w, 'bracket-post-open').trigger('click');
    expect(post).not.toHaveBeenCalled();
    expect(w.text()).toContain(
      'Post this card to the MissingTable Instagram Story?'
    );

    await find(w, 'bracket-post-confirm').trigger('click');
    await flushPromises();

    const [url, opts] = post.mock.calls[0];
    expect(url).toBe(URL_);
    expect(JSON.parse(opts.body)).toEqual({ age_group_id: 4, group: GROUP });
    expect(find(w, 'bracket-post-posted').exists()).toBe(true);
    // A bracket can go out again as results come in.
    expect(find(w, 'bracket-post-open').exists()).toBe(true);
  });

  it('can be cancelled', async () => {
    const post = vi.fn();
    const w = await mountWith(AVAILABLE, post);
    await find(w, 'bracket-post-open').trigger('click');
    await find(w, 'bracket-post-cancel').trigger('click');
    expect(post).not.toHaveBeenCalled();
    expect(find(w, 'bracket-post-open').exists()).toBe(true);
  });

  it('says when it last posted', async () => {
    const w = await mountWith({
      ...AVAILABLE,
      last_posted_at: '2026-12-05T15:00:00+00:00',
    });
    expect(find(w, 'bracket-post-posted').exists()).toBe(true);
  });

  it("shows the server's reason when it does not post", async () => {
    const post = vi.fn(async () => {
      throw new Error(
        'This bracket was just posted. Try again in a few minutes.'
      );
    });
    const w = await mountWith(AVAILABLE, post);
    await find(w, 'bracket-post-open').trigger('click');
    await find(w, 'bracket-post-confirm').trigger('click');
    await flushPromises();
    expect(find(w, 'bracket-post-error').text()).toContain('just posted');
  });
});
