<template>
  <!-- Mirrored by order in the page, not by CSS, so it is read the same way
       it looks. -->
  <template v-if="side === 'home'">
    <span
      v-if="kick.savedBy"
      class="text-xs text-fg-muted"
      data-testid="match-shootout-save"
      >saved by {{ kick.savedBy }} ·</span
    >
    {{ kick.playerName || '—' }}
    <span :class="[MARK, tone, 'ml-1']" :aria-label="label">{{ mark }}</span>
  </template>
  <template v-else>
    <span :class="[MARK, tone, 'mr-1']" :aria-label="label">{{ mark }}</span>
    {{ kick.playerName || '—' }}
    <span
      v-if="kick.savedBy"
      class="text-xs text-fg-muted"
      data-testid="match-shootout-save"
      >· saved by {{ kick.savedBy }}</span
    >
  </template>
</template>

<script setup>
import { computed } from 'vue';

/** One penalty in a shootout (SB-2133). An unrecorded kicker is a dash. */
const props = defineProps({
  // { playerName, savedBy, scored }
  kick: { type: Object, required: true },
  side: { type: String, required: true },
});

const MARK =
  'inline-flex items-center justify-center w-4 h-4 rounded-full text-[10px] font-bold text-white align-middle';
const tone = computed(() =>
  props.kick.scored ? 'bg-pitch' : 'bg-danger-solid'
);
const mark = computed(() => (props.kick.scored ? '✓' : '✕'));
const label = computed(() => (props.kick.scored ? 'scored' : 'missed'));
</script>
