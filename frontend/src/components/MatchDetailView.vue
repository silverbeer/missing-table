<template>
  <div class="match-detail-view p-3 sm:p-5">
    <!-- Top bar: back on the left, the actions on the right (SB-1906). The
         right padding keeps them clear of the modal's pinned close button
         until the card is narrower than the window. -->
    <div class="flex flex-wrap items-center gap-2 mb-3 pr-11 xl:pr-0">
      <button
        @click="$emit('back')"
        data-testid="back-button"
        class="inline-flex items-center gap-1.5 min-h-[44px] px-2 -ml-2 text-fg-muted hover:text-fg font-semibold text-sm rounded-lg hover:bg-surface-alt transition-colors"
      >
        <svg
          xmlns="http://www.w3.org/2000/svg"
          fill="none"
          viewBox="0 0 24 24"
          stroke="currentColor"
          class="w-4 h-4"
          aria-hidden="true"
        >
          <path
            stroke-linecap="round"
            stroke-linejoin="round"
            stroke-width="2"
            d="M15 19l-7-7 7-7"
          />
        </svg>
        <span>{{ backLabel }}</span>
      </button>

      <div v-if="match" class="ml-auto flex items-center gap-2">
        <!-- SB-1800: tournament matches only, and not for someone who can
             already score this match. Outside the capture area so it never
             lands in a shared image. -->
        <LiveScoringHint v-if="isTournament && !canManageLineup" />
        <!-- SB-32: Instagram share. -->
        <AppButton
          v-if="canShareMatchPhoto"
          data-testid="ig-share-button"
          @click="openIgShare"
        >
          <svg
            xmlns="http://www.w3.org/2000/svg"
            fill="none"
            viewBox="0 0 24 24"
            stroke="currentColor"
            class="w-4 h-4"
            aria-hidden="true"
          >
            <rect
              x="3"
              y="3"
              width="18"
              height="18"
              rx="5"
              stroke-width="2"
              stroke-linecap="round"
              stroke-linejoin="round"
            />
            <circle
              cx="12"
              cy="12"
              r="4"
              stroke-width="2"
              stroke-linecap="round"
              stroke-linejoin="round"
            />
            <circle cx="17.5" cy="6.5" r="1" fill="currentColor" />
          </svg>
          <span>Instagram</span>
        </AppButton>
        <AppButton
          :variant="SHARE[shareStatus]?.variant ?? 'secondary'"
          :disabled="shareStatus === 'copying'"
          data-testid="share-button"
          aria-live="polite"
          @click="shareScoreboard"
        >
          <svg
            xmlns="http://www.w3.org/2000/svg"
            fill="none"
            viewBox="0 0 24 24"
            stroke="currentColor"
            :class="['w-4 h-4', shareStatus === 'copying' && 'animate-pulse']"
            aria-hidden="true"
          >
            <path
              stroke-linecap="round"
              stroke-linejoin="round"
              stroke-width="2"
              :d="SHARE[shareStatus]?.icon ?? COPY_ICON"
            />
          </svg>
          <span>{{ SHARE[shareStatus]?.label ?? 'Copy Scoreboard' }}</span>
        </AppButton>
      </div>
    </div>

    <EmptyState v-if="loading" role="status" data-testid="loading-state"
      >Loading match details...</EmptyState
    >
    <EmptyState v-else-if="error" role="alert" data-testid="error-state">
      <span data-testid="error-message">{{ error }}</span>
      <template #actions>
        <AppButton data-testid="retry-button" @click="fetchMatch"
          >Try Again</AppButton
        >
      </template>
    </EmptyState>

    <!-- Match content -->
    <div v-else-if="match" data-testid="match-content">
      <!-- What Copy Scoreboard captures (SB-2109): the hero and the body
           below it (the open preview tab, without its tab bar). -->
      <div ref="scoreboardRef" data-testid="scoreboard-capture">
        <MatchHero :match="match" :events="events" data-testid="scoreboard" />

        <!-- Body: Match of the Week, then the preview across the full width.
           Starting lineups are one of its tabs (SB-1915). -->
        <div v-if="hasMain" class="mt-4 sm:mt-6 flex flex-col gap-4">
          <!-- Match of the Week (SB-1577) -->
          <section
            v-if="isMotw && (motwBlurb || motwHasReasons)"
            class="rounded-xl border border-accent-300 dark:border-accent-700 bg-accent-50 dark:bg-accent-900/40 px-4 py-3 flex flex-col gap-2"
            data-testid="motw-detail"
          >
            <span
              class="text-xs font-bold uppercase tracking-wider text-accent-700 dark:text-accent-300"
            >
              <span aria-hidden="true">◆</span> Match of the Week
            </span>
            <p
              v-if="motwBlurb"
              class="m-0 text-sm text-fg"
              data-testid="motw-detail-blurb"
            >
              {{ motwBlurb }}
            </p>
            <MotwReasons :reasons="motwReasons" />
          </section>
          <!-- Match Preview (scheduled/tbd matches only) -->
          <div v-if="isUpcoming" data-testid="match-preview-section">
            <MatchPreview
              :homeTeamId="match.home_team_id"
              :homeTeamName="match.home_team_name"
              :awayTeamId="match.away_team_id"
              :awayTeamName="match.away_team_name"
              :seasonId="match.season_id"
              :ageGroupId="match.age_group_id"
              :matchTypeId="match.match_type_id"
              :matchId="match.id"
              :tournamentId="match.tournament_id ?? null"
              :lineup-tab="showLineupTab"
            >
              <template #lineup>
                <MatchLineups
                  :teams="lineupTeams"
                  :loading="lineupDataLoading"
                  :needs-squad="needsSquad"
                  :saving="savingLineup"
                  :sport-type="sportType"
                  @save="handleSaveLineup"
                />
              </template>
            </MatchPreview>
          </div>
        </div>
      </div>
      <!-- End capture area -->

      <!-- Post-Match Stats Editor (completed matches, authorized users only) -->
      <PostMatchEditor
        v-if="canManageLineup && match.match_status === 'completed'"
        :match-id="matchId"
        :match="match"
        :events="events"
        @events-changed="fetchMatch"
      />

      <!-- Screen reader description -->
      <span class="sr-only">
        {{ match.home_team_name }} {{ match.home_score ?? 'no score' }} versus
        {{ match.away_team_name }} {{ match.away_score ?? 'no score' }}. Match
        status: {{ match.match_status || 'scheduled' }}.
        {{ match.match_type_name }} match on {{ formatDate(match.match_date) }}.
      </span>

      <!-- SB-32: Instagram share modal -->
      <IgShareModal
        :open="igShareOpen"
        :match="match"
        :events="events"
        :can-persist-photo="canPersistMatchPhoto"
        :viewer-team-id="viewerTeamId"
        :viewer-club-id="viewerClubId"
        :is-motw="isMotw"
        :blurb="motwBlurb"
        :week-number="motwWeekNumber"
        @close="closeIgShare"
        @photo-uploaded="onPhotoUploaded"
      />
    </div>
  </div>
