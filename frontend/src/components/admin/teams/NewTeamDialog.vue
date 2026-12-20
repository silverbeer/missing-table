<template>
  <AdminRecordDialog
    title="Add New Team"
    max-width="max-w-[600px]"
    save-label="Create"
    :saving="saving"
    :error="error"
    data-testid="team-modal"
    @save="save"
    @close="$emit('close')"
  >
    <TeamBasics v-model="form" :clubs="clubs" :own-club-id="ownClubId" />

    <AppField
      label="Team Type"
      for="team-type"
      hint="League teams can play in all match types. Guest teams are for friendlies only. Tournament teams can play in tournaments and friendlies."
    >
      <AppSelect
        id="team-type"
        v-model="form.teamType"
        class="w-full"
        required
        data-testid="team-type-select"
      >
        <option value="">Select Team Type</option>
        <option v-for="type in TEAM_TYPES" :key="type.id" :value="type.id">
          {{ type.label }}
        </option>
      </AppSelect>
    </AppField>

    <template v-if="form.teamType === 'league'">
      <AppField
        label="League"
        for="team-league"
        hint="Select which league this team will participate in"
      >
        <AppSelect
          id="team-league"
          v-model="form.leagueId"
          class="w-full"
          required
          data-testid="team-league-select"
        >
          <option :value="null">Select League</option>
          <option v-for="league in leagues" :key="league.id" :value="league.id">
            {{ league.name }}
          </option>
        </AppSelect>
      </AppField>
      <AppField
        v-if="form.leagueId"
        label="Division"
        for="team-division"
        hint="Select the division within the league (e.g., Northeast, Bracket A)"
      >
        <AppSelect
          id="team-division"
          v-model="form.divisionId"
          class="w-full"
          required
          data-testid="team-division-select"
        >
          <option :value="null">Select Division</option>
          <option v-for="d in leagueDivisions" :key="d.id" :value="d.id">
            {{ d.name }}
          </option>
        </AppSelect>
      </AppField>
    </template>

    <fieldset>
      <legend class="text-sm font-semibold">Age Groups</legend>
      <div class="flex flex-wrap gap-x-5">
        <AppCheck
          v-for="ageGroup in ageGroups"
          :key="ageGroup.id"
          v-model="form.ageGroupIds"
          :value="ageGroup.id"
          >{{ ageGroup.name }}</AppCheck
        >
      </div>
      <p class="text-xs text-fg-muted">
        Select one or more age groups this team will participate in
      </p>
    </fieldset>

    <fieldset>
      <legend class="text-sm font-semibold">
        Match Types Participation
        <span class="font-normal text-fg-muted"
          >(auto-selected based on team type)</span
        >
      </legend>
      <div class="flex flex-wrap gap-x-5">
        <AppCheck
          v-for="type in matchTypes"
          :key="type.id"
          v-model="form.matchTypeIds"
          :value="type.id"
          >{{ type.name }}</AppCheck
        >
      </div>
    </fieldset>

    <AppCheck v-model="form.academyTeam">Pro Academy Team</AppCheck>
  </AdminRecordDialog>
</template>

<script setup>
import { computed, ref, watch } from 'vue';
import AppCheck from '@/components/ui/AppCheck.vue';
import AppField from '@/components/ui/AppField.vue';
import AppSelect from '@/components/ui/AppSelect.vue';
import { getApiBaseUrl } from '@/config/api';
import { useAuthStore } from '@/stores/auth';
import {
  matchTypeIdsFor,
  newTeam,
  TEAM_TYPES,
  teamProblem,
} from '@/utils/adminTeams';
import AdminRecordDialog from '../AdminRecordDialog.vue';
import TeamBasics from './TeamBasics.vue';

/** Create a team, with its age groups and what it plays in (SB-2253). */
const props = defineProps({
  clubs: { type: Array, required: true },
  ownClubId: { type: Number, default: null },
  ageGroups: { type: Array, required: true },
  leagues: { type: Array, required: true },
  divisions: { type: Array, required: true },
  matchTypes: { type: Array, required: true },
});
const emit = defineEmits(['saved', 'close']);

const authStore = useAuthStore();
const form = ref({
  name: '',
  city: '',
  clubId: props.ownClubId,
  teamType: '',
  leagueId: null,
  divisionId: null,
  ageGroupIds: [],
  matchTypeIds: [],
  academyTeam: false,
});
const saving = ref(false);
const error = ref('');

const leagueDivisions = computed(() =>
  props.divisions.filter(d => d.league_id === form.value.leagueId)
);
watch(
  () => form.value.teamType,
  type => {
    form.value.matchTypeIds = matchTypeIdsFor(type, props.matchTypes);
    if (type !== 'league') form.value.leagueId = null;
  }
);
watch(
  () => form.value.leagueId,
  () => (form.value.divisionId = null)
);

const save = async () => {
  error.value = teamProblem(form.value) || '';
  if (error.value) return;
  saving.value = true;
  try {
    await authStore.apiRequest(`${getApiBaseUrl()}/api/teams`, {
      method: 'POST',
      body: JSON.stringify(newTeam(form.value)),
    });
    emit('saved');
  } catch (err) {
    error.value = err.message || 'Could not create the team.';
  } finally {
    saving.value = false;
  }
};
</script>
