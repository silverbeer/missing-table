/**
 * ConferenceDayPost (SB-2102): an admin posts a conference's Fest day — the
 * schedule, then the results — to the Instagram Story, previewed first.
 */
import { describe, it, expect, vi, beforeEach } from 'vitest';
import { config, mount, flushPromises } from '@vue/test-utils';

const apiRequest = vi.hoisted(() => vi.fn());
const fetchCardPreview = vi.hoisted(() => vi.fn());
vi.mock('@/stores/auth', () => ({ useAuthStore: () => ({ apiRequest }) }));
vi.mock('@/config/api', () => ({ getApiBaseUrl: () => 'http://api' }));
vi.mock('@/utils/cardPreview', () => ({ fetchCardPreview }));

import ConferenceDayPost from '@/components/ConferenceDayPost.vue';

config.global.stubs = { teleport: true };

const OPEN = {
  available: true,
  subject: 'U15 · Showcase · Northeast HG · Sat Dec 5',
  last_posted_at: null,
  anchor: { match_id: 701, side: 'away' },
};
const CLOSED = {
  available: false,
  subject: null,
  last_posted_at: null,
  anchor: null,
};

const PROPS = {
  tournamentId: 9,
  ageGroupId: 3,
  stage: 'showcase',
  conferenceId: 11,
  date: '2026-12-05',
};

const mountWith = async ({ schedule = OPEN, results = CLOSED, post } = {}) => {
  apiRequest.mockImplementation(async (url, opts) => {
    if (opts?.method === 'POST') return post ? post(opts) : {};
    return String(url).includes('mode=results') ? results : schedule;
  });
  const w = mount(ConferenceDayPost, { props: PROPS });
  await flushPromises();
  return w;
};

const find = (w, id) => w.find(`[data-testid="${id}"]`);

beforeEach(() => {
  apiRequest.mockReset();
  fetchCardPreview.mockReset();
  fetchCardPreview.mockResolvedValue({ status: 'ok', url: 'blob:card' });
  globalThis.URL.revokeObjectURL = vi.fn();
});

describe('ConferenceDayPost', () => {
  it('asks for both moments of the chosen day', async () => {
    await mountWith();
    const urls = apiRequest.mock.calls.map(([u]) => new URL(u));
    expect(urls.map(u => u.searchParams.get('mode')).sort()).toEqual([
      'results',
      'schedule',
    ]);
    const u = urls[0];
    expect(u.pathname).toBe('/api/tournaments/9/instagram-conference-day');
    expect(u.searchParams.get('age_group_id')).toBe('3');
    expect(u.searchParams.get('stage')).toBe('showcase');
    expect(u.searchParams.get('conference_id')).toBe('11');
    expect(u.searchParams.get('date')).toBe('2026-12-05');
  });

  it('shows nothing to someone who may not post', async () => {
    const w = await mountWith({ schedule: CLOSED });
    expect(find(w, 'conf-day-post').exists()).toBe(false);
  });

  it('shows nothing when the check fails', async () => {
    apiRequest.mockImplementation(async () => {
      throw new Error('500');
    });
    const w = mount(ConferenceDayPost, { props: PROPS });
    await flushPromises();
    expect(find(w, 'conf-day-post').exists()).toBe(false);
  });

  it('previews the schedule card before posting, then posts it', async () => {
    const post = vi.fn(() => ({
      media_id: 'm1',
      posted_at: '2026-12-05T15:00:00Z',
    }));
    const w = await mountWith({ post });
    await find(w, 'conf-day-post-open').trigger('click');
    await flushPromises();
    expect(fetchCardPreview).toHaveBeenCalledWith(701, {
      templates: ['fest-conference-day-story'],
      side: 'away',
      mode: 'preview',
    });
    expect(find(w, 'conf-day-subject').text()).toBe(OPEN.subject);
    expect(find(w, 'conf-day-preview').attributes('src')).toBe('blob:card');
    // Results are not offered before any score.
    expect(
      find(w, 'conf-day-mode-results').attributes('disabled')
    ).toBeDefined();
    await find(w, 'conf-day-confirm').trigger('click');
    await flushPromises();
    const body = JSON.parse(post.mock.calls[0][0].body);
    expect(body).toEqual({
      age_group_id: 3,
      stage: 'showcase',
      conference_id: 11,
      date: '2026-12-05',
      mode: 'schedule',
    });
    expect(find(w, 'conf-day-posted').text()).toContain('Schedule last posted');
  });

  it('opens on the results once there are any, drawn in result mode', async () => {
    const w = await mountWith({ results: OPEN });
    await find(w, 'conf-day-post-open').trigger('click');
    await flushPromises();
    expect(find(w, 'conf-day-mode-results').attributes('aria-pressed')).toBe(
      'true'
    );
    expect(fetchCardPreview.mock.calls[0][1].mode).toBe('result');
    expect(find(w, 'conf-day-confirm').text()).toBe('Post the results');
  });

  it('cannot post until the card has drawn', async () => {
    fetchCardPreview.mockResolvedValue({ status: 'error' });
    const w = await mountWith();
    await find(w, 'conf-day-post-open').trigger('click');
    await flushPromises();
    expect(find(w, 'conf-day-confirm').attributes('disabled')).toBeDefined();
    expect(find(w, 'conf-day-retry').exists()).toBe(true);
  });

  it("shows the server's reason when it fails", async () => {
    const w = await mountWith({
      post: () => {
        throw new Error('This was just posted. Try again in a few minutes.');
      },
    });
    await find(w, 'conf-day-post-open').trigger('click');
    await flushPromises();
    await find(w, 'conf-day-confirm').trigger('click');
    await flushPromises();
    expect(find(w, 'conf-day-error').text()).toBe(
      'This was just posted. Try again in a few minutes.'
    );
  });
});
