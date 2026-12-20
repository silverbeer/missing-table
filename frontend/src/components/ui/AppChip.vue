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
 * for two lines of text. On a page in a club's colours (useClubKit) the selected
 * one takes them.
 */
const props = defineProps({
  selected: { type: Boolean, default: false },
  block: { type: Boolean, default: false },
});

const classes = computed(() => [
  'min-h-[44px] border text-sm transition-colors disabled:cursor-not-allowed disabled:opacity-60 focus-visible:outline-solid focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-brand-400',
  props.block
    ? 'flex flex-col justify-center rounded-xl px-4 py-2 text-left'
    : 'min-w-[52px] rounded-full px-4 font-bold',
  props.selected
    ? 'border-(--club-trim,rgb(var(--color-fg))) bg-(--club-fill,rgb(var(--color-fg))) text-(--club-ink,rgb(var(--color-card)))'
    : 'border-line bg-card text-fg hover:border-fg-muted',
]);
</script>
