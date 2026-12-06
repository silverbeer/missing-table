/**
 * InstagramDayPost (SB-2019): post a club's or team's Fest day to Stories.
 */
import { describe, it, expect, vi, beforeEach } from 'vitest';
import { mount, flushPromises } from '@vue/test-utils';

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
};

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

beforeEach(() => apiRequest.mockReset());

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
    await w.find('[data-testid="ig-day-post-open"]').trigger('click');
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
    await w.find('[data-testid="ig-day-post-open"]').trigger('click');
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
    await w.find('[data-testid="ig-day-post-open"]').trigger('click');
    for (const b of w.findAll('[data-testid="ig-day-story-choice"]'))
      await b.setValue(false);
    const confirm = w.find('[data-testid="ig-day-confirm"]');
    expect(confirm.attributes('disabled')).toBeDefined();
    await confirm.trigger('click');
    await flushPromises();
    expect(post).not.toHaveBeenCalled();
  });

  it('a club with one Story has nothing to choose', async () => {
    const w = await mountWith(
      { clubId: 7, date: '2026-12-05' },
      { get: { ...AVAILABLE, stories: [AVAILABLE.stories[0]] } }
    );
    await w.find('[data-testid="ig-day-post-open"]').trigger('click');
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
    await w.find('[data-testid="ig-day-post-open"]').trigger('click');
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
    await w.find('[data-testid="ig-day-post-open"]').trigger('click');
    await w.find('[data-testid="ig-day-confirm"]').trigger('click');
    await flushPromises();
    expect(w.find('[data-testid="ig-day-error"]').text()).toContain(
      'just posted'
    );
  });
});
