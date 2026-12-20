<template>
  <div>
    <h3
      class="text-xs font-semibold text-fg-muted uppercase tracking-wide wrap-break-word"
      :class="qopRank != null ? 'mb-0.5' : 'mb-2'"
    >
      {{ teamName }}
    </h3>
    <p
      v-if="seasonAge"
      class="m-0 mb-2 text-xs text-fg-muted"
      :data-testid="`${side}-form-age`"
    >
      {{ seasonAge }} results: where this team plays its season
    </p>
    <div v-if="qopRank != null" class="text-xs text-fg-muted mb-2">
      QoP <span class="font-medium">#{{ qopRank }}</span>
      <RankChange v-if="qopRankChange" :change="qopRankChange" class="ml-1" />
    </div>
    <div
      v-if="matches.length === 0"
      class="rounded-sm border border-dashed border-line bg-surface-alt/60 px-3 py-4 text-center text-xs"
      :data-testid="`${side}-form-empty`"
    >
      <span class="block font-semibold text-fg">No matches on record</span>
      <span class="text-fg-muted"
        >We haven't tracked this club's results yet.</span
      >
    </div>
    <div
      v-for="m in matches"
      :key="m.id"
      class="flex items-start gap-2 p-2 rounded-sm bg-surface-alt border border-line text-xs mb-2"
      :data-testid="`${side}-recent-match`"
    >
      <ResultBadge small :result="matchOutcome(m, teamId)" class="shrink-0" />
      <!-- Two lines (SB-1881): the opponent's full name, then the score and
           details. One line truncated every name. -->
      <div class="min-w-0 flex-1">
        <div
          class="text-fg font-medium leading-snug wrap-break-word"
          data-testid="form-opponent"
        >
          {{ opponentName(m, teamId) }}
        </div>
        <div class="mt-0.5 flex flex-wrap items-center gap-x-1.5 gap-y-0.5">
          <span class="font-mono font-semibold text-fg">{{
            teamScoreline(m, teamId) ?? '—'
          }}</span>
          <span
            class="font-mono text-[10px] text-fg-muted"
            data-testid="form-venue"
            :title="venueFor(m, teamId) === 'H' ? 'Home' : 'Away'"
            >{{ venueFor(m, teamId) }}</span
          >
          <!-- League reads neutral; Flex or a tournament stands out. -->
          <span
            v-if="m.match_type_name"
            :class="[
              'text-[10px] rounded-sm px-1',
              m.match_type_name === 'League'
                ? 'bg-surface-alt text-fg-muted'
                : 'bg-accent-100 text-accent-700 dark:bg-accent-900/50 dark:text-accent-300',
            ]"
            data-testid="form-competition"
            >{{ m.match_type_name }}</span
          >
          <span class="text-fg-muted ml-auto">{{
            shortDate(m.match_date)
          }}</span>
        </div>
      </div>
    </div>
  </div>
</template>

<script setup>
import RankChange from '../table/RankChange.vue';
import ResultBadge from '../ui/ResultBadge.vue';
import {
  matchOutcome,
  opponentName,
  shortDate,
  teamScoreline,
  venueFor,
} from '@/utils/matchSide';

/** One team's last few results in the match preview (SB-2247). */
defineProps({
  side: { type: String, required: true },
  teamId: { type: Number, required: true },
  teamName: { type: String, required: true },
  matches: { type: Array, required: true },
  // Set when the team plays its season at another age than this match's.
  seasonAge: { type: String, default: null },
  qopRank: { type: Number, default: null },
  qopRankChange: { type: Number, default: null },
});
</script>
