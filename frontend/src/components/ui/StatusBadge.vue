<template>
  <span
    :class="[
      'inline-flex items-center whitespace-nowrap rounded-full px-2 py-0.5 text-xs font-semibold',
      TONES[tone],
    ]"
  >
    <slot />
  </span>
</template>

<script setup>
/** Where one thing stands, in a word or two (SB-2252): pending, sent, failed. */
const TONES = {
  neutral: 'bg-fg-muted/15 text-fg-muted',
  info: 'bg-brand-400/15 text-brand-500 dark:text-brand-300',
  success: 'bg-success/15 text-success',
  warning: 'bg-warning/15 text-warning',
  danger: 'bg-danger/15 text-danger',
};

defineProps({
  tone: {
    type: String,
    default: 'neutral',
    validator: v =>
      ['neutral', 'info', 'success', 'warning', 'danger'].includes(v),
  },
});
</script>
