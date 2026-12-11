/**
 * Re-fetch a list while any of its emails still shows "Sending…" (SB-2113).
 *
 * Delivery status arrives by webhook (SB-1814), usually a second or two after
 * the email is accepted, so a list fetched at send time shows "Sending…" and
 * never moves until the page is reloaded. Call `afterLoad(rows)` after every
 * fetch: while a row is still `sent` it schedules one more quiet `refresh()`,
 * for at most `maxMs` from the first time it saw one. `restart()` opens a new
 * window, for a new send (create or resend). Stops on unmount.
 */
import { getCurrentInstance, onBeforeUnmount } from 'vue';

export const DELIVERY_POLL_INTERVAL_MS = 3000;
export const DELIVERY_POLL_MAX_MS = 60000;

/** True while a row's email has been accepted but not yet reported on. */
export const awaitingDelivery = row => row?.email_status === 'sent';

export function useDeliveryPoll(
  refresh,
  {
    interval = DELIVERY_POLL_INTERVAL_MS,
    maxMs = DELIVERY_POLL_MAX_MS,
    now = () => Date.now(),
  } = {}
) {
  let timer = null;
  let windowStart = null;
  let stopped = false;

  const clear = () => {
    if (timer) clearTimeout(timer);
    timer = null;
  };

  const afterLoad = rows => {
    clear();
    if (stopped) return;
    if (!(rows || []).some(awaitingDelivery)) {
      windowStart = null;
      return;
    }
    if (windowStart == null) windowStart = now();
    if (now() - windowStart >= maxMs) return;
    timer = setTimeout(() => {
      timer = null;
      if (!stopped) refresh();
    }, interval);
  };

  const restart = () => {
    windowStart = null;
  };

  const stop = () => {
    stopped = true;
    clear();
  };

  if (getCurrentInstance()) onBeforeUnmount(stop);

  return { afterLoad, restart, stop };
}
