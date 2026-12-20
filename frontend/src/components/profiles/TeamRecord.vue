<template>
  <EmptyState v-if="failed" role="alert">
    Couldn't load the team's results.
  </EmptyState>
  <EmptyState v-else-if="!record" role="status">Loading results...</EmptyState>
  <!-- No results is not a record of 0 wins and 0 losses. -->
  <EmptyState v-else-if="!record.played" data-testid="no-results">
    No results this season yet.
  </EmptyState>
  <div
    v-else
    class="grid grid-cols-2 gap-4 sm:grid-cols-3 lg:grid-cols-6"
    data-testid="team-record"
  >
    <StatTile label="Matches" :value="record.played" />
    <StatTile label="Wins" :value="record.wins" />
    <StatTile label="Draws" :value="record.draws" />
    <StatTile label="Losses" :value="record.losses" />
    <StatTile
      label="Win Rate"
      :value="`${Math.round((record.wins / record.played) * 100)}%`"
      highlight
    />
    <StatTile label="Goals For" :value="record.goalsFor" />
  </div>
</template>

<script setup>
import { ref, watch } from 'vue';
import { useAuthStore } from '@/stores/auth';
import { getApiBaseUrl } from '@/config/api';
import { teamRecord } from '@/utils/matchSide';
import EmptyState from '@/components/ui/EmptyState.vue';
import StatTile from './StatTile.vue';

/** A team's results this season, in every competition. */
const props = defineProps({
  teamId: { type: Number, required: true },
  ageGroupId: { type: Number, default: null },
  seasonId: { type: Number, default: null }, // the current one by default
});

const authStore = useAuthStore();
const record = ref(null);
const failed = ref(false);

let request = 0;
const load = async () => {
  const mine = ++request;
  const api = getApiBaseUrl();
  record.value = null;
  failed.value = false;
  try {
    const season =
      props.seasonId ||
      (await authStore.apiRequest(`${api}/api/current-season`))?.id;
    const params = new URLSearchParams();
    if (season) params.set('season_id', season);
    if (props.ageGroupId) params.set('age_group_id', props.ageGroupId);
    const matches = await authStore.apiRequest(
      `${api}/api/matches/team/${props.teamId}?${params}`
    );
    if (mine === request) record.value = teamRecord(matches, props.teamId);
  } catch (error) {
    console.error('Error fetching team results:', error);
    if (mine === request) failed.value = true;
  }
};
watch(() => [props.teamId, props.ageGroupId, props.seasonId], load, {
  immediate: true,
});
</script>
