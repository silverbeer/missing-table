<template>
  <!-- Filters Section — collapsible (SB-1714) -->
  <FilterPanel view="table" :summary="summary" class="mb-6">
    <!-- Age Group Links -->
    <div data-testid="age-group-filter">
      <h3 class="text-sm font-medium text-fg mb-3">Age Groups</h3>
      <div class="flex flex-wrap gap-2" role="group" aria-label="Age Groups">
        <AppChip
          v-for="ageGroup in ageGroups"
          :key="ageGroup.id"
          @click="$emit('select-age-group', ageGroup.id)"
          :selected="ageGroupId === ageGroup.id"
          :data-testid="`age-group-${ageGroup.name}`"
        >
          {{ ageGroup.name }}
        </AppChip>
      </div>
    </div>

    <!--
      Division Selector — Homegrown, Academy. What MLS NEXT calls a division:
      the official standings are Division → tab (League, MLS NEXT Flex) →
      Conference. Flex is a league whose parent is Homegrown, so it is a
      competition chip below, not a peer here (SB-1039).
    -->
    <div data-testid="league-filter">
      <h3 class="text-sm font-medium text-fg mb-3">Division</h3>
      <div class="flex flex-wrap gap-2" role="group" aria-label="Division">
        <AppChip
          v-for="league in leagues"
          :key="league.id"
          @click="$emit('select-league', league.id)"
          :selected="leagueId === league.id"
        >
          {{ league.name }}
        </AppChip>
      </div>
    </div>

    <!-- Competition Selector -->
    <!--
      Built from /api/match-types/available (SB-834), not from a
      league-name → competition map. It opens on the division's own
      competition — League for Northeast, Flex for Turnpike — which is the
      `in_division` count doing the work a hardcoded map used to.

      Qualifying appears only when more than one qualifying competition is
      actually present, because with one it would restate the chip beside it.
      A competition with no matches for this selection gets no chip at all.
    -->
    <div v-if="competitionChips.length > 1">
      <h3 class="text-sm font-medium text-fg mb-3">Competition</h3>
      <div class="flex flex-wrap gap-2" role="group" aria-label="Competition">
        <AppChip
          v-for="chip in competitionChips"
          :key="chip.key"
          @click="matchType = chip.value"
          :data-testid="`competition-${chip.key}`"
          :title="chip.title || null"
          :selected="matchType === chip.value"
        >
          {{ chip.label }}
        </AppChip>
      </div>
    </div>

    <!-- Season and Division Row -->
    <div class="flex flex-col sm:flex-row sm:space-x-6 space-y-4 sm:space-y-0">
      <!-- Season Dropdown -->
      <div class="flex-1">
        <h3 class="text-sm font-medium text-fg mb-3">Season</h3>
        <AppSelect
          v-model="seasonId"
          class="w-full"
          aria-label="Season"
          data-testid="season-filter"
        >
          <option v-for="season in seasons" :key="season.id" :value="season.id">
            {{ season.name }} ({{ seasonYears(season) }})
          </option>
        </AppSelect>
      </div>

      <!-- Conference Dropdown: follows the competition (League → conferences
           incl. Pro Player Pathway; Flex → the Flex conferences) -->
      <div class="flex-1">
        <h3 class="text-sm font-medium text-fg mb-3">Conference</h3>
        <AppSelect
          v-model="divisionId"
          class="w-full"
          aria-label="Conference"
          data-testid="division-filter"
        >
          <option
            v-for="division in divisions"
            :key="division.id"
            :value="division.id"
          >
            {{ division.name }}
          </option>
        </AppSelect>
      </div>
    </div>
  </FilterPanel>
</template>

<script setup>
import AppChip from '@/components/ui/AppChip.vue';
import AppSelect from '@/components/ui/AppSelect.vue';
import FilterPanel from '@/components/ui/FilterPanel.vue';
import { seasonYears } from '@/utils/referenceLists';

/**
 * The Table's filters (SB-2269): age group, division, competition, season
 * and conference. Shows what it is given; LeagueTable owns the selection.
 * Age group and division are events, not models: picking one means more
 * than setting it (the viewer chose it; a sub-league resolves to its parent).
 */
defineProps({
  summary: { type: String, default: '' },
  ageGroups: { type: Array, default: () => [] },
  ageGroupId: { type: Number, default: null },
  leagues: { type: Array, default: () => [] },
  leagueId: { type: Number, default: null },
  competitionChips: { type: Array, default: () => [] },
  seasons: { type: Array, default: () => [] },
  divisions: { type: Array, default: () => [] },
});
defineEmits(['select-age-group', 'select-league']);
const matchType = defineModel('matchType', { type: String, default: null });
const seasonId = defineModel('seasonId', { type: Number, default: null });
const divisionId = defineModel('divisionId', { type: Number, default: null });
</script>
