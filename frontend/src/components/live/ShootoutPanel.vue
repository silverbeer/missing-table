<template>
  <!-- The scorer's penalty shootout controls (SB-2127). One tap per kick;
       the kicker is optional, because at the pitch nobody may know. -->
  <div class="shootout-panel" data-testid="shootout-panel">
    <div
      v-for="side in sides"
      :key="side.key"
      class="side"
      :data-testid="`shootout-side-${side.key}`"
    >
      <div class="side-head">
        <span class="side-name">{{ side.name }}</span>
      </div>
      <select
        v-if="side.roster.length"
        v-model="kicker[side.key]"
        class="kicker-select"
        :aria-label="`${side.name} kicker`"
        :data-testid="`shootout-kicker-${side.key}`"
      >
        <option :value="null">Kicker (optional)</option>
        <option v-for="p in side.roster" :key="p.id" :value="p.id">
          {{ playerLabel(p) }}
        </option>
      </select>
      <div class="kick-buttons">
        <button
          type="button"
          class="kick-button scored"
          :disabled="busy"
          :data-testid="`shootout-scored-${side.key}`"
          @click="record(side, true)"
        >
          ✓ Scored
        </button>
        <button
          type="button"
          class="kick-button missed"
          :disabled="busy"
          :data-testid="`shootout-missed-${side.key}`"
          @click="record(side, false)"
        >
          ✕ Missed
        </button>
      </div>
    </div>

    <p v-if="errorMessage" class="shootout-error" role="alert">
      {{ errorMessage }}
    </p>

    <div class="shootout-actions">
      <button
        v-if="kickCount"
        type="button"
        class="action-button undo"
        :disabled="busy"
        data-testid="shootout-undo"
        @click="undo"
      >
        Undo last kick
      </button>
      <button
        v-else
        type="button"
        class="action-button undo"
        :disabled="busy"
        data-testid="shootout-cancel"
        @click="$emit('cancel-shootout')"
      >
        Back to full time
      </button>
      <button
        type="button"
        class="action-button end"
        :disabled="busy || !leaderName"
        data-testid="shootout-end"
        :title="leaderName ? '' : 'The shootout is not decided yet'"
        @click="$emit('end-match')"
      >
        {{
          leaderName
            ? `End match — ${leaderName} win`
            : 'Not decided — keep going'
        }}
      </button>
    </div>
  </div>
</template>

<script setup>
import { computed, ref } from 'vue';
import { shootoutRows, shootoutWinner } from '../../utils/shootout';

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

function playerLabel(p) {
  const name = p.display_name;
  if (!name || name === `#${p.jersey_number}`) return `#${p.jersey_number}`;
  return `#${p.jersey_number} ${name}`;
}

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

<style scoped>
.shootout-panel {
  display: flex;
  flex-direction: column;
  gap: 12px;
  margin-top: 12px;
}

.side {
  padding: 10px;
  background: #2a2a55;
  border-radius: 8px;
}

.side-head {
  margin-bottom: 8px;
  font-weight: 600;
  color: #fff;
}

.kicker-select {
  width: 100%;
  min-height: 40px;
  margin-bottom: 8px;
  padding: 6px 8px;
  border-radius: 6px;
  border: 1px solid #444;
  background: #1e1e3f;
  color: #fff;
  font-size: 15px;
}

.kick-buttons,
.shootout-actions {
  display: flex;
  gap: 10px;
}

.kick-button,
.action-button {
  flex: 1;
  min-height: 48px;
  border: none;
  border-radius: 8px;
  font-size: 16px;
  font-weight: 600;
  cursor: pointer;
}

.kick-button.scored {
  background: #22c55e;
  color: #052e16;
}

.kick-button.missed {
  background: #ef4444;
  color: #fff;
}

.action-button.undo {
  background: #44446a;
  color: #fff;
}

.action-button.end {
  background: #d32f2f;
  color: #fff;
}

.action-button.end:disabled {
  background: #555;
  color: #bbb;
}

button:disabled {
  opacity: 0.7;
  cursor: not-allowed;
}

.shootout-error {
  margin: 0;
  color: #fca5a5;
  font-size: 14px;
  text-align: center;
}
</style>
