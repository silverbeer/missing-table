/**
 * useDeliveryPoll (SB-2113): a list re-fetches quietly while an email still
 * shows "Sending…", and stops when it reports in, after a minute, or on
 * unmount.
 */
import { describe, it, expect, vi, beforeEach, afterEach } from 'vitest';
import { defineComponent, h } from 'vue';
import { mount } from '@vue/test-utils';
import {
  DELIVERY_POLL_INTERVAL_MS,
  DELIVERY_POLL_MAX_MS,
  awaitingDelivery,
  useDeliveryPoll,
} from '@/composables/useDeliveryPoll';

const SENT = [{ email_status: 'sent' }];
const DELIVERED = [{ email_status: 'delivered' }];

beforeEach(() => vi.useFakeTimers());
afterEach(() => vi.useRealTimers());

describe('awaitingDelivery', () => {
  it('is only an accepted email not yet reported on', () => {
    expect(awaitingDelivery({ email_status: 'sent' })).toBe(true);
    for (const s of ['delivered', 'bounced', 'delayed', null, undefined])
      expect(awaitingDelivery({ email_status: s })).toBe(false);
    expect(awaitingDelivery(null)).toBe(false);
  });
});

describe('useDeliveryPoll', () => {
  it('fetches again while an email is still sending', () => {
    const refresh = vi.fn();
    const poll = useDeliveryPoll(refresh);
    poll.afterLoad(SENT);
    vi.advanceTimersByTime(DELIVERY_POLL_INTERVAL_MS - 1);
    expect(refresh).not.toHaveBeenCalled();
    vi.advanceTimersByTime(1);
    expect(refresh).toHaveBeenCalledTimes(1);
  });

  it('stops once nothing is sending', () => {
    const refresh = vi.fn();
    const poll = useDeliveryPoll(refresh);
    poll.afterLoad(DELIVERED);
    poll.afterLoad([]);
    poll.afterLoad(null);
    vi.advanceTimersByTime(DELIVERY_POLL_MAX_MS);
    expect(refresh).not.toHaveBeenCalled();
  });

  it('gives up after a minute, and a new send opens a new minute', () => {
    let t = 0;
    const refresh = vi.fn();
    const poll = useDeliveryPoll(refresh, { now: () => t });
    poll.afterLoad(SENT);
    vi.advanceTimersByTime(DELIVERY_POLL_INTERVAL_MS);
    expect(refresh).toHaveBeenCalledTimes(1);
    // Still sending a minute on: no more fetches.
    t = DELIVERY_POLL_MAX_MS;
    poll.afterLoad(SENT);
    vi.advanceTimersByTime(DELIVERY_POLL_MAX_MS);
    expect(refresh).toHaveBeenCalledTimes(1);
    poll.restart();
    poll.afterLoad(SENT);
    vi.advanceTimersByTime(DELIVERY_POLL_INTERVAL_MS);
    expect(refresh).toHaveBeenCalledTimes(2);
  });

  it('never stacks timers when a load comes in early', () => {
    const refresh = vi.fn();
    const poll = useDeliveryPoll(refresh);
    poll.afterLoad(SENT);
    poll.afterLoad(SENT);
    poll.afterLoad(SENT);
    vi.advanceTimersByTime(DELIVERY_POLL_INTERVAL_MS);
    expect(refresh).toHaveBeenCalledTimes(1);
  });

  it('stops when the page goes away', () => {
    const refresh = vi.fn();
    let poll;
    const Host = defineComponent({
      setup() {
        poll = useDeliveryPoll(refresh);
        return () => h('div');
      },
    });
    const w = mount(Host);
    poll.afterLoad(SENT);
    w.unmount();
    vi.advanceTimersByTime(DELIVERY_POLL_MAX_MS);
    expect(refresh).not.toHaveBeenCalled();
    poll.afterLoad(SENT);
    vi.advanceTimersByTime(DELIVERY_POLL_MAX_MS);
    expect(refresh).not.toHaveBeenCalled();
  });
});
