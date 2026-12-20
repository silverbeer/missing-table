<template>
  <span
    :class="[
      'inline-flex h-8 w-8 items-center justify-center rounded-full text-sm font-bold',
      TONES[result] ?? 'bg-surface-alt text-fg-muted',
    ]"
    >{{ result }}</span
  >
</template>

<script setup>
/**
 * One result from a team's side: W, D or L (SB-2245). For a strip of them, put
 * `role="img"` and `formStripLabel` on the element around them.
 */
const TONES = {
  W: 'bg-success/15 text-success',
  D: 'bg-warning/15 text-warning',
  L: 'bg-danger/15 text-danger',
};

defineProps({ result: { type: String, required: true } });
</script>
