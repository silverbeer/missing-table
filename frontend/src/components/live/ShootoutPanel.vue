<template>
  <!-- The scorer's penalty shootout controls (SB-2127). One tap per kick;
       the kicker is optional, because at the pitch nobody may know. -->
  <div class="space-y-3" data-testid="shootout-panel">
    <AppCard
      v-for="side in sides"
      :key="side.key"
      class="space-y-2"
      :data-testid="`shootout-side-${side.key}`"
    >
      <h4 class="font-semibold">{{ side.name }}</h4>
      <AppSelect
        v-if="side.roster.length"
        v-model="kicker[side.key]"
        class="w-full"
        :aria-label="`${side.name} kicker`"
        :data-testid="`shootout-kicker-${side.key}`"
      >
        <option :value="null">Kicker (optional)</option>
        <option v-for="p in side.roster" :key="p.id" :value="p.id">
          {{ playerLabel(p) }}
        </option>
      </AppSelect>
      <div class="flex gap-2">
        <LiveButton
          :disabled="busy"
          :data-testid="`shootout-scored-${side.key}`"
          @click="record(side, true)"
          ><span class="text-success">✓</span> Scored</LiveButton
        >
        <LiveButton
          :disabled="busy"
          :data-testid="`shootout-missed-${side.key}`"
          @click="record(side, false)"
          ><span class="text-danger">✕</span> Missed</LiveButton
        >
      </div>
    </AppCard>

    <AppNotice v-if="errorMessage">{{ errorMessage }}</AppNotice>

    <div class="flex gap-2">
      <LiveButton
        v-if="kickCount"
        :disabled="busy"
        data-testid="shootout-undo"
        @click="undo"
        >Undo last kick</LiveButton
      >
      <LiveButton
        v-else
        :disabled="busy"
        data-testid="shootout-cancel"
        @click="$emit('cancel-shootout')"
        >Back to full-time</LiveButton
      >
      <LiveButton
        variant="primary"
        :disabled="busy || !leaderName"
        data-testid="shootout-end"
        :title="leaderName ? '' : 'The shootout is not decided yet'"
        @click="$emit('end-match')"
        >{{
          leaderName
            ? `End match — ${leaderName} win`
            : 'Not decided — keep going'
        }}</LiveButton
      >
    </div>
  </div>
</template>

<script setup>
import { computed, ref } from 'vue';
import AppCard from '@/components/ui/AppCard.vue';
import AppNotice from '@/components/ui/AppNotice.vue';
import AppSelect from '@/components/ui/AppSelect.vue';
import { playerLabel } from '@/utils/playerLabel';
import { shootoutRows, shootoutWinner } from '@/utils/shootout';
import LiveButton from './LiveButton.vue';

const props = defineProps({
  matchState: { type: Object, required: true },
  kicks: { type: Array, default: () => [] },
  homeRoster: { type: Array, default: () => [] },
  awayRoster: { type: Array, default: () => [] },
  // (teamId, scored, playerId) => {success, error}
  postPenaltyKick: { type: Function, required: true },
  // () => {success, error}
  undoLastPenaltyKick: { type: Function, required: true },
});

defineEmits(['end-match', 'cancel-shootout']);

const busy = ref(false);
const errorMessage = ref('');
const kicker = ref({ home: null, away: null });

const sides = computed(() => [
  {
    key: 'home',
    teamId: props.matchState.home_team_id,
    name: props.matchState.home_team_name,
    roster: props.homeRoster,
  },
  {
    key: 'away',
    teamId: props.matchState.away_team_id,
    name: props.matchState.away_team_name,
    roster: props.awayRoster,
  },
]);

const rows = computed(() =>
  shootoutRows(
    props.kicks,
    props.matchState.home_team_id,
    props.matchState.away_team_id
  )
);
const kickCount = computed(
  () => rows.value.home.length + rows.value.away.length
);
const leaderName = computed(() => {
  const leader = shootoutWinner(rows.value, props.matchState.shootout_best_of);
  if (!leader) return null;
  return leader === 'home'
    ? props.matchState.home_team_name
    : props.matchState.away_team_name;
});

async function record(side, scored) {
  busy.value = true;
  errorMessage.value = '';
  try {
    const result = await props.postPenaltyKick(
      side.teamId,
      scored,
      kicker.value[side.key]
    );
    if (result?.success) {
      kicker.value = { ...kicker.value, [side.key]: null };
    } else {
      errorMessage.value = result?.error || 'Could not record the kick';
    }
  } finally {
    busy.value = false;
  }
}

async function undo() {
  busy.value = true;
  errorMessage.value = '';
  try {
    const result = await props.undoLastPenaltyKick();
    if (!result?.success) {
      errorMessage.value = result?.error || 'Could not undo the kick';
    }
  } finally {
    busy.value = false;
  }
}
</script>
