<template>
  <div v-if="teams.length > 1 || ages.length > 1" class="team-picker">
    <div
      v-if="teams.length > 1"
      class="picker-row"
      role="group"
      aria-label="Team"
    >
      <button
        v-for="t in teams"
        :key="t.id"
        type="button"
        class="team-choice"
        :class="{ chosen: t.id === team?.id }"
        :aria-pressed="t.id === team?.id"
        data-testid="team-choice"
        @click="$emit('pick', { teamId: t.id })"
      >
        <span v-if="t.league" class="choice-league">{{ t.league }}</span>
        <span class="choice-name">{{ t.name }}{{ isOwn(t) }}</span>
      </button>
    </div>
    <div
      v-if="ages.length > 1"
      class="picker-row"
      role="group"
      aria-label="Age group"
    >
      <button
        v-for="a in ages"
        :key="a.id"
        type="button"
        class="age-choice"
        :class="{ chosen: a.id === ageGroup?.id }"
        :aria-pressed="a.id === ageGroup?.id"
        data-testid="age-choice"
        @click="$emit('pick', { teamId: team.id, ageGroupId: a.id })"
      >
        {{ a.name }}
      </button>
    </div>
  </div>
</template>

<script setup>
import { computed } from 'vue';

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

.team-choice,
.age-choice {
  min-height: 44px;
  border: 1px solid rgb(var(--color-line));
  background: rgb(var(--color-card));
  color: rgb(var(--color-fg));
  cursor: pointer;
}

.team-choice {
  display: flex;
  flex-direction: column;
  justify-content: center;
  padding: 7px 16px;
  border-radius: 12px;
  text-align: left;
}

.choice-league {
  font-size: 15px;
  font-weight: 800;
}

.choice-name {
  font-size: 13px;
  font-weight: 500;
}

.age-choice {
  min-width: 52px;
  padding: 0 12px;
  border-radius: 999px;
  font-size: 14px;
  font-weight: 700;
}

.team-choice:hover,
.age-choice:hover {
  border-color: rgb(var(--color-fg-muted));
}

.chosen,
.chosen:hover {
  border-color: rgb(var(--color-fg));
  background: rgb(var(--color-fg));
  color: rgb(var(--color-card));
}
</style>
