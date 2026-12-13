<template>
  <!-- Penalty shootout, kick by kick (SB-2127). Everyone watching sees it. -->
  <section class="shootout-tally" data-testid="shootout-tally">
    <h3 class="tally-title">
      <span>
        Penalties
        <span class="tally-format" data-testid="shootout-format">
          &middot; {{ suddenDeath ? 'Sudden death' : `Best of ${bestOf}` }}
        </span>
      </span>
      <span class="tally-score" data-testid="shootout-score">
        {{ score.home }}&ndash;{{ score.away }}
      </span>
    </h3>
    <div
      v-for="side in sides"
      :key="side.key"
      class="tally-row"
      :data-testid="`shootout-row-${side.key}`"
    >
      <span class="tally-team">{{ side.name }}</span>
      <span class="tally-kicks">
        <span
          v-for="(k, i) in rows[side.key]"
          :key="k.id ?? i"
          :class="['kick', k.scored ? 'scored' : 'missed']"
          :title="kickTitle(k, i)"
          :aria-label="kickTitle(k, i)"
          >{{ k.scored ? '✓' : '✕' }}</span
        >
        <span
          v-for="n in remaining[side.key]"
          :key="`slot-${n}`"
          class="kick slot"
          aria-hidden="true"
        ></span>
      </span>
    </div>
  </section>
</template>

<script setup>
import { computed } from 'vue';
import {
  DEFAULT_BEST_OF,
  inSuddenDeath,
  shootoutRows,
  shootoutScore,
} from '../../utils/shootout';

const props = defineProps({
  matchState: { type: Object, required: true },
  kicks: { type: Array, default: () => [] },
});

const rows = computed(() =>
  shootoutRows(
    props.kicks,
    props.matchState.home_team_id,
    props.matchState.away_team_id
  )
);

const score = computed(() => shootoutScore(rows.value));

const bestOf = computed(
  () => props.matchState.shootout_best_of || DEFAULT_BEST_OF
);
const suddenDeath = computed(() => inSuddenDeath(rows.value, bestOf.value));

// Empty circles for each side's kicks still to come in the best-of round.
const remaining = computed(() => ({
  home: Math.max(0, bestOf.value - rows.value.home.length),
  away: Math.max(0, bestOf.value - rows.value.away.length),
}));

const sides = computed(() => [
  { key: 'home', name: props.matchState.home_team_name },
  { key: 'away', name: props.matchState.away_team_name },
]);

function kickTitle(kick, index) {
  const who = kick.playerName ? `${kick.playerName}: ` : '';
  return `Kick ${index + 1} — ${who}${kick.scored ? 'scored' : 'missed'}`;
}
</script>

<style scoped>
.shootout-tally {
  margin: 8px 16px;
  padding: 12px 14px;
  background: #1e1e3f;
  border: 1px solid #3a3a6a;
  border-radius: 10px;
  color: #fff;
}

.tally-title {
  display: flex;
  justify-content: space-between;
  align-items: baseline;
  margin: 0 0 8px;
  font-size: 13px;
  font-weight: 700;
  letter-spacing: 0.06em;
  text-transform: uppercase;
  color: #fbbf24;
}

.tally-score {
  font-size: 20px;
  color: #fff;
  font-variant-numeric: tabular-nums;
}

.tally-row {
  display: flex;
  align-items: center;
  gap: 10px;
  padding: 4px 0;
}

.tally-team {
  flex: 0 0 38%;
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
  font-size: 14px;
}

.tally-kicks {
  display: flex;
  flex-wrap: wrap;
  gap: 6px;
}

.kick {
  display: inline-flex;
  align-items: center;
  justify-content: center;
  width: 24px;
  height: 24px;
  border-radius: 50%;
  font-size: 13px;
  font-weight: 700;
}

.kick.scored {
  background: #22c55e;
  color: #052e16;
}

.kick.missed {
  background: #ef4444;
  color: #fff;
}

.kick.slot {
  border: 2px solid #55557a;
  box-sizing: border-box;
}

.tally-format {
  font-weight: 600;
  color: #ccc;
  text-transform: none;
  letter-spacing: 0;
}
</style>
