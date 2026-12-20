/**
 * InstagramDayPost (SB-2019): post a club's or team's Fest day to Stories.
 */
import { describe, it, expect, vi, beforeEach } from 'vitest';
import { config, mount, flushPromises } from '@vue/test-utils';

config.global.stubs = { teleport: true };

const apiRequest = vi.hoisted(() => vi.fn());
vi.mock('@/stores/auth', () => ({ useAuthStore: () => ({ apiRequest }) }));
vi.mock('@/config/api', () => ({ getApiBaseUrl: () => 'http://api' }));

import InstagramDayPost from '@/components/InstagramDayPost.vue';

const AVAILABLE = {
  available: true,
  stories: [
    { template: 'fest-schedule-story', label: 'Team schedule' },
    { template: 'fest-conference-story', label: 'Conference table' },
  ],
  last_posted_at: null,
  anchor: { match_id: 501, side: 'away' },
};

const png = () => ({
  ok: true,
  status: 200,
  blob: async () => new Blob(['x'], { type: 'image/png' }),
});

const mountWith = async (props, answers) => {
  apiRequest.mockImplementation(async (url, opts) =>
    opts?.method === 'POST' ? answers.post() : answers.get
  );
  const w = mount(InstagramDayPost, {
    props: { tournamentId: 9, ...props },
  });
  await flushPromises();
  return w;
};

beforeEach(() => {
  apiRequest.mockReset();
  globalThis.fetch = vi.fn(async () => png());
  globalThis.URL.createObjectURL = vi.fn(() => 'blob:story');
  globalThis.URL.revokeObjectURL = vi.fn();
});

const open = async w => {
  await w.find('[data-testid="ig-day-post-open"]').trigger('click');
  await flushPromises();
};

