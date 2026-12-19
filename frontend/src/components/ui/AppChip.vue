<template>
  <button type="button" :aria-pressed="selected" :class="classes">
    <slot />
  </button>
</template>

<script setup>
import { computed } from 'vue';

/**
 * One choice in a short row, such as an age group (SB-2225). Put the row in an
 * element with `role="group"` and an `aria-label`. `block` is the squarer form
 * for two lines of text.
 */
const props = defineProps({
  selected: { type: Boolean, default: false },
  block: { type: Boolean, default: false },
});

const classes = computed(() => [
  'min-h-[44px] border text-sm transition-colors focus-visible:outline focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-brand-400',
  props.block
    ? 'flex flex-col justify-center rounded-xl px-4 py-2 text-left'
    : 'min-w-[52px] rounded-full px-4 font-bold',
  props.selected
    ? 'border-fg bg-fg text-card'
    : 'border-line bg-card text-fg hover:border-fg-muted',
]);
</script>
