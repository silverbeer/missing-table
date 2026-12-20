<template>
  <button
    type="button"
    class="inline-flex min-h-[44px] min-w-0 items-center gap-2 rounded-full bg-fg px-3 text-sm font-semibold text-card transition-colors hover:bg-fg/90 focus-visible:outline-solid focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-brand-400"
  >
    <slot name="start" />
    <span class="truncate"><slot /></span>
    <span aria-hidden="true" class="ml-auto text-lg leading-none opacity-80"
      >×</span
    >
  </button>
</template>

<script setup>
/**
 * A filter that is on, and the way to take it off (SB-2248). Give it an
 * `aria-label` that says so, such as "Clear stage filter: Showcase". `start` is
 * for a crest.
 */
</script>
