import { onUnmounted, watch } from 'vue';
import { subscribeToMatch } from '@/composables/useMatchRealtime';

/**
 * Keeps the Matches page's rows current while a match is on (SB-2270, moved
 * from MatchesView): a poll every 10 s while a selected team has one live,
 * and realtime updates for every in-progress row on screen.
 *
 * `matches` is the list on screen (a ref); `hasLiveMatches` and
 * `selectedTeam` refs; `fetchMatches` re-reads it. Call from setup.
 */
export function useLiveRows({
  matches,
  hasLiveMatches,
  selectedTeam,
  fetchMatches,
}) {
  let liveMatchRefreshInterval = null; // Auto-refresh interval for live matches

  // Watch for live matches and set up auto-refresh
  watch(hasLiveMatches, newValue => {
    // Clear any existing interval
    if (liveMatchRefreshInterval) {
      clearInterval(liveMatchRefreshInterval);
      liveMatchRefreshInterval = null;
    }

    // If there are live matches, set up auto-refresh every 10 seconds
    if (newValue && selectedTeam.value) {
      console.log(
        'Live match detected - enabling auto-refresh every 10 seconds'
      );
      liveMatchRefreshInterval = setInterval(() => {
        console.log('Auto-refreshing match data for live matches...');
        fetchMatches();
      }, 10000); // Refresh every 10 seconds
    } else {
      console.log('No live matches - auto-refresh disabled');
    }
  });

  // ── SB-66: Realtime updates for in-progress match rows ──
  // The existing 10s polling fallback (above) is kept for safety, but
  // realtime gives instant updates when another device posts a goal /
  // card / clock event, so a second device showing the schedule no
  // longer needs a manual refresh during a live game.
  const realtimeMatchSubs = new Map(); // matchId → handle

  function applyMatchUpdate(newRow) {
    const idx = matches.value.findIndex(m => m.id === newRow.id);
    if (idx !== -1) {
      // Preserve joined display fields (home_team_name etc.) — the
      // payload only carries raw `matches` row columns.
      matches.value[idx] = { ...matches.value[idx], ...newRow };
    }
  }

  function reconcileRealtimeSubs(currentMatches) {
    const liveIds = new Set(
      (currentMatches || [])
        .filter(m => m.match_status === 'in_progress' && m.id)
        .map(m => m.id)
    );
    // Drop subscriptions for matches no longer live or no longer in view.
    for (const [id, handle] of realtimeMatchSubs) {
      if (!liveIds.has(id)) {
        handle.unsubscribe();
        realtimeMatchSubs.delete(id);
      }
    }
    // Add subscriptions for newly-live matches.
    for (const id of liveIds) {
      if (!realtimeMatchSubs.has(id)) {
        realtimeMatchSubs.set(id, subscribeToMatch(id, applyMatchUpdate));
      }
    }
  }

  watch(matches, reconcileRealtimeSubs, { deep: false });

  // Clean up interval + realtime subs on component unmount
  onUnmounted(() => {
    if (liveMatchRefreshInterval) {
      clearInterval(liveMatchRefreshInterval);
      liveMatchRefreshInterval = null;
    }
    for (const handle of realtimeMatchSubs.values()) {
      handle.unsubscribe();
    }
    realtimeMatchSubs.clear();
  });
}
