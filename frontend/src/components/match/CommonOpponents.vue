<template>
  <EmptyState v-if="opponents.length === 0" data-testid="common-empty"
    >No common opponents found this season.</EmptyState
  >
  <div
    v-for="opp in opponents"
    :key="opp.opponent_id"
    class="mb-4"
    data-testid="common-opponent-section"
  >
    <div class="text-xs font-semibold text-fg mb-1.5 uppercase tracking-wide">
      vs {{ opp.opponent_name }}
    </div>
    <div class="space-y-1">
      <div
        v-for="row in rowsFor(opp)"
        :key="`${row.side}-${row.match.id}`"
        class="flex items-center gap-2 px-2 py-1.5 rounded-sm bg-surface-alt border border-line text-xs"
        :data-testid="`common-${row.side}-match`"
      >
        <ResultBadge
          small
          :result="matchOutcome(row.match, row.teamId)"
          class="shrink-0"
        />
        <span class="font-mono font-semibold text-fg shrink-0">{{
          teamScoreline(row.match, row.teamId) ?? '—'
        }}</span>
        <span
          class="font-mono text-[10px] text-fg-muted shrink-0"
          data-testid="form-venue"
          :title="venueFor(row.match, row.teamId) === 'H' ? 'Home' : 'Away'"
          >{{ venueFor(row.match, row.teamId) }}</span
        >
        <span
          :class="[
            'truncate flex-1',
            row.side === 'home' ? 'text-fg' : 'text-fg-muted',
          ]"
          >{{ row.teamName }}</span
        >
        <span
          v-if="
            row.match.match_type_name && row.match.match_type_name !== 'League'
          "
          class="text-accent-600 dark:text-accent-300 shrink-0 italic"
          >{{ row.match.match_type_name }}</span
        >
        <span class="text-fg-muted shrink-0">{{
          shortDate(row.match.match_date)
        }}</span>
      </div>
      <div
        v-if="rowsFor(opp).length === 0"
        class="text-xs text-fg-muted italic px-2 py-1"
      >
        No match data
      </div>
    </div>
  </div>
</template>

<script setup>
import EmptyState from '../ui/EmptyState.vue';
import ResultBadge from '../ui/ResultBadge.vue';
import {
  matchOutcome,
  shortDate,
  teamScoreline,
  venueFor,
} from '@/utils/matchSide';

/**
 * How both teams did against the sides they have both played (SB-2247): the
 * home team's results, then the away team's.
 */
const props = defineProps({
  opponents: { type: Array, required: true },
  homeTeamId: { type: Number, required: true },
  homeTeamName: { type: String, required: true },
  awayTeamId: { type: Number, required: true },
  awayTeamName: { type: String, required: true },
});

const rowsFor = opp => [
  ...opp.home_team_matches.map(match => ({
    side: 'home',
    match,
    teamId: props.homeTeamId,
    teamName: props.homeTeamName,
  })),
  ...opp.away_team_matches.map(match => ({
    side: 'away',
    match,
    teamId: props.awayTeamId,
    teamName: props.awayTeamName,
  })),
];
</script>