describe('InstagramDayPost', () => {
  it('shows nothing to someone who may not post', async () => {
    const w = await mountWith(
      { clubId: 7, date: '2026-12-05' },
      { get: { available: false, stories: [], last_posted_at: null } }
    );
    expect(w.find('[data-testid="ig-day-post"]').exists()).toBe(false);
  });

  it("asks about this club's day", async () => {
    await mountWith(
      { clubId: 7, date: '2026-12-05' },
      { get: { ...AVAILABLE, stories: [AVAILABLE.stories[0]] } }
    );
    const [url] = apiRequest.mock.calls[0];
    expect(url).toBe(
      'http://api/api/tournaments/9/instagram-day?club_id=7&date=2026-12-05'
    );
  });

  it('confirms what will post publicly before posting', async () => {
    const post = vi.fn(() => ({ posted: [{}, {}], incomplete: false }));
    const w = await mountWith(
      { teamId: 12, ageGroupId: 4 },
      { get: AVAILABLE, post }
    );
    await open(w);
    expect(w.find('[data-testid="ig-day-post-sheet"]').text()).toContain(
      '@getmissingtable'
    );
    expect(
      w.findAll('[data-testid="ig-day-stories"] li').map(li => li.text())
    ).toEqual(['Team schedule', 'Conference table']);
    expect(post).not.toHaveBeenCalled();

    await w.find('[data-testid="ig-day-confirm"]').trigger('click');
    await flushPromises();
    const [, opts] = apiRequest.mock.calls.at(-1);
    expect(opts.method).toBe('POST');
    expect(JSON.parse(opts.body)).toEqual({
      team_id: 12,
      age_group_id: 4,
      templates: ['fest-schedule-story', 'fest-conference-story'],
    });
    expect(w.find('[data-testid="ig-day-done"]').text()).toContain('Posted at');
  });

  it('names the team and lets the table be left out (SB-2031)', async () => {
    const post = vi.fn(() => ({ posted: [{}], incomplete: false }));
    const w = await mountWith(
      { teamId: 12, ageGroupId: 4 },
      { get: { ...AVAILABLE, subject: 'IFA U19 · HG' }, post }
    );
    await open(w);
    expect(w.find('[data-testid="ig-day-subject"]').text()).toBe(
      'IFA U19 · HG'
    );
    const boxes = w.findAll('[data-testid="ig-day-story-choice"]');
    expect(boxes.map(b => b.element.checked)).toEqual([true, true]);
    await boxes[1].setValue(false);
    await w.find('[data-testid="ig-day-confirm"]').trigger('click');
    await flushPromises();
    const [, opts] = apiRequest.mock.calls.at(-1);
    expect(JSON.parse(opts.body).templates).toEqual(['fest-schedule-story']);
  });

  it('cannot post with nothing ticked', async () => {
    const post = vi.fn();
    const w = await mountWith({ teamId: 12 }, { get: AVAILABLE, post });
    await open(w);
    const boxes = () => w.findAll('[data-testid="ig-day-story-choice"]');
    for (let i = 0; i < boxes().length; i++) await boxes()[i].setValue(false);
    const confirm = () => w.find('[data-testid="ig-day-confirm"]');
    expect(confirm().attributes('disabled')).toBeDefined();
    await confirm().trigger('click');
    await flushPromises();
    expect(post).not.toHaveBeenCalled();
  });

  it('a club with one Story has nothing to choose', async () => {
    const w = await mountWith(
      { clubId: 7, date: '2026-12-05' },
      { get: { ...AVAILABLE, stories: [AVAILABLE.stories[0]] } }
    );
    await open(w);
    expect(w.find('[data-testid="ig-day-story-choice"]').exists()).toBe(false);
    expect(w.find('[data-testid="ig-day-subject"]').exists()).toBe(false);
  });

  it('says when only some Stories posted', async () => {
    const w = await mountWith(
      { teamId: 12 },
      {
        get: AVAILABLE,
        post: () => ({ posted: [{}], incomplete: true }),
      }
    );
    await open(w);
    await w.find('[data-testid="ig-day-confirm"]').trigger('click');
    await flushPromises();
    expect(w.find('[data-testid="ig-day-done"]').text()).toContain(
      'the rest did not post'
    );
  });

  it("shows the server's refusal", async () => {
    const w = await mountWith(
      { clubId: 7, date: '2026-12-05' },
      {
        get: AVAILABLE,
        post: () => {
          throw new Error(
            'This day was just posted. Try again in a few minutes.'
          );
        },
      }
    );
    await open(w);
    await w.find('[data-testid="ig-day-confirm"]').trigger('click');
    await flushPromises();
    expect(w.find('[data-testid="ig-day-error"]').text()).toContain(
      'just posted'
    );
  });

  // ── SB-2039: every Story is previewed before it posts ──────────────────

  it('draws each Story from the anchor match and side, as it will post', async () => {
    const w = await mountWith({ teamId: 12 }, { get: AVAILABLE });
    await open(w);
    const urls = fetch.mock.calls.map(([u]) => u);
    expect(urls).toEqual([
      'http://api/api/matches/501/share-card?template=fest-schedule-story&side=away',
      'http://api/api/matches/501/share-card?template=fest-conference-story&side=away',
    ]);
    expect(w.findAll('[data-testid="ig-day-preview"]')).toHaveLength(2);
    expect(
      w.find('[data-testid="ig-day-confirm"]').attributes('disabled')
    ).toBeUndefined();
  });

  it('cannot post until the ticked Stories have drawn', async () => {
    let finish;
    fetch.mockImplementation(
      () => new Promise(resolve => (finish = () => resolve(png())))
    );
    const post = vi.fn();
    const w = await mountWith(
      { clubId: 7, date: '2026-12-05' },
      { get: { ...AVAILABLE, stories: [AVAILABLE.stories[0]] }, post }
    );
    await w.find('[data-testid="ig-day-post-open"]').trigger('click');
    const confirm = () => w.find('[data-testid="ig-day-confirm"]');
    expect(confirm().attributes('disabled')).toBeDefined();
    await confirm().trigger('click');
    expect(post).not.toHaveBeenCalled();
    finish();
    await flushPromises();
    expect(confirm().attributes('disabled')).toBeUndefined();
  });

  it('a table that cannot be drawn shows as skipped and is unticked', async () => {
    fetch.mockImplementation(async url =>
      url.includes('fest-conference-story') ? { ok: false, status: 422 } : png()
    );
    const post = vi.fn(() => ({ posted: [{}], incomplete: false }));
    const w = await mountWith({ teamId: 12 }, { get: AVAILABLE, post });
    await open(w);
    expect(w.find('[data-testid="ig-day-preview-none"]').exists()).toBe(true);
    const boxes = w.findAll('[data-testid="ig-day-story-choice"]');
    expect(boxes.map(b => b.element.checked)).toEqual([true, false]);
    expect(boxes[1].attributes('disabled')).toBeDefined();
    await w.find('[data-testid="ig-day-confirm"]').trigger('click');
    await flushPromises();
    const [, opts] = apiRequest.mock.calls.at(-1);
    expect(JSON.parse(opts.body).templates).toEqual(['fest-schedule-story']);
  });

  it('a Story that failed to draw blocks Post until it is retried', async () => {
    fetch.mockResolvedValueOnce({ ok: false, status: 503 });
    const w = await mountWith(
      { clubId: 7, date: '2026-12-05' },
      { get: { ...AVAILABLE, stories: [AVAILABLE.stories[0]] } }
    );
    await open(w);
    expect(w.find('[data-testid="ig-day-preview-error"]').exists()).toBe(true);
    expect(
      w.find('[data-testid="ig-day-confirm"]').attributes('disabled')
    ).toBeDefined();
    await w
      .find('[data-testid="ig-day-preview-error"] button')
      .trigger('click');
    await flushPromises();
    expect(w.find('[data-testid="ig-day-preview"]').exists()).toBe(true);
    expect(
      w.find('[data-testid="ig-day-confirm"]').attributes('disabled')
    ).toBeUndefined();
  });
});
