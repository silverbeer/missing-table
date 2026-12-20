<template>
  <span v-if="change > 0" class="text-success" :title="`Up ${change}`"
    >▲ {{ change }}</span
  >
  <span
    v-else-if="change < 0"
    class="text-danger"
    :title="`Down ${Math.abs(change)}`"
    >▼ {{ Math.abs(change) }}</span
  >
  <span v-else class="text-fg-muted">—</span>
</template>

<script setup>
/** Places gained or lost since last week (SB-2246). No earlier week is a dash. */
defineProps({ change: { type: Number, default: null } });
</script>
