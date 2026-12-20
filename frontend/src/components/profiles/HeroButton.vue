<template>
  <button
    type="button"
    :class="[
      'min-h-[44px] rounded-lg px-5 text-sm font-semibold transition-colors focus-visible:outline-solid focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-current',
      primary
        ? 'bg-(--club-ink) text-(--club-fill) hover:shadow-md'
        : 'border border-current/30 bg-current/20 hover:bg-current/30',
    ]"
  >
    <slot />
  </button>
</template>

<script setup>
/** A button on a ProfileHero: the club's two colours the other way round. */
defineProps({ primary: { type: Boolean, default: false } });
</script>
