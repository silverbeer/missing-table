<template>
  <!-- One team's whole tournament (SB-1870): every day it plays, under day
       headers, kick-offs in venue time. -->
  <div
    v-if="matches.length > 0"
    class="flex flex-wrap items-baseline justify-between gap-x-3 gap-y-0.5 mb-2 px-0.5"
    data-testid="tournament-team-heading"
  >
    <h3 class="text-sm font-bold text-fg min-w-0">{{ label }} schedule</h3>
    <span
      v-if="zoneLabel"
      class="text-xs text-fg-muted shrink-0"
      data-testid="tournament-zone-note"
      >Times {{ zoneLabel }}</span
    >
  </div>
  <MatchBand
    v-for="day in teamDays"
    :key="day.date ?? 'undated'"
    class="mb-4"
    :date="day.date"
    :matches="day.matches"
    :row-props="teamRow"
    :aria-label="formatDayBand(day.date)"
    data-testid="tournament-team-day"
    @select="$emit('select', $event)"
    @save="$emit('save', $event)"
  />
</template>

<script setup>
import { computed } from 'vue';
import MatchBand from './MatchBand.vue';
import { KNOCKOUT_ROUNDS } from '../../utils/tournamentRounds';
import { byKickoffAsc, formatDayBand } from '../../utils/tournamentSections';
import { groupMatchesByDay } from '../../utils/tournamentStatus';

// SB-2271, from TournamentMatchCenter. `rowProps(chips)` as in DaySchedule.
const props = defineProps({
  matches: { type: Array, required: true },
  label: { type: String, default: '' },
  zone: { type: String, default: null },
  zoneLabel: { type: String, default: '' },
  rowProps: { type: Function, required: true },
});
defineEmits(['select', 'save']);

// The team's matches, in kick-off order, under one header per day.
const teamDays = computed(() =>
  groupMatchesByDay(props.matches.slice().sort(byKickoffAsc))
);

const teamRow = computed(() =>
  props.rowProps(match => ({
    timeZone: props.zone,
    showAgeChip: false,
    showRoundChip: KNOCKOUT_ROUNDS.has(match.tournament_round),
    showGroupChip: true,
  }))
);
</script>
