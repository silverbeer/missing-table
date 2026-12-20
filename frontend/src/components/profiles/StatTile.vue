<template>
  <div
    :class="[
      'rounded-lg p-4 text-center',
      highlight ? 'bg-success/15' : 'bg-surface-alt',
    ]"
  >
    <div
      :class="['text-2xl font-bold', highlight ? 'text-success' : 'text-fg']"
    >
      {{ value }}
    </div>
    <div class="mt-1 text-xs uppercase text-fg-muted">{{ label }}</div>
  </div>
</template>

<script setup>
/** One number and what it counts. Nobody measured it: pass "—", never 0. */
defineProps({
  value: { type: [String, Number], required: true },
  label: { type: String, required: true },
  highlight: { type: Boolean, default: false },
});
</script>
