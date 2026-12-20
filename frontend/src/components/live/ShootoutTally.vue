<template>
  <!-- Penalty shootout, kick by kick (SB-2127). Everyone watching sees it. -->
  <section
    class="mx-4 my-2 rounded-lg border border-line bg-card px-3.5 py-3"
    data-testid="shootout-tally"
  >
    <h3 class="mb-2 flex items-baseline justify-between text-sm font-bold">
      <span>
        Penalties
        <span class="font-semibold text-fg-muted" data-testid="shootout-format">
          &middot; {{ suddenDeath ? 'Sudden death' : `Best of ${bestOf}` }}
        </span>
      </span>
      <span class="text-xl tabular-nums" data-testid="shootout-score">
        {{ score.home }}&ndash;{{ score.away }}
      </span>
    </h3>
    <div
      v-for="side in sides"
      :key="side.key"
      class="flex items-center gap-2.5 py-1"
      :data-testid="`shootout-row-${side.key}`"
    >
      <span class="w-[38%] shrink-0 truncate text-sm">{{ side.name }}</span>
      <span class="flex flex-wrap gap-1.5">
        <span
          v-for="(k, i) in rows[side.key]"
          :key="k.id ?? i"
          :class="[
            KICK,
            k.scored ? 'bg-success text-card' : 'bg-danger-solid text-white',
          ]"
          role="img"
          :title="kickTitle(k, i)"
          :aria-label="kickTitle(k, i)"
          :data-testid="k.scored ? 'kick-scored' : 'kick-missed'"
          >{{ k.scored ? '✓' : '✕' }}</span
        >
        <span
          v-for="n in remaining[side.key]"
          :key="`slot-${n}`"
          :class="[KICK, 'border-2 border-fg-muted/50']"
          aria-hidden="true"
          data-testid="kick-slot"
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
} from '@/utils/shootout';

const props = defineProps({
  matchState: { type: Object, required: true },
  kicks: { type: Array, default: () => [] },
});

const KICK =
  'inline-flex h-6 w-6 items-center justify-center rounded-full text-sm font-bold';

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
