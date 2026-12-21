import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';
import { pollWhileVisible } from '@/utils/pollWhileVisible';

function fakeDocument(state = 'visible') {
  const target = new EventTarget();
  return {
    visibilityState: state,
    addEventListener: (...a) => target.addEventListener(...a),
    removeEventListener: (...a) => target.removeEventListener(...a),
    set(next) {
      this.visibilityState = next;
      target.dispatchEvent(new Event('visibilitychange'));
    },
  };
}

describe('pollWhileVisible (SB-2285)', () => {
  beforeEach(() => vi.useFakeTimers());
  afterEach(() => vi.useRealTimers());

  it('calls at once, then every interval while visible', () => {
    const fn = vi.fn();
    const poll = pollWhileVisible(fn, 1000, fakeDocument());
    poll.start();
    expect(fn).toHaveBeenCalledTimes(1);
    vi.advanceTimersByTime(3000);
    expect(fn).toHaveBeenCalledTimes(4);
    poll.stop();
  });

  it('does not poll while the tab is hidden', () => {
    const fn = vi.fn();
    const doc = fakeDocument();
    const poll = pollWhileVisible(fn, 1000, doc);
    poll.start();
    doc.set('hidden');
    vi.advanceTimersByTime(60_000);
    expect(fn).toHaveBeenCalledTimes(1);
    poll.stop();
  });

  it('catches up the moment the tab is shown again, then resumes', () => {
    const fn = vi.fn();
    const doc = fakeDocument();
    const poll = pollWhileVisible(fn, 1000, doc);
    poll.start();
    doc.set('hidden');
    vi.advanceTimersByTime(10_000);
    doc.set('visible');
    expect(fn).toHaveBeenCalledTimes(2);
    vi.advanceTimersByTime(1000);
    expect(fn).toHaveBeenCalledTimes(3);
    poll.stop();
  });

  it('starting in a hidden tab fetches once and waits', () => {
    const fn = vi.fn();
    const poll = pollWhileVisible(fn, 1000, fakeDocument('hidden'));
    poll.start();
    vi.advanceTimersByTime(5000);
    expect(fn).toHaveBeenCalledTimes(1);
    poll.stop();
  });

  it('stop ends polling and ignores later visibility changes', () => {
    const fn = vi.fn();
    const doc = fakeDocument();
    const poll = pollWhileVisible(fn, 1000, doc);
    poll.start();
    poll.stop();
    doc.set('hidden');
    doc.set('visible');
    vi.advanceTimersByTime(5000);
    expect(fn).toHaveBeenCalledTimes(1);
  });

  it('start twice does not double the timer', () => {
    const fn = vi.fn();
    const poll = pollWhileVisible(fn, 1000, fakeDocument());
    poll.start();
    poll.start();
    vi.advanceTimersByTime(1000);
    expect(fn).toHaveBeenCalledTimes(2);
    poll.stop();
  });
});
