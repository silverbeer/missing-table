/**
 * ConferenceTablePost (SB-2103): from the Conference page, an admin posts the
 * cross-conference table to the Instagram Story with one conference lit.
 */
import { describe, it, expect, vi, beforeEach } from 'vitest';
import { config, mount, flushPromises } from '@vue/test-utils';

config.global.stubs = { teleport: true };

const apiRequest = vi.hoisted(() => vi.fn());
const fetchCardPreview = vi.hoisted(() => vi.fn());
vi.mock('@/stores/auth', () => ({ useAuthStore: () => ({ apiRequest }) }));
vi.mock('@/config/api', () => ({ getApiBaseUrl: () => 'http://api' }));
vi.mock('@/utils/cardPreview', () => ({ fetchCardPreview }));

import ConferenceTablePost from '@/components/ConferenceTablePost.vue';

const answer = id => ({
  available: true,
  subject: `Conference ${id} · U15`,
  template: 'fest-conference-story',
  last_posted_at: null,
  anchor: { match_id: 700 + id, side: 'home' },
});
const CONFERENCES = [
  { id: 1, name: 'Southeast' },
  { id: 2, name: 'Northeast' },
];

const mountWith = async ({
  get = url => answer(idOf(url)),
  post,
  props = {},
} = {}) => {
  apiRequest.mockImplementation(async (url, opts) => {
    if (opts?.method === 'POST') return post ? post(opts) : {};
    return get(url);
  });
  const w = mount(ConferenceTablePost, {
    props: {
      tournamentId: 9,
      ageGroupId: 3,
      conferences: CONFERENCES,
      initialConferenceId: 2,
      ...props,
    },
  });
  await flushPromises();
  return w;
};

const idOf = url => Number(new URL(url).searchParams.get('conference_id'));
const find = (w, id) => w.find(`[data-testid="${id}"]`);

beforeEach(() => {
  apiRequest.mockReset();
  fetchCardPreview.mockReset();
  fetchCardPreview.mockResolvedValue({ status: 'ok', url: 'blob:card' });
  globalThis.URL.revokeObjectURL = vi.fn();
});

describe('ConferenceTablePost', () => {
  it("asks for the page's conference at the page's age group", async () => {
    await mountWith();
    const u = new URL(apiRequest.mock.calls[0][0]);
    expect(u.pathname).toBe('/api/tournaments/9/instagram-conference-table');
    expect(u.searchParams.get('conference_id')).toBe('2');
    expect(u.searchParams.get('age_group_id')).toBe('3');
  });

  it('all ages asks with no age group', async () => {
    await mountWith({ props: { ageGroupId: null } });
    const u = new URL(apiRequest.mock.calls[0][0]);
    expect(u.searchParams.has('age_group_id')).toBe(false);
  });

  it('shows nothing to someone who may not post', async () => {
    const w = await mountWith({ get: () => ({ available: false }) });
    expect(find(w, 'conf-table-post').exists()).toBe(false);
  });

  it('previews the chosen conference, then posts it', async () => {
    const post = vi.fn(() => ({ posted_at: '2026-12-09T15:00:00Z' }));
    const w = await mountWith({ post });
    await find(w, 'conf-table-post-open').trigger('click');
    await flushPromises();
    expect(fetchCardPreview).toHaveBeenCalledWith(702, {
      templates: ['fest-conference-story'],
      side: 'home',
      through: null,
    });
    expect(find(w, 'conf-table-subject').text()).toBe('Conference 2 · U15');
    await find(w, 'conf-table-confirm').trigger('click');
    await flushPromises();
    expect(JSON.parse(post.mock.calls[0][0].body)).toEqual({
      conference_id: 2,
      age_group_id: 3,
    });
    expect(find(w, 'conf-table-posted').exists()).toBe(true);
  });

  it('another conference asks again and redraws', async () => {
    const w = await mountWith();
    await find(w, 'conf-table-post-open').trigger('click');
    await flushPromises();
    const select = find(w, 'conf-table-conference');
    select.element.value = '1';
    await select.trigger('change');
    await flushPromises();
    expect(idOf(apiRequest.mock.calls.at(-1)[0])).toBe(1);
    expect(fetchCardPreview.mock.calls.at(-1)[0]).toBe(701);
  });

  it('offers no day choice when no day has a result', async () => {
    const w = await mountWith();
    await find(w, 'conf-table-post-open').trigger('click');
    await flushPromises();
    expect(find(w, 'conf-table-through').exists()).toBe(false);
  });

  it('posts the table as it stood after a chosen day (SB-2112)', async () => {
    const post = vi.fn(() => ({ posted_at: '2026-12-09T15:00:00Z' }));
    const w = await mountWith({
      post,
      props: {
        days: [
          { date: '2026-12-05', day: 1 },
          { date: '2026-12-06', day: 2 },
        ],
      },
    });
    await find(w, 'conf-table-post-open').trigger('click');
    await flushPromises();
    const select = find(w, 'conf-table-through');
    expect(select.findAll('option').map(o => o.text())).toEqual([
      'Now: every result so far',
      'After Day 1 · Sat Dec 5',
      'After Day 2 · Sun Dec 6',
    ]);
    await select.setValue('2026-12-05');
    await flushPromises();
    const asked = new URL(apiRequest.mock.calls.at(-1)[0]);
    expect(asked.searchParams.get('through')).toBe('2026-12-05');
    expect(fetchCardPreview.mock.calls.at(-1)[1].through).toBe('2026-12-05');
    await find(w, 'conf-table-confirm').trigger('click');
    await flushPromises();
    expect(JSON.parse(post.mock.calls[0][0].body)).toEqual({
      conference_id: 2,
      age_group_id: 3,
      through: '2026-12-05',
    });
  });

  it('cannot post until the card has drawn', async () => {
    fetchCardPreview.mockResolvedValue({ status: 'error' });
    const w = await mountWith();
    await find(w, 'conf-table-post-open').trigger('click');
    await flushPromises();
    expect(find(w, 'conf-table-confirm').attributes('disabled')).toBeDefined();
  });
});
