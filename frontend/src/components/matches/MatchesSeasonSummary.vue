<template>
  <div class="mb-4 space-y-3" data-testid="season-stats">
    <AppCard>
      <h4 class="mb-3 font-medium">Season Summary</h4>
      <div class="grid grid-cols-4 gap-3 text-sm sm:grid-cols-8">
        <div class="font-medium">P: {{ stats.matchesPlayed }}</div>
        <div class="font-medium">W: {{ stats.wins }}</div>
        <div class="font-medium">D: {{ stats.draws }}</div>
        <div class="font-medium">L: {{ stats.losses }}</div>
        <div>GF: {{ stats.goalsFor }}</div>
        <div>GA: {{ stats.goalsAgainst }}</div>
        <div>
          GD: {{ stats.goalDifference > 0 ? '+' : ''
          }}{{ stats.goalDifference }}
        </div>
        <div class="font-bold">PTS: {{ stats.points }}</div>
      </div>
    </AppCard>

    <div class="grid grid-cols-1 gap-3 sm:grid-cols-2 lg:grid-cols-3">
      <AppCard v-for="segment in segments" :key="segment.name">
        <h4 class="mb-2 font-medium">{{ segment.name }} Segment</h4>
        <div class="grid grid-cols-3 gap-2 text-sm font-medium">
          <div>W: {{ segment.wins }}</div>
          <div>D: {{ segment.draws }}</div>
          <div>L: {{ segment.losses }}</div>
        </div>
        <div class="mt-2 text-xs text-fg-muted">{{ segment.months }}</div>
      </AppCard>

      <AppCard v-if="stats.matchesPlayed > 0">
        <h4 class="mb-2 font-medium">Last 5 Matches</h4>
        <div
          class="flex gap-2"
          role="img"
          :aria-label="formStripLabel(stats.lastFive)"
        >
          <ResultBadge
            v-for="(result, index) in stats.lastFive"
            :key="index"
            :result="result"
          />
        </div>
      </AppCard>
    </div>
  </div>
</template>

<script setup>
import { computed } from 'vue';
import AppCard from '@/components/ui/AppCard.vue';
import ResultBadge from '@/components/ui/ResultBadge.vue';
import { formStripLabel } from '@/utils/formStrip';

/** One team's season, from `seasonStats()`. */
const props = defineProps({
  stats: { type: Object, required: true },
  // Futsal has one season, not a Fall and a Spring.
  split: { type: Boolean, default: true },
});

const segments = computed(() => {
  const s = props.stats;
  if (!props.split) return [];
  return [
    s.hasFallGames && {
      name: 'Fall',
      months: 'Aug - Dec matches',
      wins: s.fallWins,
      draws: s.fallDraws,
      losses: s.fallLosses,
    },
    s.hasSpringGames && {
      name: 'Spring',
      months: 'Jan - July matches',
      wins: s.springWins,
      draws: s.springDraws,
      losses: s.springLosses,
    },
  ].filter(Boolean);
});
</script>
