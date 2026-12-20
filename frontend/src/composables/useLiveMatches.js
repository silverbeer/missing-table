import { computed, onUnmounted, ref, watch } from 'vue';
import { useRoute, useRouter } from 'vue-router';
import { getApiBaseUrl } from '@/config/api';
import { tabPath } from '@/router';
import { useAuthStore } from '@/stores/auth';
import { liveMatchesQuery } from '@/utils/roles';

/** The LIVE tab: which matches are on now, and which one is open. */
export function useLiveMatches() {
  const authStore = useAuthStore();
  const route = useRoute();
  const router = useRouter();

  const liveMatches = ref([]);
  // /live/<match id> (SB-2173). A bare /live with one match live shows that
  // match; with several, the picker.
  const selectedLiveMatchId = computed(() => {
    if (route.name !== 'live') return null;
    if (route.params.matchId) return Number(route.params.matchId);
    return liveMatches.value.length === 1
      ? liveMatches.value[0].match_id
      : null;
  });
  let liveMatchPollInterval = null;

  // Fetch live matches for the LIVE tab
  const fetchLiveMatches = async () => {
    if (!authStore.isAuthenticated.value) {
      liveMatches.value = [];
      return;
    }

    try {
      const response = await authStore.apiRequest(
        `${getApiBaseUrl()}/api/matches/live${liveMatchesQuery(authStore.userRole.value)}`
      );
      if (Array.isArray(response)) {
        liveMatches.value = response;
      }
    } catch (error) {
      console.error('Error fetching live matches:', error);
    }
  };

  // Start/stop live match polling
  const startLiveMatchPolling = () => {
    if (liveMatchPollInterval) return;
    fetchLiveMatches(); // Fetch immediately
    liveMatchPollInterval = setInterval(fetchLiveMatches, 30000); // Poll every 30s
  };

  const stopLiveMatchPolling = () => {
    if (liveMatchPollInterval) {
      clearInterval(liveMatchPollInterval);
      liveMatchPollInterval = null;
    }
  };

  // Watch for auth changes to start/stop live match polling
  watch(
    () => authStore.isAuthenticated.value,
    isAuth => {
      if (isAuth) {
        startLiveMatchPolling();
      } else {
        stopLiveMatchPolling();
        liveMatches.value = [];
      }
    },
    { immediate: true }
  );
  onUnmounted(stopLiveMatchPolling);

  // The LIVE tab: /live, which shows the one live match or the picker.
  const handleLiveTabClick = () => {
    if (route.name !== 'live') router.push(tabPath('live'));
  };

  // Picking a match from the picker is a new entry: Back returns to it.
  const selectLiveMatch = matchId => {
    router.push(`/live/${matchId}`);
  };

  // Back from a live match: the picker when there are several, else the
  // Fixtures tab.
  const handleLiveMatchBack = () => {
    if (liveMatches.value.length > 1) {
      if (route.params.matchId && router.options.history.state?.back) {
        router.back();
      } else {
        router.push(tabPath('live'));
      }
    } else {
      router.push(tabPath('scores'));
    }
  };

  return {
    liveMatches,
    selectedLiveMatchId,
    handleLiveTabClick,
    selectLiveMatch,
    handleLiveMatchBack,
  };
}
