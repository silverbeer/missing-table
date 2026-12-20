<template>
  <AppSelect v-model="model" :aria-label="label" class="mt-1 w-full">
    <option value="">Plays at {{ own }} (same)</option>
    <option
      v-for="ag in ageGroups.filter(a => a.id !== ageGroupId)"
      :key="ag.id"
      :value="ag.id"
    >
      Plays at {{ ag.name }}
    </option>
  </AppSelect>
</template>

<script setup>
import { computed } from 'vue';
import AppSelect from '@/components/ui/AppSelect.vue';

/**
 * The age group one side fielded, for a side playing up (SB-1444). Empty means
 * the match's own.
 */
const props = defineProps({
  ageGroups: { type: Array, required: true },
  // The match's age group.
  ageGroupId: { type: Number, default: null },
  label: { type: String, required: true },
});
const model = defineModel({ type: [Number, String], default: '' });
const own = computed(
  () =>
    props.ageGroups.find(a => a.id === props.ageGroupId)?.name ||
    'match age group'
);
</script>
