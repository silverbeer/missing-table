/**
 * Live Match Composable
 *
 * Provides reactive state and methods for live match functionality.
 * Uses Supabase Realtime for push updates of match state and events.
 */

import { ref, computed, onUnmounted, watch } from 'vue';
import { supabase } from '../config/supabase';
import { useAuthStore } from '../stores/auth';
import { getApiBaseUrl } from '../config/api';
import { useMatchLineup } from './useMatchLineup';
import { mergeEventWindow } from '../utils/liveEvents';

// How many of the newest events a chat re-read fetches (SB-1329).
const CHAT_REFRESH_LIMIT = 50;

export function useLiveMatch(matchId) {
  const authStore = useAuthStore();

  // Reactive state
  const matchState = ref(null);
  const events = ref([]);
  // Every sub, position change and card, oldest first (GET /live
  // `pitch_events`, SB-1369). Null when the backend sent none: callers fall
  // back to `events` (SB-2119).
  const pitchEvents = ref(null);
  // Every penalty shootout kick, oldest first (SB-2127).
  const shootoutKicks = ref([]);
  const isLoading = ref(true);
  const error = ref(null);
  const isConnected = ref(false);
  // SB-2021: the scorer's per-match "Post Instagram Stories" switch. Its own
  // ref, because clock and goal responses replace matchState without it.
  const instagramStories = ref({ available: false, enabled: false });
  // SB-2038: the final-score post's preview sheet, for the same scorers.
  const instagramFinal = ref({ available: false, posted: false });

  // Supabase channels
  let matchChannel = null;
  let eventsChannel = null;
  let chatChannel = null;

  // Chat re-reads are coalesced: rings during a fetch trigger one more.
  let chatRefreshing = false;
  let chatRefreshPending = false;

  // Clock update interval
  let clockInterval = null;
  const currentTime = ref(Date.now());

  // Computed: elapsed time in seconds based on timestamps
  const elapsedSeconds = computed(() => {
    if (!matchState.value) return 0;

    const {
      kickoff_time,
      halftime_start,
      second_half_start,
      match_end_time,
      match_status,
      half_duration = 45, // Default to 45 minutes per half
    } = matchState.value;

    const halfDurationSeconds = half_duration * 60;
    const fullMatchSeconds = half_duration * 2 * 60;

    // Match not started
    if (!kickoff_time) return 0;

    // Match ended, or regulation over and gone to pens (SB-2127) - show
    // full match time
    if (
      match_end_time ||
      match_status === 'completed' ||
      matchState.value.shootout_start
    ) {
      return fullMatchSeconds;
    }

    const now = currentTime.value;

    // In second half
    if (second_half_start) {
      const secondHalfElapsed =
        (now - new Date(second_half_start).getTime()) / 1000;
      return halfDurationSeconds + secondHalfElapsed;
    }

    // At halftime
    if (halftime_start && !second_half_start) {
      return halfDurationSeconds;
    }

    // In first half. SB-67: we no longer cap at halfDurationSeconds —
    // the clock keeps counting past 45:00 so the consumer can detect
    // and display stoppage time.
    const firstHalfElapsed = (now - new Date(kickoff_time).getTime()) / 1000;
    return firstHalfElapsed;
  });

  // Computed: formatted elapsed time (MM:SS). Retained for any consumer
  // that wants the raw clock without stoppage notation; the recommended
  // display surface is `clockDisplayFormatted` below.
  const elapsedTimeFormatted = computed(() => {
    const totalSeconds = Math.floor(elapsedSeconds.value);
    const minutes = Math.floor(totalSeconds / 60);
    const seconds = totalSeconds % 60;
    return `${minutes}:${seconds.toString().padStart(2, '0')}`;
  });

  // ── SB-67: Stoppage time ──
  // Once the elapsed clock crosses the half_duration boundary (45:00 by
  // default), we're in stoppage. The badge + the `45+M:SS` formatting in
  // `clockDisplayFormatted` are driven off these three computeds. The
  // backend already records `extra_time` on goals/cards via
  // `calculate_match_minute()` — this is purely a display layer.

  // True only when actively playing past the regulation boundary. False
  // during halftime, at fulltime, before kickoff.
  const isInStoppage = computed(() => {
    if (!matchState.value) return false;
    const {
      kickoff_time,
      halftime_start,
      second_half_start,
      match_end_time,
      match_status,
      half_duration = 45,
    } = matchState.value;

    if (!kickoff_time) return false;
    if (match_end_time || match_status === 'completed') return false;
    if (matchState.value.shootout_start) return false;
    // At halftime (clock paused between halves) — not stoppage.
    if (halftime_start && !second_half_start) return false;

    const halfDurationSeconds = half_duration * 60;
    const fullMatchSeconds = halfDurationSeconds * 2;

    if (second_half_start) {
      return elapsedSeconds.value > fullMatchSeconds;
    }
    return elapsedSeconds.value > halfDurationSeconds;
  });

  // Seconds past the current period's regulation boundary. 0 outside
  // stoppage.
  const stoppageElapsedSeconds = computed(() => {
    if (!isInStoppage.value) return 0;
    const { second_half_start, half_duration = 45 } = matchState.value;
    const halfDurationSeconds = half_duration * 60;
    const boundary = second_half_start
      ? halfDurationSeconds * 2
      : halfDurationSeconds;
    return Math.max(0, elapsedSeconds.value - boundary);
  });

  // Authoritative display string: regulation `MM:SS`, stoppage `45+M:SS`
  // (or `90+M:SS` in the 2nd half).
  const clockDisplayFormatted = computed(() => {
    if (!isInStoppage.value) return elapsedTimeFormatted.value;
    const { second_half_start, half_duration = 45 } = matchState.value;
    const baseMinutes = second_half_start ? half_duration * 2 : half_duration;
    const stoppageWhole = Math.floor(stoppageElapsedSeconds.value);
    const minutes = Math.floor(stoppageWhole / 60);
    const seconds = stoppageWhole % 60;
    return `${baseMinutes}+${minutes}:${seconds.toString().padStart(2, '0')}`;
  });

  // Computed: match period
  const matchPeriod = computed(() => {
    if (!matchState.value) return 'Not Started';

    const {
      kickoff_time,
      halftime_start,
      second_half_start,
      match_end_time,
      match_status,
    } = matchState.value;

    if (match_end_time || match_status === 'completed') return 'Full Time';
    if (matchState.value.shootout_start) return 'Penalties';
    if (second_half_start) return '2nd Half';
    if (halftime_start) return 'Halftime';
    if (kickoff_time) return '1st Half';
    return 'Not Started';
  });

  // Computed: can the current user manage this match?
  const canManage = computed(() => {
    if (!matchState.value) return false;
    if (!authStore.isAuthenticated.value) return false;

    // Admins can manage all
    if (authStore.isAdmin.value) return true;

    // Club managers can manage their club's teams
    if (authStore.isClubManager.value) {
      // This would need club_id check - for now allow
      return true;
    }

    // Team managers can manage their team's matches
    if (authStore.isTeamManager.value) {
      const userTeamId = authStore.userTeamId.value;
      return (
        userTeamId === matchState.value.home_team_id ||
        userTeamId === matchState.value.away_team_id
      );
    }

    return false;
  });

  // Fetch initial match state
  async function fetchMatchState() {
    // Also re-read after a goal or a card. Only the first read may blank the
    // page: the scorer's controls would be rebuilt under their thumb (SB-2256).
    const first = !matchState.value;
    try {
      isLoading.value = first;
      error.value = null;

      const response = await authStore.apiRequest(
        `${getApiBaseUrl()}/api/matches/${matchId}/live`
      );

      if (response) {
        matchState.value = response;
        events.value = response.recent_events || [];
        pitchEvents.value = Array.isArray(response.pitch_events)
          ? response.pitch_events
          : null;
        shootoutKicks.value = Array.isArray(response.shootout_kicks)
          ? response.shootout_kicks
          : [];
        if (response.instagram_stories) {
          instagramStories.value = response.instagram_stories;
        }
        if (response.instagram_final) {
          instagramFinal.value = response.instagram_final;
        }
      }
    } catch (err) {
      console.error('Error fetching match state:', err);
      if (first) error.value = err.message || 'Failed to load match';
    } finally {
      isLoading.value = false;
    }
  }

  // Subscribe to Supabase Realtime
  function subscribeToRealtime() {
    // Subscribe to match changes
    matchChannel = supabase
      .channel(`match:${matchId}`)
      .on(
        'postgres_changes',
        {
          event: 'UPDATE',
          schema: 'public',
          table: 'matches',
          filter: `id=eq.${matchId}`,
        },
        payload => {
          console.log('Match update received:', payload);
          // Merge updated fields into match state
          if (matchState.value) {
            matchState.value = { ...matchState.value, ...payload.new };
          }
        }
      )
      .subscribe(status => {
        isConnected.value = status === 'SUBSCRIBED';
        console.log('Match channel status:', status);
      });

    // Subscribe to new events
    eventsChannel = supabase
      .channel(`match_events:${matchId}`)
      .on(
        'postgres_changes',
        {
          event: 'INSERT',
          schema: 'public',
          table: 'match_events',
          filter: `match_id=eq.${matchId}`,
        },
        payload => {
          console.log('New event received:', payload);
          // Check if event already exists (avoid duplicates from optimistic updates)
          const exists = events.value.some(e => e.id === payload.new.id);
          if (!exists) {
            events.value = [payload.new, ...events.value].slice(0, 100);
          }
          addPitchEvent(payload.new);
          addShootoutKick(payload.new);
        }
      )
      .on(
        'postgres_changes',
        {
          event: 'UPDATE',
          schema: 'public',
          table: 'match_events',
          filter: `match_id=eq.${matchId}`,
        },
        payload => {
          console.log('Event update received:', payload);
          // Update the event (for soft deletes)
          const index = events.value.findIndex(e => e.id === payload.new.id);
          if (index !== -1) {
            // If deleted, remove from list
            if (payload.new.is_deleted) {
              events.value = events.value.filter(e => e.id !== payload.new.id);
            } else {
              events.value[index] = payload.new;
            }
          }
          if (payload.new.is_deleted) {
            dropPitchEvent(payload.new.id);
            dropShootoutKick(payload.new.id);
          }
        }
      )
      .subscribe(status => {
        console.log('Events channel status:', status);
      });

    // Chat (SB-1329): clients cannot read chat rows, so the events channel
    // above only carries goals, cards and status changes. The backend touches
    // live_chat_signals whenever this match's chat changes; re-read it then.
    // A separate channel, so a problem here never stops the score streaming.
    chatChannel = supabase
      .channel(`live_chat_signals:${matchId}`)
      .on(
        'postgres_changes',
        {
          event: '*',
          schema: 'public',
          table: 'live_chat_signals',
          filter: `match_id=eq.${matchId}`,
        },
        () => {
          refreshChat();
        }
      )
      .subscribe(status => {
        console.log('Chat signal channel status:', status);
      });
  }

  // Re-read the newest events through the API, which applies blocks, and
  // merge them in (SB-1329).
  async function refreshChat() {
    if (chatRefreshing) {
      chatRefreshPending = true;
      return;
    }
    chatRefreshing = true;
    try {
      do {
        chatRefreshPending = false;
        const response = await authStore.apiRequest(
          `${getApiBaseUrl()}/api/matches/${matchId}/live/events?limit=${CHAT_REFRESH_LIMIT}`
        );
        if (Array.isArray(response)) {
          events.value = mergeEventWindow(
            events.value,
            response,
            CHAT_REFRESH_LIMIT
          );
        }
      } while (chatRefreshPending);
    } catch (err) {
      console.error('Error refreshing chat:', err);
    } finally {
      chatRefreshing = false;
    }
  }

  // Unsubscribe from Realtime
  function unsubscribeFromRealtime() {
    if (matchChannel) {
      supabase.removeChannel(matchChannel);
      matchChannel = null;
    }
    if (eventsChannel) {
      supabase.removeChannel(eventsChannel);
      eventsChannel = null;
    }
    if (chatChannel) {
      supabase.removeChannel(chatChannel);
      chatChannel = null;
    }
    isConnected.value = false;
  }

  // Start clock update interval
  function startClockInterval() {
    if (clockInterval) clearInterval(clockInterval);
    clockInterval = setInterval(() => {
      currentTime.value = Date.now();
    }, 1000);
  }

  // Stop clock update interval
  function stopClockInterval() {
    if (clockInterval) {
      clearInterval(clockInterval);
      clockInterval = null;
    }
  }

  // API Methods

  async function updateClock(actionOrPayload, halfDuration = null) {
    try {
      // Handle both string action and object payload
      let payload;
      if (typeof actionOrPayload === 'object') {
        payload = actionOrPayload;
      } else {
        payload = { action: actionOrPayload };
        if (halfDuration) {
          payload.half_duration = halfDuration;
        }
      }

      const response = await authStore.apiRequest(
        `${getApiBaseUrl()}/api/matches/${matchId}/live/clock`,
        {
          method: 'POST',
          body: JSON.stringify(payload),
        }
      );
      if (response) {
        matchState.value = response;
        if (Array.isArray(response.shootout_kicks)) {
          shootoutKicks.value = response.shootout_kicks;
        }
      }
      return { success: true };
    } catch (err) {
      console.error('Error updating clock:', err);
      return { success: false, error: err.message, status: err.status };
    }
  }

  // One kick of a penalty shootout (SB-2127). The response is the live state
  // with the shootout score re-derived from every kick.
  async function postPenaltyKick(teamId, scored, playerId = null) {
    try {
      const body = { team_id: teamId, scored };
      if (playerId != null) body.player_id = playerId;
      const response = await authStore.apiRequest(
        `${getApiBaseUrl()}/api/matches/${matchId}/live/penalty`,
        { method: 'POST', body: JSON.stringify(body) }
      );
      if (response) {
        const { shootout_kicks: kicks, ...state } = response;
        matchState.value = { ...matchState.value, ...state };
        if (Array.isArray(kicks)) shootoutKicks.value = kicks;
      }
      return { success: true };
    } catch (err) {
      console.error('Error posting penalty kick:', err);
      return { success: false, error: err.message, status: err.status };
    }
  }

  // Undo the last kick: delete its event; the backend re-derives the score.
  async function undoLastPenaltyKick() {
    const last = shootoutKicks.value[shootoutKicks.value.length - 1];
    if (!last) return { success: true };
    const result = await deleteEvent(last.id);
    if (result.success) await fetchMatchState();
    return result;
  }

  async function setInstagramStories(enabled) {
    try {
      const response = await authStore.apiRequest(
        `${getApiBaseUrl()}/api/matches/${matchId}/live/instagram-stories`,
        { method: 'PUT', body: JSON.stringify({ enabled }) }
      );
      if (response) instagramStories.value = response;
      return { success: true };
    } catch (err) {
      console.error('Error switching Instagram Stories:', err);
      return { success: false, error: err.message };
    }
  }

  async function reopenMatch() {
    try {
      const response = await authStore.apiRequest(
        `${getApiBaseUrl()}/api/matches/${matchId}/live/reopen`,
        { method: 'POST' }
      );
      if (response) {
        matchState.value = response;
        await fetchMatchState();
      }
      return { success: true };
    } catch (err) {
      console.error('Error reopening match:', err);
      return { success: false, error: err.message };
    }
  }

  async function postGoal(
    teamId,
    playerName,
    message = null,
    playerId = null,
    assistPlayerId = null
  ) {
    try {
      const goalData = {
        team_id: teamId,
        message,
      };

      // Prefer player_id (from roster) over player_name (legacy free-text)
      if (playerId) {
        goalData.player_id = playerId;
      } else if (playerName) {
        goalData.player_name = playerName;
      }

      // Optional by design — most goals have no assist. The API only accepts a
      // roster player, so a free-text scorer can never carry one.
      if (assistPlayerId) {
        goalData.assist_player_id = assistPlayerId;
      }

      const response = await authStore.apiRequest(
        `${getApiBaseUrl()}/api/matches/${matchId}/live/goal`,
        {
          method: 'POST',
          body: JSON.stringify(goalData),
        }
      );
      if (response) {
        matchState.value = response;
        // Refetch events to get the new goal event
        await fetchMatchState();
      }
      return { success: true };
    } catch (err) {
      console.error('Error posting goal:', err);
      return { success: false, error: err.message };
    }
  }

  async function postCard(
    teamId,
    playerId,
    cardType,
    message = null,
    playerName = null
  ) {
    try {
      const cardData = {
        team_id: teamId,
        card_type: cardType,
      };
      if (playerId != null) {
        cardData.player_id = playerId;
      }
      if (playerName) {
        cardData.player_name = playerName;
      }
      if (message) {
        cardData.message = message;
      }

      const response = await authStore.apiRequest(
        `${getApiBaseUrl()}/api/matches/${matchId}/live/card`,
        {
          method: 'POST',
          body: JSON.stringify(cardData),
        }
      );
      // Refetch events to get the new card event
      if (response) {
        await fetchMatchState();
      }
      return { success: true };
    } catch (err) {
      console.error('Error posting card:', err);
      return { success: false, error: err.message };
    }
  }

  // Keep the pitch list current between reads (SB-2119): an event recorded
  // here or arriving over Realtime joins it; a deleted one leaves it.
  const PITCH_EVENT_TYPES = [
    'substitution',
    'position_change',
    'yellow_card',
    'red_card',
  ];

  function addPitchEvent(event) {
    if (!pitchEvents.value || !event?.id) return;
    if (!PITCH_EVENT_TYPES.includes(event.event_type)) return;
    if (pitchEvents.value.some(e => e.id === event.id)) return;
    pitchEvents.value = [...pitchEvents.value, event];
  }

  // Shootout kicks arriving over Realtime (SB-2127): viewers see each kick.
  function addShootoutKick(event) {
    if (event?.event_type !== 'penalty_kick' || !event.id) return;
    if (shootoutKicks.value.some(e => e.id === event.id)) return;
    shootoutKicks.value = [...shootoutKicks.value, event];
  }

  function dropShootoutKick(eventId) {
    shootoutKicks.value = shootoutKicks.value.filter(e => e.id !== eventId);
  }

  function dropPitchEvent(eventId) {
    if (!pitchEvents.value) return;
    pitchEvents.value = pitchEvents.value.filter(e => e.id !== eventId);
  }

  // A live substitution (SB-2119). The minute comes from the match clock,
  // as for goals and cards. A sent-off player is refused with a 409 whose
  // detail says why; the caller shows it.
  async function postSubstitution(teamId, playerOutId, playerInId) {
    try {
      const response = await authStore.apiRequest(
        `${getApiBaseUrl()}/api/matches/${matchId}/live/substitution`,
        {
          method: 'POST',
          body: JSON.stringify({
            team_id: teamId,
            player_out_id: playerOutId,
            player_in_id: playerInId,
          }),
        }
      );
      recordPitchEvent(response);
      return { success: true, event: response };
    } catch (err) {
      console.error('Error posting substitution:', err);
      return { success: false, error: err.message, status: err.status };
    }
  }

  // A player changing position mid-match (SB-1351), swapping with whoever
  // is there.
  async function postPositionChange(teamId, playerId, position) {
    try {
      const response = await authStore.apiRequest(
        `${getApiBaseUrl()}/api/matches/${matchId}/live/position`,
        {
          method: 'POST',
          body: JSON.stringify({
            team_id: teamId,
            player_id: playerId,
            position,
          }),
        }
      );
      recordPitchEvent(response);
      return { success: true, event: response };
    } catch (err) {
      console.error('Error posting position change:', err);
      return { success: false, error: err.message, status: err.status };
    }
  }

  // Show a recorded sub or move at once, without waiting for Realtime.
  function recordPitchEvent(event) {
    if (!event?.id) return;
    if (!events.value.some(e => e.id === event.id)) {
      events.value = [event, ...events.value].slice(0, 100);
    }
    addPitchEvent(event);
  }

  async function postMessage(message) {
    try {
      const response = await authStore.apiRequest(
        `${getApiBaseUrl()}/api/matches/${matchId}/live/message`,
        {
          method: 'POST',
          body: JSON.stringify({ message }),
        }
      );
      // Add event to local state immediately (don't wait for Realtime)
      if (response && response.id) {
        events.value = [response, ...events.value].slice(0, 100);
      }
      return { success: true, event: response };
    } catch (err) {
      console.error('Error posting message:', err);
      return { success: false, error: err.message, status: err.status };
    }
  }

  async function deleteEvent(eventId) {
    try {
      await authStore.apiRequest(
        `${getApiBaseUrl()}/api/matches/${matchId}/live/events/${eventId}`,
        { method: 'DELETE' }
      );
      // Remove from local state immediately
      events.value = events.value.filter(e => e.id !== eventId);
      dropPitchEvent(eventId);
      return { success: true };
    } catch (err) {
      console.error('Error deleting event:', err);
      return { success: false, error: err.message };
    }
  }

  async function loadMoreEvents(beforeId) {
    try {
      const response = await authStore.apiRequest(
        `${getApiBaseUrl()}/api/matches/${matchId}/live/events?before_id=${beforeId}&limit=50`
      );
      if (response && Array.isArray(response)) {
        events.value = [...events.value, ...response];
      }
      return { success: true };
    } catch (err) {
      console.error('Error loading more events:', err);
      return { success: false, error: err.message };
    }
  }

  // Initialize on mount
  async function initialize() {
    await fetchMatchState();
    subscribeToRealtime();
    startClockInterval();
  }

  // Cleanup on unmount
  onUnmounted(() => {
    unsubscribeFromRealtime();
    stopClockInterval();
  });

  // Watch for matchId changes (if used dynamically)
  watch(
    () => matchId,
    newId => {
      if (newId) {
        unsubscribeFromRealtime();
        stopClockInterval();
        initialize();
      }
    }
  );

  // Delegate roster/lineup operations to shared composable
  const {
    homeLineup,
    awayLineup,
    lineupLoading,
    fetchTeamRosters,
    fetchLineup,
    fetchLineups,
    saveLineup,
    fetchSuspensionRisk,
  } = useMatchLineup(matchId, matchState);

  // Auto-initialize
  initialize();

  return {
    // State
    matchState,
    events,
    pitchEvents,
    shootoutKicks,
    isLoading,
    error,
    isConnected,
    instagramStories,
    instagramFinal,

    // Lineup state
    homeLineup,
    awayLineup,
    lineupLoading,

    // Computed
    elapsedSeconds,
    elapsedTimeFormatted,
    // SB-67: stoppage-time display surface.
    isInStoppage,
    stoppageElapsedSeconds,
    clockDisplayFormatted,
    matchPeriod,
    canManage,

    // Methods
    updateClock,
    reopenMatch,
    setInstagramStories,
    postGoal,
    postCard,
    postSubstitution,
    postPositionChange,
    postPenaltyKick,
    undoLastPenaltyKick,
    postMessage,
    deleteEvent,
    loadMoreEvents,
    fetchMatchState,
    fetchTeamRosters,
    refreshChat,

    // Lineup methods
    fetchLineup,
    fetchLineups,
    saveLineup,
    fetchSuspensionRisk,
  };
}
