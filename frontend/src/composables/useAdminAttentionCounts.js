/**
 * useAdminAttentionCounts — powers the red dot + hover tooltip on the
 * global top-nav "Admin" link.
 *
 * Reactive singleton (same pattern as useSupportInbox; not Pinia). Polls
 * `GET /api/admin/attention/counts` every 60s while an admin is logged in
 * and the tab is visible (SB-2285).
 * Exposes a `total` ref + a `breakdown` ref the tooltip can render.
 */

import { ref, computed } from 'vue';
import { useAuthStore } from '../stores/auth';
import { getApiBaseUrl } from '../config/api';
import { pollWhileVisible } from '../utils/pollWhileVisible';

const POLL_MS = 60_000;

// ── Module-level singleton state ───────────────────────────────────────────

const total = ref(0);
const breakdown = ref({
  invite_requests: 0,
  channel_requests: 0,
  support_inbox: 0,
  content_reports: 0,
  app_access_requests: 0,
});
const lastError = ref(null);

let poll = null;

// ── Public API ─────────────────────────────────────────────────────────────

export function useAdminAttentionCounts() {
  const authStore = useAuthStore();
  const isAdmin = computed(() => authStore.isAdmin.value);

  async function fetchCounts() {
    if (!isAdmin.value) {
      total.value = 0;
      return;
    }
    try {
      const resp = await fetch(
        `${getApiBaseUrl()}/api/admin/attention/counts`,
        {
          headers: authStore.getAuthHeaders(),
        }
      );
      if (!resp.ok) {
        throw new Error(`HTTP ${resp.status}`);
      }
      const data = await resp.json();
      breakdown.value = {
        invite_requests: data.invite_requests || 0,
        channel_requests: data.channel_requests || 0,
        support_inbox: data.support_inbox || 0,
        content_reports: data.content_reports || 0,
        // An explicit null: the server could not count it. Unknown, not zero.
        app_access_requests:
          data.app_access_requests === null
            ? null
            : data.app_access_requests || 0,
      };
      total.value = data.total || 0;
      lastError.value = null;
    } catch (e) {
      // Badge is best-effort — log and leave the previous count visible.
      console.warn('useAdminAttentionCounts: fetch failed', e);
      lastError.value = e.message;
    }
  }

  function startPolling() {
    if (!poll) poll = pollWhileVisible(fetchCounts, POLL_MS);
    poll.start();
  }

  function stopPolling() {
    poll?.stop();
  }

  // Pluralizing helper for the tooltip — keeps the template clean.
  const tooltip = computed(() => {
    const parts = [];
    const b = breakdown.value;
    if (b.invite_requests > 0) {
      parts.push(
        `${b.invite_requests} invite request${b.invite_requests === 1 ? '' : 's'}`
      );
    }
    if (b.channel_requests > 0) {
      parts.push(
        `${b.channel_requests} channel request${b.channel_requests === 1 ? '' : 's'}`
      );
    }
    if (b.support_inbox > 0) {
      parts.push(
        `${b.support_inbox} unread support message${b.support_inbox === 1 ? '' : 's'}`
      );
    }
    if (b.content_reports > 0) {
      parts.push(
        `${b.content_reports} content report${b.content_reports === 1 ? '' : 's'}`
      );
    }
    if (b.app_access_requests > 0) {
      parts.push(
        `${b.app_access_requests} app access request${b.app_access_requests === 1 ? '' : 's'}`
      );
    }
    if (b.app_access_requests === null) {
      parts.push('app access requests could not be counted');
    }
    return parts.length ? parts.join(' · ') : 'No items need attention';
  });

  return {
    total,
    breakdown,
    tooltip,
    lastError,
    fetchCounts,
    startPolling,
    stopPolling,
  };
}
