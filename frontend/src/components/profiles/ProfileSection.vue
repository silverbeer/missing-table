<template>
  <AppCard class="mb-6">
    <div class="mb-4 flex items-center justify-between gap-3">
      <h3 class="text-lg font-bold">{{ title }}</h3>
      <slot name="action" />
    </div>
    <slot />
  </AppCard>
</template>

<script setup>
import AppCard from '@/components/ui/AppCard.vue';

/** One topic on a profile, with its heading. */
defineProps({ title: { type: String, required: true } });
</script>
