<template>
  <div class="space-y-3 border-b border-line p-3 sm:px-4">
    <LiveLineup
      :match-state="matchState"
      :teams="teams"
      :loading="loading"
      :load-error="loadError"
      :sport-type="sportType"
      :save-lineup="saveLineup"
      :fetch-suspension-risk="fetchSuspensionRisk"
      @load="load"
    />

    <ClockControls
      :match-state="matchState"
      :match-period="matchPeriod"
      @clock="emit('update-clock', $event)"
      @end="dialog = 'end'"
      @reopen="emit('reopen-match')"
    />

    <!-- Who is missing from the stats (SB-2204) -->
    <MatchChecks
      v-if="matchPeriod === 'Full Time' && matchState.match_id"
      :match-id="matchState.match_id"
      fix-label="Correct match stats"
      @fix="emit('open-stats')"
    />

    <!-- Goals and cards while the clock runs; Subs and Switch at half-time too
         (SB-2119, SB-2208) -->
    <div v-if="playing || matchPeriod === 'Halftime'" class="flex gap-2">
      <template v-if="playing">
        <LiveButton
          variant="primary"
          data-testid="add-goal"
          @click="openDialog('goal')"
          >+ Goal</LiveButton
        >
        <LiveButton data-testid="add-card" @click="openDialog('card')"
          >+ Card</LiveButton
        >
      </template>
      <LiveButton data-testid="open-subs" @click="openSubs('subs')"
        >Subs</LiveButton
      >
      <LiveButton
        title="Two players switch positions; nobody goes off"
        data-testid="open-switch"
        @click="openSubs('switch')"
        >Switch</LiveButton
      >
    </div>

    <!-- Penalty shootout (SB-2127) -->
    <ShootoutPanel
      v-if="matchPeriod === 'Penalties' && postPenaltyKick"
      :match-state="matchState"
      :kicks="shootoutKicks"
      :home-roster="teams[0].roster"
      :away-roster="teams[1].roster"
      :post-penalty-kick="postPenaltyKick"
      :undo-last-penalty-kick="undoLastPenaltyKick"
      @end-match="dialog = 'end'"
      @cancel-shootout="emit('update-clock', 'cancel_shootout')"
    />

    <!-- Off for good: the team plays short (SB-2118). -->
    <p
      v-if="sentOff.length"
      class="text-sm font-semibold text-danger"
      data-testid="sent-off"
    >
      🟥 Sent off: {{ sentOff.join(', ') }}
    </p>

    <SubsPanel
      v-if="dialog === 'subs' || dialog === 'switch'"
      :mode="dialog"
      :teams="teams"
      :loading="loading"
      :load-error="loadError"
      :post-substitution="postSubstitution"
      :post-position-change="postPositionChange"
      @close="dialog = null"
      @done="dialog = null"
    />
    <GoalDialog
      v-if="dialog === 'goal'"
      :teams="teams"
      :loading="rostersLoading"
      @close="dialog = null"
      @submit="send('post-goal', $event)"
    />
    <CardDialog
      v-if="dialog === 'card'"
      :teams="teams"
      :events="events"
      :loading="rostersLoading"
      @close="dialog = null"
      @submit="send('post-card', $event)"
    />
    <EndMatchDialog
      v-if="dialog === 'end'"
      v-model:best-of="bestOf"
      :match-state="matchState"
      :match-period="matchPeriod"
      @close="dialog = null"
      @end="send('update-clock', 'end_match')"
      @pens="
        send('update-clock', { action: 'start_shootout', best_of: bestOf })
      "
    />
  </div>
</template>

<script setup>
import { computed, ref, watch } from 'vue';
import { useLiveSquads } from '@/composables/useLiveSquads';
import { sentOffNames } from '@/utils/sendingOff';
import CardDialog from './CardDialog.vue';
import ClockControls from './ClockControls.vue';
import EndMatchDialog from './EndMatchDialog.vue';
import GoalDialog from './GoalDialog.vue';
import LiveButton from './LiveButton.vue';
import LiveLineup from './LiveLineup.vue';
import MatchChecks from './MatchChecks.vue';
import ShootoutPanel from './ShootoutPanel.vue';
import SubsPanel from './SubsPanel.vue';

/**
 * Everything the scorer of a live match can press (split up in SB-2256). It
 * decides what is offered when; each dialog works out what to send, and the
 * parent sends it.
 */
const props = defineProps({
  matchState: { type: Object, required: true },
  matchPeriod: { type: String, required: true },
  fetchRosters: { type: Function, default: null },
  fetchLineups: { type: Function, default: null },
  saveLineup: { type: Function, default: null },
  homeLineup: { type: Object, default: null },
  awayLineup: { type: Object, default: null },
  sportType: { type: String, default: 'soccer' },
  // The match timeline: who has been sent off (SB-2118).
  events: { type: Array, default: () => [] },
  // (teamId) => {previous_match, players} | null (SB-2116).
  fetchSuspensionRisk: { type: Function, default: null },
  // Every sub, position change and card, oldest first; null when the backend
  // sent none and `events` stands in (SB-2119).
  pitchEvents: { type: Array, default: null },
  // (teamId, playerOutId, playerInId) => {success, error} (SB-2119).
  postSubstitution: { type: Function, default: null },
  // (teamId, playerId, position) => {success, error} (SB-2119).
  postPositionChange: { type: Function, default: null },
  // Every penalty shootout kick, oldest first (SB-2127).
  shootoutKicks: { type: Array, default: () => [] },
  // (teamId, scored, playerId) => {success, error} (SB-2127).
  postPenaltyKick: { type: Function, default: null },
  // () => {success, error} (SB-2127).
  undoLastPenaltyKick: { type: Function, default: null },
});
const emit = defineEmits([
  'update-clock',
  'post-goal',
  'post-card',
  'reopen-match',
  'open-stats',
]);

const { teams, rostersLoading, loading, loadError, load, loadQuietly } =
  useLiveSquads(props);

const sentOff = computed(() => sentOffNames(props.events));
const playing = computed(() =>
  ['1st Half', '2nd Half'].includes(props.matchPeriod)
);

// 'goal', 'card', 'subs', 'switch' or 'end', while that dialog is open.
const dialog = ref(null);
const bestOf = ref(5);

const openDialog = which => {
  dialog.value = which;
  loadQuietly();
};
const openSubs = mode => {
  dialog.value = mode;
  load();
};
const send = (event, payload) => {
  dialog.value = null;
  emit(event, payload);
};

// The kicker list needs the squads.
watch(
  () => props.matchPeriod,
  period => period === 'Penalties' && loadQuietly(),
  { immediate: true }
);
</script>
