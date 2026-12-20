<template>
  <section>
    <div
      class="mb-2 flex items-center gap-3 px-0.5"
      data-testid="tournament-day-band"
    >
      <slot name="label">
        <span
          class="text-sm font-bold uppercase tracking-wide text-fg"
          data-testid="tournament-day-label"
        >
          {{ formatDayBand(date) }}
          <span
            v-if="relativeDayLabel(date)"
            class="text-accent-600 dark:text-accent-400"
            >· {{ relativeDayLabel(date) }}</span
          >
        </span>
      </slot>
      <span class="h-px flex-1 bg-line"></span>
      <slot name="tag" />
      <span class="shrink-0 text-xs text-fg-muted tabular-nums">
        {{ matches.length }} {{ matches.length === 1 ? 'match' : 'matches' }}
      </span>
    </div>
    <div class="grid gap-2 lg:grid-cols-2">
      <TournamentMatchRow
        v-for="match in matches"
        :key="match.id"
        :match="match"
        v-bind="rowProps(match)"
        @select="$emit('select', $event)"
        @save="$emit('save', $event)"
      />
    </div>
  </section>
</template>

<script setup>
import TournamentMatchRow from '@/components/TournamentMatchRow.vue';
import { formatDayBand } from '@/utils/tournamentSections';
import { relativeDayLabel } from '@/utils/tournamentStatus';

/**
 * Some matches under one heading, with how many there are. The heading is the
 * day, said once for all of them, unless `label` gives another (a kick-off).
 */
defineProps({
  matches: { type: Array, required: true },
  date: { type: String, default: null },
  // match => the props of its row
  rowProps: { type: Function, required: true },
});
defineEmits(['select', 'save']);
</script>
