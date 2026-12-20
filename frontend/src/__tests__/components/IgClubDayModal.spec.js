/**
 * IgClubDayModal (SB-1953, SB-2034, SB-2085): Copy and Download for every
 * card, and an admin's Post only on the Story card it previews.
 */
import { describe, it, expect, vi, beforeEach } from 'vitest';
import { config, mount, flushPromises } from '@vue/test-utils';

vi.mock('@zumer/snapdom', () => ({
  snapdom: vi.fn(async () => ({
    toBlob: async () => new Blob(['png'], { type: 'image/png' }),
  })),
}));
vi.mock('@/utils/saveImage', () => ({
  downloadBlob: vi.fn(),
  prefersShareSheet: () => false,
  shareFile: vi.fn(),
}));

import IgClubDayModal from '@/components/IgClubDayModal.vue';
import { downloadBlob } from '@/utils/saveImage';

config.global.stubs = { teleport: true };

const mountModal = (props = {}) =>
  mount(IgClubDayModal, {
    props: {
      open: true,
      schedule: {},
      fileName: 'club-day-7-2026-12-05.png',
      tournamentId: 9,
      clubId: 7,
      date: '2026-12-05',
      ...props,
    },
    global: {
      stubs: {
        IgFestSchedule: true,
        IgClubDayFixtures: true,
        ClubDayStoryPost: {
          name: 'ClubDayStoryPost',
          props: ['tournamentId', 'clubId', 'date'],
          template: '<div data-testid="post-stub" />',
        },
      },
    },
  });
const find = (w, id) => w.find(`[data-testid="${id}"]`);

describe('IgClubDayModal', () => {
  beforeEach(() => vi.clearAllMocks());

  it('offers the two post designs and the Story', () => {
    const w = mountModal();
    for (const key of ['dusk', 'fixtures', 'story']) {
      expect(find(w, `club-day-design-${key}`).exists()).toBe(true);
    }
  });

  it('has Copy and Download for every card', async () => {
    const w = mountModal();
    for (const key of ['dusk', 'fixtures', 'story']) {
      await find(w, `club-day-design-${key}`).trigger('click');
      expect(find(w, 'club-day-share-copy').exists()).toBe(true);
      expect(find(w, 'club-day-share-save').exists()).toBe(true);
    }
  });

  it('offers Post only on the Story card, for the same club and day', async () => {
    const w = mountModal();
    expect(find(w, 'post-stub').exists()).toBe(false);
    await find(w, 'club-day-design-fixtures').trigger('click');
    expect(find(w, 'post-stub').exists()).toBe(false);

    await find(w, 'club-day-design-story').trigger('click');
    const post = w.findComponent({ name: 'ClubDayStoryPost' });
    expect(post.exists()).toBe(true);
    expect(post.props()).toEqual({
      tournamentId: 9,
      clubId: 7,
      date: '2026-12-05',
    });
  });

  it('draws the Story in Story format and says its size', async () => {
    const w = mountModal();
    await find(w, 'club-day-design-story').trigger('click');
    expect(find(w, 'club-day-preview-card').attributes('format')).toBe('story');
    expect(w.text()).toContain('1080×1920');
  });

  it('offers no Post without a club and day to post', async () => {
    const w = mountModal({ clubId: null });
    await find(w, 'club-day-design-story').trigger('click');
    expect(find(w, 'post-stub').exists()).toBe(false);
  });

  it('reports a copy that fails', async () => {
    Object.defineProperty(globalThis.navigator, 'clipboard', {
      value: { write: vi.fn(() => Promise.reject(new Error('denied'))) },
      configurable: true,
    });
    globalThis.ClipboardItem = class {
      constructor(items) {
        this.items = items;
      }
    };
    const w = mountModal();
    await find(w, 'club-day-share-copy').trigger('click');
    await flushPromises();
    expect(find(w, 'club-day-share-error').text()).toContain(
      'Failed to copy to clipboard'
    );
    expect(downloadBlob).not.toHaveBeenCalled();
  });
});
