<template>
  <div
    class="grid gap-2 lg:grid-cols-2"
    aria-busy="true"
    aria-label="Loading matches"
  >
    <div
      v-for="n in count"
      :key="n"
      class="h-[104px] animate-pulse rounded-xl border border-line bg-surface-alt/60"
    ></div>
  </div>
</template>

<script setup>
/** The shape of the match cards to come. Only while matches are on their way. */
defineProps({ count: { type: Number, default: 4 } });
</script>
