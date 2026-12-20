<template>
  <div ref="root" class="mt-3" data-testid="post-match-section">
    <MatchChecks
      ref="checks"
      :match-id="matchId"
      fix-label="Correct match stats"
      @fix="openTeam"
    />

    <AppButton
      data-testid="post-match-toggle"
      class="w-full justify-start!"
      :aria-expanded="showSection"
      @click="toggleSection"
    >
      <span class="w-5 text-center text-base font-bold" aria-hidden="true">{{
        showSection ? '-' : '+'
      }}</span>
      Match Stats
    </AppButton>

    <div
      v-if="showSection"
      class="mt-2 rounded-lg border border-line bg-card p-3"
    >
      <EmptyState v-if="dataLoading" role="status"
        >Loading match stats...</EmptyState
      >
      <EmptyState
        v-else-if="dataLoaded && !homeRoster.length && !awayRoster.length"
        >No squad available for either team.</EmptyState
      >

      <!-- Content -->
      <template v-else-if="dataLoaded">
        <div class="mb-3 grid grid-cols-2 gap-2" role="group" aria-label="Team">
          <AppChip
            v-for="t in teams"
            :key="t.side"
            block
            :selected="activeTab === t.side"
            :data-testid="`post-match-tab-${t.side}`"
            @click="activeTab = t.side"
            ><span class="max-w-full truncate font-semibold">{{
              t.name
            }}</span></AppChip
          >
        </div>

        <template v-for="t in teams" :key="t.side">
          <TeamStatsPanel
            v-if="activeTab === t.side"
            :team-id="t.id"
            :team-name="t.name"
            :roster="t.roster"
            :events="teamEvents(t.id)"
            :player-stats="t.stats"
            :can-edit="canEditTeam(t.id)"
            :saving="saving"
            :error="error"
            @add-goal="handleAddGoal"
            @remove-goal="handleRemoveGoal"
            @add-substitution="handleAddSubstitution"
            @remove-substitution="handleRemoveSubstitution"
            @add-card="handleAddCard"
            @remove-card="handleRemoveCard"
            @save-stats="handleSaveStats"
          />
        </template>
      </template>
    </div>
  </div>
</template>

<script>
import { ref, computed, onMounted } from 'vue';
import { useRoute } from 'vue-router';
import { usePostMatchStats } from '../composables/usePostMatchStats';
import { useMatchLineup } from '../composables/useMatchLineup';
import MatchChecks from './live/MatchChecks.vue';
import TeamStatsPanel from './post-match/TeamStatsPanel.vue';
import AppButton from './ui/AppButton.vue';
import AppChip from './ui/AppChip.vue';
import EmptyState from './ui/EmptyState.vue';

export default {
  name: 'PostMatchEditor',
  components: {
    AppButton,
    AppChip,
    EmptyState,
    MatchChecks,
    TeamStatsPanel,
  },
  props: {
    matchId: { type: [Number, String], required: true },
    match: { type: Object, required: true },
    events: { type: Array, default: () => [] },
  },
  emits: ['events-changed'],
  setup(props, { emit }) {
    const showSection = ref(false);
    const activeTab = ref('home');
    const dataLoaded = ref(false);
    const dataLoading = ref(false);

    // Use lineup composable to get rosters
    const { homeRoster, awayRoster, fetchTeamRosters } = useMatchLineup(
      props.matchId,
      computed(() => props.match)
    );

    // Use post-match stats composable
    const {
      homeStats,
      awayStats,
      saving,
      error,
      canEditTeam,
      fetchAllStats,
      addGoal,
      removeGoal,
      addSubstitution,
      removeSubstitution,
      addCard,
      removeCard,
      savePlayerStats,
    } = usePostMatchStats(
      props.matchId,
      computed(() => props.match)
    );

    const teams = computed(() => [
      {
        side: 'home',
        id: props.match.home_team_id,
        name: props.match.home_team_name,
        roster: homeRoster.value,
        stats: homeStats.value,
      },
      {
        side: 'away',
        id: props.match.away_team_id,
        name: props.match.away_team_name,
        roster: awayRoster.value,
        stats: awayStats.value,
      },
    ]);

    // Filter events by team
    function teamEvents(teamId) {
      return props.events.filter(
        e =>
          e.team_id === teamId &&
          !e.is_deleted &&
          ['goal', 'substitution', 'red_card', 'yellow_card'].includes(
            e.event_type
          )
      );
    }

    // Toggle section and lazy-load data
    async function toggleSection() {
      showSection.value = !showSection.value;

      if (showSection.value && !dataLoaded.value) {
        dataLoading.value = true;
        try {
          await Promise.all([fetchTeamRosters(), fetchAllStats()]);
          dataLoaded.value = true;
        } catch (err) {
          console.error('Failed to load post-match data:', err);
        } finally {
          dataLoading.value = false;
        }
      }
    }

    // Event handlers
    // Missing players and minutes (SB-2204): re-checked after a correction.
    const root = ref(null);
    const checks = ref(null);
    const recheck = () => checks.value?.load();

    function openTeam(teamId) {
      activeTab.value = teamId === props.match.away_team_id ? 'away' : 'home';
      if (!showSection.value) toggleSection();
    }

    // The live scorer links here with #match-stats.
    const route = useRoute();
    onMounted(() => {
      if (route?.hash !== '#match-stats') return;
      if (!showSection.value) toggleSection();
      root.value?.scrollIntoView?.({ block: 'start' });
    });

    async function handleAddGoal(goalData) {
      const result = await addGoal(goalData);
      if (result.success) {
        emit('events-changed');
        await fetchAllStats();
      }
    }

    async function handleRemoveGoal(eventId) {
      const result = await removeGoal(eventId);
      if (result.success) {
        emit('events-changed');
        await fetchAllStats();
      }
    }

    async function handleAddSubstitution(subData) {
      const result = await addSubstitution(subData);
      if (result.success) {
        emit('events-changed');
      }
    }

    async function handleRemoveSubstitution(eventId) {
      const result = await removeSubstitution(eventId);
      if (result.success) {
        emit('events-changed');
      }
    }

    async function handleAddCard(cardData) {
      const result = await addCard(cardData);
      if (result.success) {
        recheck();
        emit('events-changed');
        await fetchAllStats();
      }
    }

    async function handleRemoveCard(eventId) {
      const result = await removeCard(eventId);
      if (result.success) {
        recheck();
        emit('events-changed');
        await fetchAllStats();
      }
    }

    async function handleSaveStats(teamId, entries) {
      const result = await savePlayerStats(teamId, entries);
      if (result.success) recheck();
    }

    return {
      root,
      checks,
      openTeam,
      showSection,
      activeTab,
      dataLoaded,
      dataLoading,
      homeRoster,
      awayRoster,
      teams,
      saving,
      error,
      canEditTeam,
      teamEvents,
      toggleSection,
      handleAddGoal,
      handleRemoveGoal,
      handleAddSubstitution,
      handleRemoveSubstitution,
      handleAddCard,
      handleRemoveCard,
      handleSaveStats,
    };
  },
};
</script>