</template>

<script>
import { ref, computed, onMounted, onUnmounted, watch } from 'vue';
import { subscribeToMatch } from '@/composables/useMatchRealtime';
import { useAuthStore } from '@/stores/auth';
import { getApiBaseUrl } from '../config/api';
import { useCopyScoreboard } from '../composables/useCopyScoreboard';
import { useMatchLineup } from '../composables/useMatchLineup';
import { tell } from '../composables/useMessages';
import { longMatchDate } from '../utils/matchHero';
import PostMatchEditor from './PostMatchEditor.vue';
import MatchPreview from './MatchPreview.vue';
import IgShareModal from './IgShareModal.vue';
import MotwReasons from './MotwReasons.vue';
import { hasReasons } from '../utils/featuredReasons';
import LiveScoringHint from './match/LiveScoringHint.vue';
import MatchHero from './match/MatchHero.vue';
import MatchLineups from './match/MatchLineups.vue';
import AppButton from './ui/AppButton.vue';
import EmptyState from './ui/EmptyState.vue';

const COPY_ICON =
  'M8 16H6a2 2 0 01-2-2V6a2 2 0 012-2h8a2 2 0 012 2v2m-6 12h8a2 2 0 002-2v-8a2 2 0 00-2-2h-8a2 2 0 00-2 2v8a2 2 0 002 2z';
// What the copy button says once pressed.
const SHARE = {
  copying: { label: 'Copying...' },
  success: { label: 'Copied!', variant: 'primary', icon: 'M5 13l4 4L19 7' },
  error: { label: 'Failed', variant: 'danger', icon: 'M6 18L18 6M6 6l12 12' },
};

