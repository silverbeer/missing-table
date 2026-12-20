<template>
  <!-- One line per league · division, age groups as chips (SB-1675) -->
  <ul class="divide-y divide-line rounded-xl border border-line">
    <template v-for="league in groups" :key="league.id">
      <li
        v-for="division in league.divisions"
        :key="`${league.id}-${division.id}`"
        class="flex flex-wrap items-center gap-x-3 gap-y-2 px-3 py-2"
        data-testid="club-team-line"
      >
        <span
          class="basis-full text-sm text-fg-muted sm:basis-[210px]"
          data-testid="line-label"
        >
          <strong class="text-fg">{{ league.name }}</strong> ·
          {{ division.name }}
        </span>
        <div class="flex flex-1 flex-wrap gap-2">
          <AppChip
            v-for="ageGroup in division.ageGroups"
            :key="ageGroup.id"
            :selected="isPicked(league, division, ageGroup)"
            :aria-expanded="isPicked(league, division, ageGroup)"
            data-testid="age-chip"
            @click="pick(league, division, ageGroup)"
          >
            {{ ageGroup.name }}
          </AppChip>
        </div>
        <div
          v-if="picked?.key === lineKey(league, division)"
          class="flex basis-full items-center gap-2"
          data-testid="squad-actions"
        >
          <span class="text-sm font-semibold">{{ picked.ageGroup.name }}</span>
          <AppButton
            v-for="[tab, name] in PLACES"
            :key="tab"
            :data-testid="`squad-${name.toLowerCase()}`"
            @click="
              emit('navigate', tab, {
                ageGroupId: picked.ageGroup.id,
                leagueId: league.id,
                divisionId: division.id,
              })
            "
          >
            {{ name }}
          </AppButton>
        </div>
      </li>
    </template>
  </ul>
</template>

<script setup>
import { ref } from 'vue';
import AppButton from '@/components/ui/AppButton.vue';
import AppChip from '@/components/ui/AppChip.vue';

const PLACES = [
  ['table', 'Table'],
  ['scores', 'Matches'],
];

defineProps({
  groups: { type: Array, required: true }, // groupClubTeams()
});
const emit = defineEmits(['navigate']);

// One squad's Table / Matches open at a time, under its line.
const picked = ref(null);
const lineKey = (league, division) => `${league.id}-${division.id}`;
const isPicked = (league, division, ageGroup) =>
  picked.value?.key === lineKey(league, division) &&
  picked.value.ageGroup.id === ageGroup.id;
const pick = (league, division, ageGroup) => {
  picked.value = isPicked(league, division, ageGroup)
    ? null
    : { key: lineKey(league, division), ageGroup };
};
</script>
