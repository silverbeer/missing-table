import { onUnmounted, watch } from 'vue';
import { useAuthStore } from '@/stores/auth';
import { getApiBaseUrl } from '@/config/api';
import { isTouchDevice } from '@/utils/pwa';
import { useAdminAttentionCounts } from '@/composables/useAdminAttentionCounts';
import { useBlockedUsers } from '@/composables/useBlockedUsers';
import { useNotificationSetup } from '@/composables/useNotificationSetup';
import { useTournamentAnnouncements } from '@/composables/useTournamentAnnouncements';

/**
 * What starts and stops with a session (SB-2272, moved from App.vue): the
 * phone notification guide, the admin attention counts, the Tournaments
 * announcement dot, the MT AI chat check and the live chat blocks.
 *
 * `currentTab` is the open tab (a ref); `aiChatEnabled` the ref the tab
 * list reads. Call from setup after both exist: the announcement watcher
 * runs at once and reads the tab.
 */
export function useSessionServices({ currentTab, aiChatEnabled }) {
  const authStore = useAuthStore();
  const adminAttention = useAdminAttentionCounts();
  const tournamentAnnouncements = useTournamentAnnouncements();
  const blockedUsers = useBlockedUsers();
  const notificationSetup = useNotificationSetup();

  // First authenticated visit on a phone: offer the notification setup
  // guide once. On iPhone the install step is a hard prerequisite for push
  // and there is no way for the user to discover that on their own — Apple
  // exposes no install API, so nothing can prompt them but us (SB-810).
  //
  // Gated on shouldPromptUnprompted, which needs the follows list loaded
  // before it can tell "brand new" from "already set up", and which respects
  // a previous "not now" for 30 days.
  watch(
    () => authStore.isAuthenticated.value,
    async isAuth => {
      if (!isAuth) return;
      if (!isTouchDevice()) return;
      await notificationSetup.ensureFollowsLoaded();
      if (notificationSetup.shouldPromptUnprompted.value) {
        notificationSetup.open('first-login');
      }
    },
    { immediate: true }
  );

  // Start/stop admin attention-counts polling tied to admin status.
  // When a user logs in as admin (or already-admin auth resolves on app
  // boot), kick off the 60s poll; when they log out or lose admin
  // role, stop. Composable handles the auth check + best-effort errors.
  watch(
    () => authStore.isAdmin.value,
    isAdmin => {
      if (isAdmin) {
        adminAttention.startPolling();
      } else {
        adminAttention.stopPolling();
      }
    },
    { immediate: true }
  );

  // Tournaments tab "new announcement" dot (SB-1797). The tabs exist only
  // when signed in, so the list is fetched then — once per app load.
  // Opening the tab marks every current announcement seen, including when
  // the list arrives after the tab is already open (a /tournaments link).
  watch(
    () => authStore.isAuthenticated.value,
    isAuth => {
      if (isAuth) tournamentAnnouncements.load();
    },
    { immediate: true }
  );
  watch(
    [() => currentTab.value, tournamentAnnouncements.hasUnseen],
    ([tab, unseen]) => {
      if (tab === 'match-center' && unseen) {
        tournamentAnnouncements.markSeen();
      }
    },
    { immediate: true }
  );

  // MT AI chat (SB-1500): ask whether it is on whenever someone signs in.
  // Any failure leaves it off — the tab is an extra, never a blocker.
  const loadAiChatStatus = async () => {
    try {
      const status = await authStore.apiRequest(
        `${getApiBaseUrl()}/api/ai/status`
      );
      aiChatEnabled.value =
        status?.enabled === true && status?.web_chat === true;
    } catch {
      aiChatEnabled.value = false;
    }
  };
  watch(
    () => authStore.isAuthenticated.value,
    isAuth => {
      if (isAuth) {
        loadAiChatStatus();
      } else {
        aiChatEnabled.value = false;
      }
    },
    { immediate: true }
  );

  // Live chat blocks (SB-1324): load them for whoever signs in, drop them on
  // sign-out, so realtime chat from a blocked user is hidden from the start.
  watch(
    () => authStore.state.user?.id,
    userId => {
      if (userId) {
        blockedUsers.load();
      } else {
        blockedUsers.clear();
      }
    },
    { immediate: true }
  );

  onUnmounted(() => {
    adminAttention.stopPolling();
  });

  return { adminAttention, tournamentAnnouncements };
}
