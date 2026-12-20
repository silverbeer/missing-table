/**
 * CardShareDialog (SB-2255): one card in a few designs, copied or saved. The
 * Safari second tap is the part that is easy to lose.
 */
import { describe, it, expect, vi, beforeEach } from 'vitest';
import { config, flushPromises, mount } from '@vue/test-utils';

const { shareFile, downloadBlob, phone } = vi.hoisted(() => ({
  shareFile: vi.fn(),
  downloadBlob: vi.fn(),
  phone: { value: false },
}));
vi.mock('html2canvas', () => ({
  default: vi.fn(async () => ({
    toBlob: cb => cb(new Blob(['png'], { type: 'image/png' })),
  })),
}));
vi.mock('@/utils/saveImage', () => ({
  downloadBlob,
  shareFile,
  prefersShareSheet: () => phone.value,
}));

import html2canvas from 'html2canvas';
import CardShareDialog from '@/components/ig/CardShareDialog.vue';

config.global.stubs = { teleport: true };

const Card = {
  props: ['rows', 'format'],
  setup: () => ({ root: document.createElement('div') }),
  template: '<div :data-format="format">{{ rows }}</div>',
};
const DESIGNS = [
  {
    key: 'a',
    label: 'Post',
    component: Card,
    background: '#000',
    format: 'post',
  },
  {
    key: 'b',
    label: 'Story',
    component: Card,
    background: '#000',
    format: 'story',
  },
];
const open = () =>
  mount(CardShareDialog, {
    props: {
      id: 'x',
      designs: DESIGNS,
      cardProps: { rows: 3 },
      fileName: 'x.png',
    },
  });
const find = (w, id) => w.find(`[data-testid="x-${id}"]`);
const save = async w => {
  await find(w, 'share-save').trigger('click');
  await flushPromises();
};

describe('CardShareDialog', () => {
  beforeEach(() => {
    vi.clearAllMocks();
    phone.value = false;
  });

  it('draws the chosen design at its own size and names a Story as one', async () => {
    const w = open();
    await save(w);
    expect(html2canvas.mock.calls[0][1]).toMatchObject({ height: 1350 });
    await find(w, 'design-b').trigger('click');
    await save(w);
    expect(html2canvas.mock.calls[1][1]).toMatchObject({ height: 1920 });
    expect(downloadBlob.mock.calls.map(c => c[1])).toEqual([
      'x.png',
      'x-story.png',
    ]);
  });

  it('a refused share waits for a second tap, with the same picture', async () => {
    phone.value = true;
    shareFile.mockResolvedValueOnce('needs-tap').mockResolvedValue('shared');
    const w = open();
    await save(w);
    expect(find(w, 'share-save').text()).toBe('Ready — tap to save');
    await save(w);
    expect(html2canvas).toHaveBeenCalledTimes(1);
    expect(shareFile.mock.calls[1][0]).toBe(shareFile.mock.calls[0][0]);
    expect(find(w, 'share-save').text()).toBe('Save image');
  });

  it('never shares a held picture of another design', async () => {
    phone.value = true;
    shareFile.mockResolvedValueOnce('needs-tap').mockResolvedValue('shared');
    const w = open();
    await save(w);
    await find(w, 'design-b').trigger('click');
    expect(find(w, 'share-save').text()).toBe('Save image');
    await save(w);
    expect(html2canvas).toHaveBeenCalledTimes(2);
  });

  it('says when the drawing fails, and can be tried again', async () => {
    html2canvas.mockRejectedValueOnce(new Error('boom'));
    const w = open();
    await save(w);
    expect(find(w, 'share-error').text()).toContain('Failed to generate');
    await save(w);
    expect(find(w, 'share-error').exists()).toBe(false);
    expect(downloadBlob).toHaveBeenCalledTimes(1);
  });
});
