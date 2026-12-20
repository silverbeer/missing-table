<template>
  <!-- One team's schedule (SB-1870) swaps the filters for this: whose it is,
       the way back, and the team's other ages. -->
  <div class="flex min-w-0 flex-wrap items-center gap-2 pt-1">
    <ClearChip
      class="flex-1 max-sm:order-1 sm:flex-initial"
      :aria-label="`Showing ${label}. Clear to go back`"
      data-testid="tournament-team-chip"
      @click="$emit('clear')"
    >
      <template v-if="team.logo_url" #start>
        <ClubLogo
          :logo-url="team.logo_url"
          :name="team.club_name || team.name || ''"
          size="xs"
        />
      </template>
      <span class="font-normal opacity-80">Showing</span> {{ label }}
    </ClearChip>
    <!-- A club with several ages: switch without leaving the team (SB-1892).
         One age needs no switch. -->
    <div
      v-if="ages.length > 1"
      role="group"
      aria-label="Age group"
      class="order-3 flex basis-full gap-1 overflow-x-auto p-0.5 sm:order-0 sm:basis-auto"
      data-testid="tournament-team-ages"
    >
      <AppChip
        v-for="age in ages"
        :key="age.id"
        class="shrink-0"
        :selected="age.id === ageGroupId"
        data-testid="tournament-team-age"
        @click="$emit('update:ageGroupId', age.id)"
        >{{ age.name }}</AppChip
      >
    </div>
    <!-- Every team of this club on one day (SB-1953). -->
    <AppButton
      v-if="club"
      class="shrink-0 max-sm:order-4"
      data-testid="tournament-club-day-open"
      @click="$emit('club-day', club)"
      >All {{ club.name }} teams by day</AppButton
    >
    <!-- This team at this age, to Instagram Stories (SB-2019). -->
    <InstagramDayPost
      class="max-sm:order-4"
      :tournament-id="tournamentId"
      :team-id="Number(team.team_id) || null"
      :age-group-id="Number(ageGroupId) || null"
    />
    <!-- On a phone: beside the team chip, on its line (SB-2044). -->
    <TournamentTeamSearch
      class="shrink-0 max-sm:order-2 sm:ml-auto"
      :tournament-id="tournamentId"
      @select="(...args) => $emit('select-team', ...args)"
    />
  </div>
</template>

<script setup>
import InstagramDayPost from '@/components/InstagramDayPost.vue';
import TournamentTeamSearch from '@/components/TournamentTeamSearch.vue';
import ClubLogo from '@/components/shared/ClubLogo.vue';
import AppButton from '@/components/ui/AppButton.vue';
import AppChip from '@/components/ui/AppChip.vue';
import ClearChip from '@/components/ui/ClearChip.vue';

defineProps({
  tournamentId: { type: Number, required: true },
  team: { type: Object, required: true },
  // From `useSelectedTeam`.
  label: { type: String, required: true },
  ages: { type: Array, default: () => [] },
  ageGroupId: { type: Number, default: null },
  club: { type: Object, default: null },
});
defineEmits(['clear', 'update:ageGroupId', 'club-day', 'select-team']);
</script>
