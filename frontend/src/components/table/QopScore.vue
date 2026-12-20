<template>
  {{ score != null ? score.toFixed(1) : '—' }}
  <span
    v-if="change"
    :class="[
      'ml-1 text-xs font-normal',
      change > 0 ? 'text-success' : 'text-danger',
    ]"
    :title="`${label} ${change > 0 ? 'up' : 'down'} ${Math.abs(change)} from prior week`"
    >{{ change > 0 ? '+' : '' }}{{ change.toFixed(1) }}</span
  >
</template>

<script setup>
/** A Quality of Play score and how far it moved in a week (SB-2246). */
defineProps({
  score: { type: Number, default: null },
  change: { type: Number, default: null },
  label: { type: String, required: true },
});
</script>
