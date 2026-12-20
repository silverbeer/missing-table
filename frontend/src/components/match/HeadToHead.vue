<template>
  <EmptyState v-if="matches.length === 0" data-testid="h2h-empty"
    >No previous meetings found.</EmptyState
  >
  <template v-else>
    <div
      class="flex justify-around text-center mb-4 p-3 bg-surface-alt rounded-lg"
    >
      <div v-for="total in totals" :key="total.label">
        <span :class="['block text-xl font-bold', total.tone]">{{
          total.value
        }}</span>
        <span class="text-xs text-fg-muted truncate block max-w-[80px]">{{
          total.label
        }}</span>
      </div>
    </div>

    <div
      v-for="match in matches"
      :key="match.id"
      class="flex items-center gap-2 px-3 py-2 rounded-lg bg-surface-alt border border-line text-xs mb-2"
      data-testid="h2h-match"
    >
      <span
        :class="[
          'flex-1 text-right truncate',
          nameTone(match, match.home_team_id),
        ]"
        >{{ match.home_team_name }}</span
      >
      <span
        class="font-mono font-semibold text-fg shrink-0 bg-surface px-2 py-0.5 rounded-sm"
        >{{ match.home_score ?? '-' }} – {{ match.away_score ?? '-' }}</span
      >
      <span :class="['flex-1 truncate', nameTone(match, match.away_team_id)]">{{
        match.away_team_name
      }}</span>
      <div class="text-right shrink-0 ml-2">
        <div class="text-fg-muted">{{ longDate(match.match_date) }}</div>
        <div class="flex items-center justify-end gap-1 mt-0.5">
          <span class="text-fg-muted text-[10px]">
            {{ match.season_name }}
          </span>
          <span
            v-if="match.match_type_name && match.match_type_name !== 'League'"
            class="text-accent-600 dark:text-accent-300 text-[10px] italic"
            >{{ match.match_type_name }}</span
          >
        </div>
      </div>
    </div>
  </template>
</template>

<script setup>
import { computed } from 'vue';
import EmptyState from '../ui/EmptyState.vue';
import { headToHeadTotals, longDate, matchOutcome } from '@/utils/matchSide';

/** Past meetings of the two teams, with the tally above them (SB-2247). */
const props = defineProps({
  matches: { type: Array, required: true },
  homeTeamId: { type: Number, required: true },
  homeTeamName: { type: String, required: true },
  awayTeamName: { type: String, required: true },
});

const totals = computed(() => {
  const t = headToHeadTotals(props.matches, props.homeTeamId);
  return [
    {
      label: props.homeTeamName,
      value: t.homeWins,
      tone: 'text-brand-600 dark:text-brand-300',
    },
    { label: 'Draws', value: t.draws, tone: 'text-fg-muted' },
    {
      label: props.awayTeamName,
      value: t.awayWins,
      tone: 'text-accent-600 dark:text-accent-300',
    },
  ];
});

const NAME_TONES = { W: 'font-bold text-fg', L: 'text-fg-muted' };
const nameTone = (match, teamId) =>
  NAME_TONES[matchOutcome(match, teamId)] ?? 'text-fg';
</script>
