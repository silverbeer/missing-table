<template>
  <div
    :role="tone === 'danger' ? 'alert' : 'status'"
    :class="['rounded-lg px-3 py-2 text-sm', TONES[tone]]"
  >
    <slot />
  </div>
</template>

<script setup>
/**
 * The answer to something just done: it failed, or it worked (SB-2249).
 * `warning` and `info` are for what stands in the way (SB-2251).
 */
const TONES = {
  danger: 'bg-danger-panel text-on-danger-panel',
  success: 'bg-success/15 text-success',
  warning: 'border border-warning/40 bg-warning/10 text-fg',
  info: 'border border-line bg-surface-alt text-fg-muted',
};

defineProps({
  tone: {
    type: String,
    default: 'danger',
    validator: v => ['danger', 'success', 'warning', 'info'].includes(v),
  },
});
</script>
