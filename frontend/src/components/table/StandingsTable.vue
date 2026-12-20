<template>
  <table class="min-w-full divide-y divide-line" data-testid="standings-table">
    <thead class="bg-brand-500">
      <tr>
        <th
          class="sticky left-0 z-20 bg-brand-500 md:static w-8 min-w-8 max-w-8 md:w-auto md:min-w-0 md:max-w-none px-1 sm:px-2 md:px-6 py-3 text-left text-xs font-semibold text-white/75 uppercase tracking-wider"
          title="Rank"
        >
          #
        </th>
        <th
          class="hidden md:table-cell px-1 sm:px-2 md:px-3 py-3 text-center text-xs font-semibold text-white/75 uppercase tracking-wider"
          title="Position change since last week"
        >
          +/-
        </th>
        <th
          class="sticky left-8 z-20 bg-brand-500 pinned-edge md:static px-2 sm:px-4 md:px-6 py-3 text-left text-xs font-semibold text-white/75 uppercase tracking-wider min-w-[100px] max-w-[100px] sm:min-w-[140px] sm:max-w-[140px] md:min-w-0 md:max-w-none"
        >
          Team
        </th>
        <th
          v-for="col in STAT_COLUMNS"
          :key="col.key"
          class="px-2 sm:px-3 md:px-4 py-3 text-center text-xs font-semibold uppercase tracking-wider whitespace-nowrap"
          :class="col.headClass || 'text-white/75'"
          :title="col.title"
          :aria-sort="ariaSort(col.key)"
        >
          <button
            type="button"
            class="sort-header"
            :data-testid="`sort-${col.testid}`"
            @click="toggleSort(col.key)"
          >
            {{ col.label
            }}<span class="sort-caret" aria-hidden="true">{{
              sortCaret(col.key)
            }}</span>
          </button>
        </th>
        <th
          class="hidden md:table-cell px-2 sm:px-4 md:px-6 py-3 text-center text-xs font-semibold text-white/75 uppercase tracking-wider"
          title="Last 5 results"
        >
          Form
        </th>
        <th
          v-if="showQop"
          class="hidden md:table-cell px-2 sm:px-4 md:px-6 py-3 text-center text-xs font-semibold text-white/75 uppercase tracking-wider"
        >
          <span title="Quality of Play rank — updated weekly by MLS Next"
            >QoP</span
          >
        </th>
      </tr>
    </thead>
    <tbody class="bg-card divide-y divide-line" data-testid="standings-body">
      <tr
        v-for="team in sortedRows"
        :key="team.team"
        class="group hover:bg-surface-alt transition-colors"
        data-testid="standings-row"
      >
        <!-- League position, not row number: sorting by GF must not renumber
             the standings. -->
        <td
          class="sticky left-0 z-10 bg-card group-hover:bg-surface-alt md:static w-8 min-w-8 max-w-8 md:w-auto md:min-w-0 md:max-w-none px-1 sm:px-2 md:px-6 py-3 md:py-4 whitespace-nowrap text-sm text-fg-muted"
        >
          {{ team.standingsRank }}
        </td>
        <td
          class="hidden md:table-cell px-1 sm:px-2 md:px-3 py-3 md:py-4 whitespace-nowrap text-xs text-center"
        >
          <RankChange :change="team.position_change" class="font-medium" />
        </td>
        <td
          class="sticky left-8 z-10 bg-card group-hover:bg-surface-alt pinned-edge md:static px-2 sm:px-4 md:px-6 py-3 md:py-4 text-xs sm:text-sm font-medium text-fg min-w-[100px] max-w-[100px] sm:min-w-[140px] sm:max-w-[140px] md:min-w-0 md:max-w-none md:whitespace-nowrap"
        >
          <div class="flex items-center gap-1.5">
            <ClubLogo :logo-url="team.logo_url" :name="team.team" size="xs" />
            <button
              v-if="team.team_id"
              type="button"
              @click="$emit('select-team', team)"
              data-testid="standings-team-link"
              class="text-left text-brand-600 hover:text-brand-700 dark:text-brand-300 dark:hover:text-brand-200 hover:underline focus:outline-hidden focus:underline"
            >
              {{ teamLabel(team.team) }}
            </button>
            <span v-else>{{ teamLabel(team.team) }}</span>
          </div>
        </td>
        <td
          v-for="col in STAT_COLUMNS"
          :key="col.key"
          class="px-2 sm:px-3 md:px-4 py-3 md:py-4 whitespace-nowrap text-sm text-center tabular-nums"
          :class="col.cellClass"
          :data-testid="`cell-${col.testid}`"
        >
          {{ formatStat(team[col.key], col.format) }}
        </td>
        <td
          class="hidden md:table-cell px-2 sm:px-4 md:px-6 py-3 md:py-4 whitespace-nowrap text-center"
        >
          <div
            class="flex items-center justify-center gap-1"
            :role="team.form?.length ? 'img' : undefined"
            :aria-label="formStripLabel(team.form || [])"
          >
            <ResultBadge
              v-for="(result, rIdx) in team.form || []"
              :key="rIdx"
              :result="result"
              small
              :title="resultWord(result)"
            />
          </div>
        </td>
        <td
          v-if="showQop"
          class="hidden md:table-cell px-2 sm:px-4 md:px-6 py-3 md:py-4 whitespace-nowrap text-sm text-center"
        >
          <template v-if="team.qop_rank != null">
            <span class="font-medium">#{{ team.qop_rank }}</span>
            <RankChange :change="team.qop_rank_change" class="ml-1 text-xs" />
          </template>
          <span v-else class="text-fg-muted">—</span>
        </td>
      </tr>
    </tbody>
  </table>
</template>

<script setup>
import { toRef } from 'vue';
import ClubLogo from '../shared/ClubLogo.vue';
import ResultBadge from '../ui/ResultBadge.vue';
import RankChange from './RankChange.vue';
import { useTableSort } from '@/composables/useTableSort';
import { formStripLabel, resultWord } from '@/utils/formStrip';
import { STAT_COLUMNS, formatStat } from '@/utils/standingsFormat';

/**
 * The league table itself (SB-2246): one row per team in the order the API
 * ranked them, sortable by any stat. LeagueTable owns the filters and fetches.
 */
const props = defineProps({
  rows: { type: Array, required: true },
  showQop: { type: Boolean, default: false },
  teamLabel: { type: Function, required: true },
});
defineEmits(['select-team']);

const { sortedRows, toggleSort, ariaSort, sortCaret } = useTableSort(
  toRef(props, 'rows')
);
</script>

<style scoped>
/* Header buttons inherit the th's type styling — the header must still look
   like a header, not a form control. */
.sort-header {
  display: inline-flex;
  align-items: center;
  gap: 0.15rem;
  font: inherit;
  color: inherit;
  text-transform: inherit;
  letter-spacing: inherit;
  background: none;
  border: 0;
  padding: 0;
  cursor: pointer;
}

.sort-header:hover {
  color: white;
}

.sort-header:focus-visible {
  outline: 2px solid currentColor;
  outline-offset: 2px;
  border-radius: 2px;
}

/* Phones: # and Team stay put while the stats scroll under them (SB-1623).
   A soft edge shows where the scrolling starts. md: and up drops it. */
.pinned-edge {
  box-shadow: 4px 0 4px -4px rgb(0 0 0 / 0.25);
}

@media (min-width: 768px) {
  .pinned-edge {
    box-shadow: none;
  }
}

/* Reserve the caret's width so activating a sort doesn't nudge the columns. */
.sort-caret {
  display: inline-block;
  min-width: 0.75em;
}
</style>
