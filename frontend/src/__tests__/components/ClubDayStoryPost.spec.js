/**
 * ClubDayStoryPost (SB-2085): an admin posts the Club Day Story card from
 * the share modal, through SB-2019's day post.
 */
import { describe, it, expect, vi, beforeEach } from 'vitest';
import { config, mount, flushPromises } from '@vue/test-utils';

const apiRequest = vi.hoisted(() => vi.fn());
vi.mock('@/stores/auth', () => ({ useAuthStore: () => ({ apiRequest }) }));
vi.mock('@/config/api', () => ({ getApiBaseUrl: () => 'http://api' }));

import ClubDayStoryPost from '@/components/ClubDayStoryPost.vue';

config.global.stubs = { teleport: true };

const URL_ = 'http://api/api/tournaments/9/instagram-day';
const AVAILABLE = {
  available: true,
  subject: 'IFA · Sat Dec 5',
  stories: [{ template: 'club-day-story', label: 'Club day' }],
  last_posted_at: null,
  anchor: { match_id: 501, side: 'home' },
};

const mountWith = async (get, post = vi.fn(async () => ({}))) => {
  apiRequest.mockImplementation(async (url, opts) =>
    opts?.method === 'POST' ? post(url, opts) : get
  );
  const w = mount(ClubDayStoryPost, {
    props: { tournamentId: 9, clubId: 7, date: '2026-12-05' },
  });
  await flushPromises();
  return w;
};
const find = (w, id) => w.find(`[data-testid="${id}"]`);

beforeEach(() => apiRequest.mockReset());

describe('ClubDayStoryPost', () => {
  it('asks for the club and the day', async () => {
    await mountWith(AVAILABLE);
    expect(apiRequest.mock.calls[0][0]).toBe(
      `${URL_}?club_id=7&date=2026-12-05`
    );
  });

  it('shows nothing to someone who may not post', async () => {
    const w = await mountWith({ available: false, stories: [] });
    expect(find(w, 'club-day-post').exists()).toBe(false);
  });

  it('shows nothing when the day would not post the Story card', async () => {
    const w = await mountWith({ ...AVAILABLE, stories: [] });
    expect(find(w, 'club-day-post').exists()).toBe(false);
  });

  it('shows nothing without an answer', async () => {
    const w = await mountWith(null);
    expect(find(w, 'club-day-post').exists()).toBe(false);
  });

  it('asks before posting, then posts the Story card only', async () => {
    const post = vi.fn(async () => ({ posted: [], incomplete: false }));
    const w = await mountWith(AVAILABLE, post);

    await find(w, 'club-day-post-open').trigger('click');
    expect(post).not.toHaveBeenCalled();
    expect(w.text()).toContain(
      'Post this card to the MissingTable Instagram Story?'
    );

    await find(w, 'club-day-post-confirm').trigger('click');
    await flushPromises();

    const [url, opts] = post.mock.calls[0];
    expect(url).toBe(URL_);
    expect(JSON.parse(opts.body)).toEqual({
      club_id: 7,
      date: '2026-12-05',
      templates: ['club-day-story'],
    });
    expect(find(w, 'club-day-post-posted').exists()).toBe(true);
    // A day can go out again as its record changes.
    expect(find(w, 'club-day-post-open').exists()).toBe(true);
  });

  it('can be cancelled', async () => {
    const post = vi.fn();
    const w = await mountWith(AVAILABLE, post);
    await find(w, 'club-day-post-open').trigger('click');
    await find(w, 'club-day-post-cancel').trigger('click');
    expect(post).not.toHaveBeenCalled();
    expect(find(w, 'club-day-post-open').exists()).toBe(true);
  });

  it('says when it last posted', async () => {
    const w = await mountWith({
      ...AVAILABLE,
      last_posted_at: '2026-12-05T15:00:00+00:00',
    });
    expect(find(w, 'club-day-post-posted').exists()).toBe(true);
  });

  it("shows the server's reason when it does not post", async () => {
    const post = vi.fn(async () => {
      throw new Error('This day was just posted. Try again in a few minutes.');
    });
    const w = await mountWith(AVAILABLE, post);
    await find(w, 'club-day-post-open').trigger('click');
    await find(w, 'club-day-post-confirm').trigger('click');
    await flushPromises();
    expect(find(w, 'club-day-post-error').text()).toContain('just posted');
  });
});
