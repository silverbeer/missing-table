import { describe, it, expect, vi, beforeEach, afterEach } from 'vitest';
import {
  downloadBlob,
  prefersShareSheet,
  shareFile,
  REVOKE_DELAY_MS,
} from '@/utils/saveImage';

describe('downloadBlob (SB-1923)', () => {
  beforeEach(() => {
    vi.useFakeTimers({ toFake: ['setTimeout'] });
    URL.createObjectURL = vi.fn(() => 'blob:x');
    URL.revokeObjectURL = vi.fn();
  });
  afterEach(() => vi.useRealTimers());

  it('names the file and clicks a link that is then removed', () => {
    const click = vi.spyOn(HTMLAnchorElement.prototype, 'click');
    downloadBlob(new Blob(['x'], { type: 'image/png' }), 'card.png');
    expect(click).toHaveBeenCalledTimes(1);
    expect(click.mock.contexts[0].download).toBe('card.png');
    expect(document.querySelector('a[download]')).toBeNull();
    click.mockRestore();
  });

  it('revokes the URL only after the download has had time to start', () => {
    downloadBlob(new Blob(['x']), 'card.png');
    expect(URL.revokeObjectURL).not.toHaveBeenCalled();
    vi.advanceTimersByTime(REVOKE_DELAY_MS - 1);
    expect(URL.revokeObjectURL).not.toHaveBeenCalled();
    vi.advanceTimersByTime(1);
    expect(URL.revokeObjectURL).toHaveBeenCalledWith('blob:x');
  });
});

describe('prefersShareSheet', () => {
  const win = coarse => ({
    matchMedia: q => ({ matches: coarse && q === '(pointer: coarse)' }),
  });

  it('is true on a touch device that can share a PNG', () => {
    expect(
      prefersShareSheet({ nav: { canShare: () => true }, win: win(true) })
    ).toBe(true);
  });

  it('is false on desktop even when the browser can share files', () => {
    expect(
      prefersShareSheet({ nav: { canShare: () => true }, win: win(false) })
    ).toBe(false);
  });

  it('is false when the browser cannot share files', () => {
    expect(
      prefersShareSheet({ nav: { canShare: () => false }, win: win(true) })
    ).toBe(false);
    expect(prefersShareSheet({ nav: {}, win: win(true) })).toBe(false);
  });

  it('is false when canShare throws', () => {
    const nav = {
      canShare: () => {
        throw new TypeError('nope');
      },
    };
    expect(prefersShareSheet({ nav, win: win(true) })).toBe(false);
  });
});

describe('shareFile', () => {
  const file = new File(['x'], 'card.png', { type: 'image/png' });
  const failing = name => ({
    share: () => Promise.reject(Object.assign(new Error(name), { name })),
  });

  it('shares the file', async () => {
    const share = vi.fn(() => Promise.resolve());
    await expect(shareFile(file, { nav: { share } })).resolves.toBe('shared');
    expect(share).toHaveBeenCalledWith({ files: [file] });
  });

  it('treats a closed sheet as cancelled', async () => {
    await expect(shareFile(file, { nav: failing('AbortError') })).resolves.toBe(
      'cancelled'
    );
  });

  it('asks for another tap when the first one expired', async () => {
    await expect(
      shareFile(file, { nav: failing('NotAllowedError') })
    ).resolves.toBe('needs-tap');
  });

  it('rejects on anything else', async () => {
    await expect(
      shareFile(file, { nav: failing('DataError') })
    ).rejects.toThrow('DataError');
  });
});
