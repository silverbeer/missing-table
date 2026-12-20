/**
 * SB-2038: the final-score post is previewed, hashtags edited, then posted.
 */
import { describe, it, expect, vi, beforeEach } from 'vitest';
import { config, flushPromises, mount } from '@vue/test-utils';

const apiRequest = vi.fn();
vi.mock('@/stores/auth', () => ({ useAuthStore: () => ({ apiRequest }) }));
vi.mock('@/config/api', () => ({ getApiBaseUrl: () => 'http://api' }));

import InstagramFinalSheet from '@/components/live/InstagramFinalSheet.vue';

config.global.stubs = { teleport: true };

const DRAFT = {
  match_id: 7,
  caption: '⚽ IFA 3–1 Oakwood\nScores at missingtable.com',
  hashtags: ['mlsnextfest', 'ifanewengland', 'missingtable'],
  mentions: [],
  max_hashtags: 30,
  templates: ['fest-post', 'stadium'],
  posted: false,
};

const png = () => ({
  ok: true,
  status: 200,
  blob: async () => new Blob(['x'], { type: 'image/png' }),
});

const mountSheet = () =>
  mount(InstagramFinalSheet, { props: { open: true, matchId: 7 } });

beforeEach(() => {
  apiRequest.mockReset();
  globalThis.fetch = vi.fn().mockResolvedValue(png());
  globalThis.URL.createObjectURL = vi.fn(() => 'blob:card');
  globalThis.URL.revokeObjectURL = vi.fn();
});

describe('InstagramFinalSheet', () => {
  it('shows the card, the caption and the suggested hashtags', async () => {
    apiRequest.mockResolvedValueOnce(DRAFT);
    const w = mountSheet();
    await flushPromises();
    expect(apiRequest.mock.calls[0][0]).toBe(
      'http://api/api/matches/7/live/instagram-final'
    );
    expect(w.find('[data-testid="ig-final-image"]').attributes('src')).toBe(
      'blob:card'
    );
    expect(w.find('[data-testid="ig-final-hashtags"]').element.value).toBe(
      '#mlsnextfest #ifanewengland #missingtable'
    );
    expect(w.find('[data-testid="ig-final-caption"]').text()).toContain(
      '#mlsnextfest #ifanewengland #missingtable'
    );
    expect(fetch.mock.calls[0][0]).toContain('template=fest-post');
  });

  it('falls back to the stadium card like the server does', async () => {
    apiRequest.mockResolvedValueOnce(DRAFT);
    fetch.mockResolvedValueOnce({ ok: false, status: 422 });
    mountSheet();
    await flushPromises();
    expect(fetch.mock.calls[1][0]).toContain('template=stadium');
  });

  it('posts the edited hashtags', async () => {
    apiRequest.mockResolvedValueOnce(DRAFT).mockResolvedValueOnce({
      posted: true,
    });
    const w = mountSheet();
    await flushPromises();
    await w
      .find('[data-testid="ig-final-hashtags"]')
      .setValue('#mlsnextfest ifau15');
    expect(w.find('[data-testid="ig-final-caption"]').text()).toContain(
      '#mlsnextfest #ifau15'
    );
    await w.find('[data-testid="ig-final-post"]').trigger('click');
    await flushPromises();
    const [url, opts] = apiRequest.mock.calls[1];
    expect(url).toBe('http://api/api/matches/7/live/instagram-final');
    expect(opts.method).toBe('POST');
    expect(JSON.parse(opts.body)).toEqual({
      hashtags: ['mlsnextfest', 'ifau15'],
    });
    expect(w.find('[data-testid="ig-final-posted"]').exists()).toBe(true);
    expect(w.emitted('posted')).toHaveLength(1);
  });

  it('a bad hashtag blocks Post', async () => {
    apiRequest.mockResolvedValueOnce(DRAFT);
    const w = mountSheet();
    await flushPromises();
    await w.find('[data-testid="ig-final-hashtags"]').setValue('#mls-next');
    expect(w.find('[data-testid="ig-final-hashtag-error"]').exists()).toBe(
      true
    );
    expect(
      w.find('[data-testid="ig-final-post"]').attributes('disabled')
    ).toBeDefined();
  });

  it('no card, no post: the preview is required', async () => {
    apiRequest.mockResolvedValueOnce(DRAFT);
    fetch.mockResolvedValue({ ok: false, status: 503 });
    const w = mountSheet();
    await flushPromises();
    expect(
      w.find('[data-testid="ig-final-post"]').attributes('disabled')
    ).toBeDefined();
  });

  it("shows the server's reason when the post fails", async () => {
    apiRequest
      .mockResolvedValueOnce(DRAFT)
      .mockRejectedValueOnce(new Error('This match is already on Instagram.'));
    const w = mountSheet();
    await flushPromises();
    await w.find('[data-testid="ig-final-post"]').trigger('click');
    await flushPromises();
    expect(w.find('[data-testid="ig-final-error"]').text()).toBe(
      'This match is already on Instagram.'
    );
  });

  it('an already-posted match says so and offers no Post', async () => {
    apiRequest.mockResolvedValueOnce({ ...DRAFT, posted: true });
    const w = mountSheet();
    await flushPromises();
    expect(w.find('[data-testid="ig-final-posted"]').exists()).toBe(true);
    expect(w.find('[data-testid="ig-final-post"]').exists()).toBe(false);
  });
});
