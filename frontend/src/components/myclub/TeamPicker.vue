<template>
  <div v-if="teams.length > 1 || ages.length > 1" class="team-picker">
    <div
      v-if="teams.length > 1"
      class="picker-row"
      role="group"
      aria-label="Team"
    >
      <AppChip
        v-for="t in teams"
        :key="t.id"
        block
        :selected="t.id === team?.id"
        data-testid="team-choice"
        @click="$emit('pick', { teamId: t.id })"
      >
        <span v-if="t.league" class="choice-league">{{ t.league }}</span>
        <span class="choice-name">{{ t.name }}{{ isOwn(t) }}</span>
      </AppChip>
    </div>
    <div
      v-if="ages.length > 1"
      class="picker-row"
      role="group"
      aria-label="Age group"
    >
      <AppChip
        v-for="a in ages"
        :key="a.id"
        :selected="a.id === ageGroup?.id"
        data-testid="age-choice"
        @click="$emit('pick', { teamId: team.id, ageGroupId: a.id })"
      >
        {{ a.name }}
      </AppChip>
    </div>
  </div>
</template>

<script setup>
import { computed } from 'vue';
import AppChip from '@/components/ui/AppChip.vue';

const props = defineProps({
  teams: { type: Array, required: true },
  team: { type: Object, default: null },
  ageGroup: { type: Object, default: null },
  // Ids of the teams the viewer plays in.
  ownTeamIds: { type: Array, default: () => [] },
});
defineEmits(['pick']);

const ages = computed(() => props.team?.age_groups || []);
const isOwn = t => (props.ownTeamIds.includes(t.id) ? ' (your team)' : '');
</script>

<style scoped>
.team-picker {
  display: flex;
  flex-direction: column;
  gap: 12px;
}

.picker-row {
  display: flex;
  flex-wrap: wrap;
  gap: 8px;
}

.choice-league {
  font-size: 15px;
  font-weight: 800;
}

.choice-name {
  font-size: 13px;
  font-weight: 500;
}
</style>