export default {
  name: 'MatchDetailView',
  components: {
    AppButton,
    EmptyState,
    IgShareModal,
    LiveScoringHint,
    MatchHero,
    MatchLineups,
    MatchPreview,
    MotwReasons,
    PostMatchEditor,
  },
  props: {
    matchId: {
      type: [Number, String],
      required: true,
    },
    // Where "back" actually goes. This view is reached inline from the Matches
    // tab and as a modal from Tournaments, so a hardcoded "Back to Matches"
    // was wrong in the second case (SB-890).
    backLabel: {
      type: String,
      default: 'Back to Matches',
    },
    // Opened from the Match of the Week hero's share button (SB-1010): the
    // person already said what they wanted, so don't make them find the
    // button again. Only honoured once the match has actually loaded — the
    // modal takes the match as a required prop.
    autoOpenShare: {
      type: Boolean,
      default: false,
    },
    // SB-1010: passed down so the share modal can offer — and open on — the
    // Match of the Week card. Only the caller knows this, since the match
    // itself carries no MOTW flag.
    isMotw: {
      type: Boolean,
      default: false,
    },
    motwBlurb: {
      type: String,
      default: null,
    },
    // [{text, kind}] or null (SB-1577).
    motwReasons: {
      type: Array,
      default: null,
    },
    motwWeekNumber: {
      type: Number,
      default: null,
    },
  },
  emits: ['back'],
  setup(props) {
    const authStore = useAuthStore();
    const loading = ref(true);
    const error = ref(null);
    const match = ref(null);
    const events = ref([]);
    const scoreboardRef = ref(null);
    const { shareStatus, shareScoreboard } = useCopyScoreboard(scoreboardRef);
    const igShareOpen = ref(false);

    // Countdown timer for upcoming matches
    // Only these statuses can carry a real scoreline. A `scheduled` match with
    // stored zeros is not a 0-0 draw (SB-886), so the centre slot must not
    // treat it as a result.
    const isTournament = computed(
      () => match.value?.match_type_name === 'Tournament'
    );
    const isUpcoming = computed(
      () =>
        match.value?.match_status === 'scheduled' ||
        match.value?.match_status === 'tbd'
    );

    // Determine sport type from match data
    const sportType = computed(() => {
      return (
        match.value?.sport_type ||
        match.value?.division?.leagues?.sport_type ||
        'soccer'
      );
    });

    // Filter goals by team
    const fetchEvents = async () => {
      try {
        const data = await authStore.apiRequest(
          `${getApiBaseUrl()}/api/matches/${props.matchId}/live/events`
        );
        events.value = data || [];
      } catch (err) {
        // Events might not exist for older matches, that's ok
        console.log('No events found for match:', err.message);
        events.value = [];
      }
    };

    // Fetch match details
    const fetchMatch = async () => {
      loading.value = true;
      error.value = null;

      try {
        const data = await authStore.apiRequest(
          `${getApiBaseUrl()}/api/matches/${props.matchId}`
        );
        match.value = data;
        // Also fetch events for completed/live matches
        if (data.match_status === 'completed' || data.match_status === 'live') {
          await fetchEvents();
        }
      } catch (err) {
        console.error('Error fetching match:', err);
        if (err.message?.includes('401') || err.message?.includes('403')) {
          error.value = 'You must be logged in to view match details';
        } else if (err.message?.includes('404')) {
          error.value = 'Match not found';
        } else {
          error.value = 'Failed to load match details';
        }
      } finally {
        loading.value = false;
      }
    };

    // Watch for matchId changes
    watch(
      () => props.matchId,
      () => {
        fetchMatch();
      }
    );

    // Start/stop countdown timer as match loads
    let matchRealtimeHandle = null;

    function ensureMatchRealtime(matchId) {
      if (matchRealtimeHandle) {
        matchRealtimeHandle.unsubscribe();
        matchRealtimeHandle = null;
      }
      if (matchId == null) return;
      matchRealtimeHandle = subscribeToMatch(matchId, () => {
        // Re-fetch on any change so joined data (teams, club, events) stays
        // consistent. Cheap because /api/matches/{id} is keyed and tiny.
        fetchMatch();
      });
    }

    watch(
      () => props.matchId,
      newId => ensureMatchRealtime(newId),
      { immediate: false }
    );

    onMounted(async () => {
      await fetchMatch();
      if (props.autoOpenShare && match.value) {
        igShareOpen.value = true;
      }
      ensureMatchRealtime(props.matchId);
    });

    onUnmounted(() => {
      if (matchRealtimeHandle) {
        matchRealtimeHandle.unsubscribe();
        matchRealtimeHandle = null;
      }
    });

    // Share scoreboard as image to clipboard
    const {
      homeRoster,
      awayRoster,
      homeLineup,
      awayLineup,
      fetchTeamRosters,
      fetchLineups,
      saveLineup,
    } = useMatchLineup(props.matchId, match);

    // Permission: may the viewer set this team's lineup? The same rule as the
    // backend (SB-1915): admins any team, a team manager their own team, a
    // club manager their club's teams.
    const canEditLineupFor = teamId => {
      const m = match.value;
      if (!m || teamId == null) return false;
      if (!authStore.isAuthenticated.value) return false;
      if (authStore.isAdmin.value) return true;
      if (authStore.isTeamManager.value) {
        return authStore.userTeamId.value === teamId;
      }
      if (authStore.isClubManager.value) {
        const clubId = authStore.userClubId?.value;
        const teamClub =
          teamId === m.home_team_id
            ? m.home_team_club?.id
            : teamId === m.away_team_id
              ? m.away_team_club?.id
              : null;
        return clubId != null && teamClub === clubId;
      }
      return false;
    };

    // Can the viewer manage this match at all: either team's lineup.
    const canManageLineup = computed(
      () =>
        canEditLineupFor(match.value?.home_team_id) ||
        canEditLineupFor(match.value?.away_team_id)
    );

    // SB-659: Sharing and persisting are different permissions, and this
    // used to conflate them.
    //
    // Generating the card is read-only — IgShareModal renders from a local
    // object URL and rasterises in the browser, so it is just a picture of
    // data the viewer can already see. Anyone signed in may do it, players
    // very much included: they are the people most likely to post about
    // their own match, and a shared card is MT's best route to recruiting
    // the next team manager. Gating that on edit rights worked against the
    // whole point of the feature.
    //
    // Writing the photo onto the match (POST /api/matches/{id}/photo) is a
    // different matter — it persists to R2, everyone sees it afterwards,
    // and these are photos of minors. That stays with the managers, via
    // canPersistMatchPhoto below.
    //
    // Sharing is scoped by affiliation rather than by role: you may make a
    // card for a match your own club or team is playing in, whatever your
    // role — fan, player, manager alike. Admins get everything. A neutral
    // signed-in user gets nothing, because a card for two clubs a person
    // has no connection to is not the sharing this feature is for.
    const isAffiliatedWithMatch = computed(() => {
      if (!match.value) return false;
      const teamId = authStore.userTeamId.value;
      if (
        teamId &&
        (teamId === match.value.home_team_id ||
          teamId === match.value.away_team_id)
      ) {
        return true;
      }
      // Club affiliation covers club managers and club fans, and also team
      // people whose club_id the store derives from their current teams.
      const clubId = authStore.userClubId.value;
      if (!clubId) return false;
      return (
        clubId === match.value.home_team_club?.id ||
        clubId === match.value.away_team_club?.id
      );
    });

    const canShareMatchPhoto = computed(
      () =>
        !!match.value &&
        authStore.isAuthenticated.value &&
        (authStore.isAdmin.value || isAffiliatedWithMatch.value)
    );
    const canPersistMatchPhoto = canManageLineup;

    // The club the viewer belongs to, when it is one of the two playing.
    // Lets a club fan with no team_id still get their own club's colors.
    const viewerClubId = computed(() => {
      const clubId = authStore.userClubId.value;
      if (!clubId || !match.value) return null;
      return clubId === match.value.home_team_club?.id ||
        clubId === match.value.away_team_club?.id
        ? clubId
        : null;
    });

    // Which of the two teams, if either, the viewer belongs to. Drives the
    // default accent color: a player or manager posting about their own
    // match wants their own club's colors without having to ask for them.
    // Null for admins and neutrals, who fall back to automatic resolution.
    const viewerTeamId = computed(() => {
      const teamId = authStore.userTeamId.value;
      if (!teamId || !match.value) return null;
      return teamId === match.value.home_team_id ||
        teamId === match.value.away_team_id
        ? teamId
        : null;
    });

    const openIgShare = () => {
      igShareOpen.value = true;
    };
    const closeIgShare = () => {
      igShareOpen.value = false;
    };
    const onPhotoUploaded = uploaded => {
      // Mirror the persisted photo back onto the local match so subsequent
      // refreshes show it without a refetch.
      if (match.value && uploaded?.photo_key) {
        match.value = {
          ...match.value,
          photo_url: uploaded.photo_url,
          photo_key: uploaded.photo_key,
        };
      }
    };

    // Lineup state (SB-1915). Lineups load for everyone signed in on an
    // upcoming match, since a fan sees the tab once one is set; rosters load
    // only for the people who can edit.
    const rostersLoaded = ref(false);
    const lineupsLoaded = ref(false);
    const lineupDataLoading = ref(false);
    const savingLineup = ref(false);

    const loadLineupData = async () => {
      if (!match.value || !isUpcoming.value) return;
      if (!authStore.isAuthenticated.value || lineupDataLoading.value) return;
      const wantLineups = !lineupsLoaded.value;
      const wantRosters = canManageLineup.value && !rostersLoaded.value;
      if (!wantLineups && !wantRosters) return;
      lineupDataLoading.value = true;
      try {
        await Promise.all([
          wantLineups ? fetchLineups() : null,
          wantRosters ? fetchTeamRosters() : null,
        ]);
        if (wantLineups) lineupsLoaded.value = true;
        if (wantRosters) rostersLoaded.value = true;
      } catch (err) {
        console.error('Failed to load lineups and rosters:', err);
      } finally {
        lineupDataLoading.value = false;
      }
    };
    watch(
      () => [match.value?.id, canManageLineup.value, isUpcoming.value],
      loadLineupData
    );

    const lineupHasPlayers = lineup => (lineup?.positions?.length || 0) > 0;
    const lineupSet = computed(
      () =>
        lineupHasPlayers(homeLineup.value) || lineupHasPlayers(awayLineup.value)
    );
    // Managers always see the tab, to set it; everyone else once it is set.
    const showLineupTab = computed(
      () => isUpcoming.value && (canManageLineup.value || lineupSet.value)
    );

    // Handle lineup save from LineupManager component
    const needsSquad = computed(
      () =>
        canManageLineup.value &&
        rostersLoaded.value &&
        !homeRoster.value.length &&
        !awayRoster.value.length &&
        !lineupSet.value
    );

    const handleSaveLineup = async (teamId, lineupData) => {
      savingLineup.value = true;
      try {
        const result = await saveLineup(
          teamId,
          lineupData.formation_name,
          lineupData.positions
        );
        if (!result.success) throw new Error(result.error);
        tell('Lineup saved.');
      } catch (err) {
        console.error('Error saving lineup:', err);
        tell('Could not save the lineup. Please try again.', 'danger');
      } finally {
        savingLineup.value = false;
      }
    };

    const motwHasReasons = computed(() => hasReasons(props.motwReasons));

    // Body (SB-1906): the preview and the Match of the Week note.
    const hasMain = computed(
      () =>
        isUpcoming.value ||
        Boolean(props.isMotw && (props.motwBlurb || motwHasReasons.value))
    );

    // The two teams in the Lineups tab: who may edit, and what is set.
    const lineupTeams = computed(() => {
      const m = match.value;
      if (!m) return [];
      return [
        {
          side: 'home',
          id: m.home_team_id,
          name: m.home_team_name,
          roster: homeRoster.value,
          lineup: homeLineup.value,
          canEdit: canEditLineupFor(m.home_team_id),
        },
        {
          side: 'away',
          id: m.away_team_id,
          name: m.away_team_name,
          roster: awayRoster.value,
          lineup: awayLineup.value,
          canEdit: canEditLineupFor(m.away_team_id),
        },
      ];
    });

    return {
      SHARE,
      COPY_ICON,
      motwHasReasons,
      isUpcoming,
      hasMain,
      lineupTeams,
      showLineupTab,
      needsSquad,
      loading,
      error,
      match,
      events,
      isTournament,
      sportType,
      formatDate: longMatchDate,
      fetchMatch,
      scoreboardRef,
      shareStatus,
      shareScoreboard,
      igShareOpen,
      canShareMatchPhoto,
      canPersistMatchPhoto,
      viewerTeamId,
      viewerClubId,
      openIgShare,
      closeIgShare,
      onPhotoUploaded,
      canManageLineup,
      lineupDataLoading,
      savingLineup,
      handleSaveLineup,
    };
  },
};
</script>
