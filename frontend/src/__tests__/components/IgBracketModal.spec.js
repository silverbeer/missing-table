/**
 * IgBracketModal (SB-2088): Copy and Download for the Story and the post,
 * and an admin's Post only on the Story card it previews.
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

import IgBracketModal from '@/components/IgBracketModal.vue';
import { downloadBlob } from '@/utils/saveImage';

config.global.stubs = { teleport: true };

const GROUP = 'GA Cup Qualifier Bracket C';
const mountModal = (props = {}) =>
  mount(IgBracketModal, {
    props: {
      open: true,
      card: { rounds: [] },
      subject: `U16 · ${GROUP}`,
      fileName: 'u16-bracket-c.png',
      tournamentId: 9,
      ageGroupId: 4,
      group: GROUP,
      ...props,
    },
    global: {
      stubs: {
        IgBracket: {
          name: 'IgBracket',
          props: ['card', 'format'],
          setup() {
            return { root: document.createElement('div') };
          },
          template: '<div :data-format="format" />',
        },
        BracketStoryPost: {
          name: 'BracketStoryPost',
          props: ['tournamentId', 'ageGroupId', 'group'],
          template: '<div data-testid="post-stub" />',
        },
      },
    },
  });
const find = (w, id) => w.find(`[data-testid="${id}"]`);

describe('IgBracketModal', () => {
  beforeEach(() => vi.clearAllMocks());

  it('names the bracket', () => {
    expect(find(mountModal(), 'bracket-share-subject').text()).toBe(
      `U16 · ${GROUP}`
    );
  });

  it('opens on the Story, with Post for the same bracket', () => {
    const w = mountModal();
    expect(find(w, 'bracket-design-story').attributes('aria-pressed')).toBe(
      'true'
    );
    const post = w.findComponent({ name: 'BracketStoryPost' });
    expect(post.props()).toEqual({
      tournamentId: 9,
      ageGroupId: 4,
      group: GROUP,
    });
    expect(w.text()).toContain('1080×1920');
  });

  it('the post card has Copy and Download but no Post', async () => {
    const w = mountModal();
    await find(w, 'bracket-design-post').trigger('click');
    expect(find(w, 'post-stub').exists()).toBe(false);
    expect(find(w, 'bracket-share-copy').exists()).toBe(true);
    expect(find(w, 'bracket-share-save').exists()).toBe(true);
    expect(w.find('[data-format="post"]').exists()).toBe(true);
    expect(w.text()).toContain('1080×1350');
  });

  it('offers no Post without a bracket to post', () => {
    const w = mountModal({ group: null });
    expect(find(w, 'post-stub').exists()).toBe(false);
  });

  it('downloads the card it shows', async () => {
    const w = mountModal();
    await find(w, 'bracket-share-save').trigger('click');
    await flushPromises();
    expect(downloadBlob).toHaveBeenCalledWith(
      expect.any(Blob),
      'u16-bracket-c-story.png'
    );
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
    await find(w, 'bracket-share-copy').trigger('click');
    await flushPromises();
    expect(find(w, 'bracket-share-error').text()).toContain(
      'Failed to copy to clipboard'
    );
  });
});
