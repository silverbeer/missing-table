<template>
  <table class="w-full border border-line">
    <thead>
      <tr>
        <th v-if="teamId != null" class="w-12 border-b border-line text-right">
          #
        </th>
        <th class="w-28 border-b border-line text-center">Date</th>
        <th class="w-20 border-b border-line text-center">Kick-off</th>
        <th class="border-b border-line px-2 text-left">Team</th>
        <th class="w-24 border-b border-line text-center">Score</th>
        <th v-if="teamId != null" class="w-20 border-b border-line text-center">
          Result
        </th>
        <th class="w-24 border-b border-line text-center">Status</th>
        <th
          v-if="isAuthenticated"
          class="w-24 border-b border-line text-center"
        >
          Actions
        </th>
      </tr>
    </thead>
    <tbody>
      <template v-for="row in rows" :key="row.key">
        <tr v-if="row.type === 'band'">
          <td
            :colspan="columnCount"
            :class="['px-4 py-2 text-sm font-bold', row.class]"
            data-testid="match-section-band"
          >
            {{ row.label }}
          </td>
        </tr>
        <tr v-else-if="row.type === 'month'">
          <td
            :colspan="columnCount"
            class="border-b border-line bg-surface-alt px-4 py-1.5 text-[11px] font-bold uppercase tracking-widest text-fg-muted"
            data-testid="match-month-divider"
          >
            {{ row.label }}
          </td>
        </tr>
        <MatchTableRow
          v-else
          :match="row.match"
          :mode="teamId != null ? 'myclub' : 'all'"
          :index="row.index"
          :striped="row.index % 2 === 0"
          :teams="matchTeams(row.match, teamId)"
          :status="matchRowStatus(row.match)"
          :result="teamId != null ? matchResult(row.match, teamId) : '-'"
          :kickoff="localTime(row.match.scheduled_kickoff)"
          :can-edit="canEdit(row.match)"
          :is-admin="isAdmin"
          :is-authenticated="isAuthenticated"
          :motw="isMotw(row.match)"
          @view="$emit('view', $event)"
          @edit="$emit('edit', $event)"
          @toggle-motw="$emit('toggle-motw', $event)"
        />
      </template>
    </tbody>
  </table>
</template>

<script setup>
import { computed } from 'vue';
import MatchTableRow from './MatchTableRow.vue';
import {
  localTime,
  matchResult,
  matchRowStatus,
  matchTeams,
  withMonthDividers,
} from '@/utils/matchRow';

/**
 * The desktop match table. With a `teamId` it is that team's schedule: one
 * chronological list with month dividers, never grouped by competition, since
 * a parent opens it to find the next match. Without one it is every match of
 * the week, in a band per division.
 */
const props = defineProps({
  // [{ key, label, class, matches }]
  sections: { type: Array, required: true },
  teamId: { type: Number, default: null },
  canEdit: { type: Function, required: true },
  isMotw: { type: Function, required: true },
  isAdmin: { type: Boolean, default: false },
  isAuthenticated: { type: Boolean, default: false },
});
defineEmits(['view', 'edit', 'toggle-motw']);

// # and Result are only there for one team; Actions only when signed in.
const columnCount = computed(
  () => 5 + (props.teamId != null ? 2 : 0) + (props.isAuthenticated ? 1 : 0)
);

// `index` numbers the matches of a section, so a divider does not shift it.
const rows = computed(() =>
  props.sections.flatMap(section => {
    let index = 0;
    const matches = withMonthDividers(section.matches, {
      dividers: props.teamId != null,
    }).map(row =>
      row.type === 'match'
        ? { ...row, key: `${section.key}-${row.key}`, index: index++ }
        : row
    );
    const band = section.label && {
      type: 'band',
      key: `band-${section.key}`,
      label: section.label,
      class: section.class,
    };
    return band && matches.length ? [band, ...matches] : matches;
  })
);
</script>
