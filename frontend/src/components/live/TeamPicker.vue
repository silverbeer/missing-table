<template>
  <div role="group" :aria-label="label" class="grid grid-cols-2 gap-2">
    <AppChip
      v-for="team in teams"
      :key="team.id"
      block
      class="min-w-0"
      :selected="team.id === model"
      :data-testid="`team-${team.id}`"
      @click="model = team.id"
    >
      <span class="block w-full truncate text-center font-semibold">
        <slot :team="team">{{ team.name }}</slot>
      </span>
    </AppChip>
  </div>
</template>

<script setup>
import AppChip from '@/components/ui/AppChip.vue';

/** Home or away, in live scoring (SB-2256). The slot is for a count beside it. */
defineProps({
  teams: { type: Array, required: true },
  label: { type: String, default: 'Team' },
});
const model = defineModel({ type: Number, default: null });
</script>
