import { onScopeDispose, ref } from 'vue';

/**
 * One shared clock that ticks every minute (SB-1958), so time-based labels
 * ("In Progress" → "Awaiting score") change while a page stays open. A single
 * interval serves every subscriber; it stops when the last one unmounts.
 */
const now = ref(new Date());
let handle = null;
let subscribers = 0;

export function useMinuteClock() {
  subscribers += 1;
  // A newly mounted label reads the time now, not at the last tick.
  now.value = new Date();
  if (!handle) {
    handle = setInterval(() => {
      now.value = new Date();
    }, 60_000);
  }
  onScopeDispose(() => {
    subscribers -= 1;
    if (subscribers <= 0 && handle) {
      clearInterval(handle);
      handle = null;
      subscribers = 0;
    }
  });
  return now;
}
