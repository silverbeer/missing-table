<template>
  <FilterPanel view="matches" :summary="summary" class="mb-4">
    <div v-if="viewTab === 'myclub'" class="space-y-4">
      <div>
        <h3 class="mb-2 text-sm font-medium text-fg">Select Club</h3>
        <div data-testid="club-selector">
          <ClubCombobox
            v-model="clubId"
            :clubs="clubs"
            label="Select Club"
            placeholder="Search clubs…"
          />
        </div>
      </div>

      <div v-if="clubId">
        <h3 class="mb-2 text-sm font-medium text-fg">Select Team</h3>
        <div data-testid="team-selector">
          <TeamCombobox
            v-model="teamId"
            :teams="teams"
            label="Select Team"
            :label-formatter="teamLabel"
            placeholder="Search teams…"
          />
        </div>
      </div>
      <EmptyState v-else
        >Please select a club to view teams and matches.</EmptyState
      >
    </div>

    <div>
      <h3 class="mb-2 text-sm font-medium text-fg">Age Groups</h3>
      <div class="flex flex-wrap gap-2" role="group" aria-label="Age groups">
        <AppChip
          v-for="ageGroup in ageGroups"
          :key="ageGroup.id"
          :selected="ageGroupId === ageGroup.id"
          :data-testid="`age-group-${ageGroup.id}`"
          @click="$emit('select-age-group', ageGroup.id)"
          >{{ ageGroup.name }}</AppChip
        >
      </div>
    </div>

    <div>
      <h3 class="mb-2 text-sm font-medium text-fg">Season</h3>
      <AppSelect
        v-model="seasonId"
        class="w-full sm:w-auto"
        aria-label="Season"
        data-testid="season-selector"
      >
        <option v-for="season in seasons" :key="season.id" :value="season.id">
          {{ season.name }} ({{ seasonYears(season) }})
        </option>
      </AppSelect>
    </div>

    <!--
      Built from /api/match-types, not hardcoded (SB-849). Only competitions
      this team and age group play get a chip, each with its count, so a short
      list is never ambiguous between "filtered" and "broken".
    -->
    <div v-if="matchTypeChips.length > 1">
      <h3 class="mb-2 text-sm font-medium text-fg">Match Type</h3>
      <div class="flex flex-wrap gap-2" role="group" aria-label="Match type">
        <AppChip
          v-for="chip in matchTypeChips"
          :key="chip.key"
          :selected="matchTypeId === chip.value"
          :title="chip.title || null"
          :data-testid="`match-type-${chip.key}`"
          @click="matchTypeId = chip.value"
        >
          {{ chip.label }}
          <span class="ml-1 opacity-70">{{ chip.count }}</span>
        </AppChip>
      </div>
    </div>

    <!--
      Multi-select (SB-1007): a club near a border plays several conferences in
      one season. "All Conferences" is the empty selection. Grouped by
      competition when there is more than one (SB-1040), because League and Flex
      both have a "Florida".
    -->
    <div v-if="conferenceCount > 1">
      <h3 class="mb-2 text-sm font-medium text-fg">Conference</h3>
      <div class="space-y-2">
        <AppChip
          :selected="divisionIds.length === 0"
          data-testid="division-all"
          @click="divisionIds = []"
          >All Conferences</AppChip
        >
        <div
          v-for="group in conferenceGroups"
          :key="group.key"
          :data-testid="`conference-group-${group.key}`"
        >
          <div
            v-if="conferenceGroups.length > 1"
            class="mb-1 text-xs font-semibold uppercase tracking-wider text-fg-muted"
          >
            {{ group.label }}
          </div>
          <div
            class="flex flex-wrap gap-2"
            role="group"
            :aria-label="`${group.label} conferences`"
          >
            <AppChip
              v-for="division in group.conferences"
              :key="division.id"
              :selected="divisionIds.includes(division.id)"
              :data-testid="`division-${division.id}`"
              @click="toggleDivision(division.id)"
              >{{ division.name }}</AppChip
            >
          </div>
        </div>
      </div>
    </div>
  </FilterPanel>
</template>

<script setup>
import { computed } from 'vue';
import AppChip from '@/components/ui/AppChip.vue';
import AppSelect from '@/components/ui/AppSelect.vue';
import ClubCombobox from '@/components/ui/ClubCombobox.vue';
import EmptyState from '@/components/ui/EmptyState.vue';
import FilterPanel from '@/components/ui/FilterPanel.vue';
import TeamCombobox from '@/components/ui/TeamCombobox.vue';

/** The Matches page's filters. The page holds the state and the fetching. */
const props = defineProps({
  viewTab: { type: String, required: true },
  summary: { type: String, default: '' },
  clubs: { type: Array, required: true },
  teams: { type: Array, required: true },
  teamLabel: { type: Function, required: true },
  ageGroups: { type: Array, required: true },
  ageGroupId: { type: Number, default: null },
  seasons: { type: Array, required: true },
  // [{ key, label, title, value, count }]
  matchTypeChips: { type: Array, required: true },
  // [{ key, label, conferences: [{ id, name }] }]
  conferenceGroups: { type: Array, required: true },
});
// Not a v-model: picking an age group also stops a late profile changing it.
defineEmits(['select-age-group']);

const clubId = defineModel('clubId', { type: Number, default: null });
const teamId = defineModel('teamId', { type: Number, default: null });
const seasonId = defineModel('seasonId', { type: Number, default: null });
const matchTypeId = defineModel('matchTypeId', {
  type: [Number, String],
  default: null,
});
const divisionIds = defineModel('divisionIds', { type: Array, required: true });

const conferenceCount = computed(() =>
  props.conferenceGroups.reduce((n, group) => n + group.conferences.length, 0)
);

const toggleDivision = id => {
  divisionIds.value = divisionIds.value.includes(id)
    ? divisionIds.value.filter(d => d !== id)
    : [...divisionIds.value, id];
};

const seasonYears = season =>
  `${new Date(season.start_date).getFullYear()}-${new Date(season.end_date).getFullYear()}`;
</script>
