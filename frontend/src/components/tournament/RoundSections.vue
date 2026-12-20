<template>
  <!-- Group stage / Showcase / Knockout / Placement finals / Consolation /
       Matches, each grouped by day. -->
  <div>
    <div
      v-for="section in sections"
      :key="section.key"
      class="mb-6"
      data-testid="tournament-section"
    >
      <h3
        class="text-xs font-semibold text-fg-muted uppercase tracking-wider mb-2"
      >
        <!-- Phones get the short round label (SB-1875); the full
           heading stays for screen readers. -->
        <span
          data-testid="tournament-section-title"
          :class="section.shortTitle ? 'sr-only sm:not-sr-only' : ''"
          >{{ section.title }}</span
        >
        <span v-if="section.shortTitle" class="sm:hidden" aria-hidden="true">{{
          section.shortTitle
        }}</span>
      </h3>

      <MatchBand
        v-for="day in section.days"
        :key="`${section.key}-${day.date ?? 'undated'}`"
        class="mb-3 last:mb-0"
        :date="day.date"
        :matches="day.matches"
        :row-props="rowFor(section)"
        @select="$emit('select', $event)"
        @save="$emit('save', $event)"
      />
    </div>
  </div>
</template>

<script setup>
import MatchBand from './MatchBand.vue';

// SB-2271, from TournamentMatchCenter. `sections` from
// tournamentListSections; `rowFor(section)` gives that section's row props.
defineProps({
  sections: { type: Array, required: true },
  rowFor: { type: Function, required: true },
});
defineEmits(['select', 'save']);
</script>
