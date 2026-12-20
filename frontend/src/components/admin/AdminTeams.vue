<template>
  <AdminPage
    title="Teams Management"
    testid="admin-teams"
    :loading="loading"
    :error="error"
    :empty="!teams.length"
    empty-title="No teams yet"
    @retry="load"
  >
    <template #actions>
      <AppButton variant="primary" data-testid="add-team-button" @click="add"
        >Add Team</AppButton
      >
    </template>
    <template #top>
      <AppInput
        v-model="search"
        type="search"
        class="mb-4"
        placeholder="Search teams by name or club…"
        aria-label="Search teams by name or club"
        data-testid="team-search"
      />
    </template>

    <EmptyState v-if="!found.length" data-testid="team-search-empty"
      >No teams match "{{ search }}".</EmptyState
    >
    <AdminTable v-else :columns="COLUMNS">
      <tr
        v-for="team in found"
        :key="team.id"
        :data-testid="`team-row-${team.id}`"
        data-team-row
      >
        <td class="font-semibold" data-testid="team-name">{{ team.name }}</td>
        <td class="text-fg-muted">
          <template v-if="team.parent_club">{{
            team.parent_club.name
          }}</template>
          <em v-else>Independent</em>
        </td>
        <td>
          <StatusBadge :tone="team.league_name ? 'info' : 'neutral'">{{
            team.league_name || 'Unknown'
          }}</StatusBadge>
        </td>
        <td>
          <div class="flex flex-wrap gap-1">
            <StatusBadge
              v-for="ageGroup in (team.age_groups || []).filter(Boolean)"
              :key="ageGroup.id"
              >{{ ageGroup.name }}</StatusBadge
            >
          </div>
        </td>
        <td>
          <div class="-my-3 -mr-2 flex justify-end whitespace-nowrap">
            <AppButton
              variant="quiet"
              data-testid="edit-team-button"
              @click="editing = team"
              >Edit</AppButton
            >
            <AppButton
              variant="quiet"
              data-testid="manage-leagues-button"
              @click="leaguesOf = team"
              >Leagues</AppButton
            >
            <AppButton
              variant="quiet"
              data-testid="manage-roster-button"
              @click="squadOf = team"
              >Squad</AppButton
            >
            <AppButton
              variant="quiet"
              data-testid="delete-team-button"
              @click="remove(team)"
              >Delete</AppButton
            >
          </div>
        </td>
      </tr>
    </AdminTable>
  </AdminPage>

  <!-- Outside the page: a failed reload must not close what is being typed. -->
  <NewTeamDialog
    v-if="adding"
    :clubs="clubs || []"
    :own-club-id="ownClubId"
    :age-groups="ageGroups || []"
    :leagues="leagues || []"
    :divisions="divisions || []"
    :match-types="matchTypes || []"
    @saved="saved"
    @close="adding = false"
  />
  <EditTeamDialog
    v-if="editing"
    :team="editing"
    :clubs="clubs || []"
    :own-club-id="ownClubId"
    :match-types="matchTypes || []"
    @saved="saved"
    @close="editing = null"
  />
  <TeamLeaguesDialog
    v-if="leaguesOf"
    :team="leaguesOf"
    :age-groups="ageGroups || []"
    :leagues="leagues || []"
    :divisions="divisions || []"
    :reload="reloadLeaguesTeam"
    @close="leaguesOf = null"
  />
  <RosterManager
    v-if="squadOf"
    :team-id="squadOf.id"
    :team-name="squadOf.name"
    :season-id="currentSeasonId"
    :team-age-groups="squadOf.age_groups || []"
    @close="squadOf = null"
  />
</template>

<script setup>
import { computed, onMounted, ref } from 'vue';
import RosterManager from '@/components/roster/RosterManager.vue';
import AppButton from '@/components/ui/AppButton.vue';
import AppInput from '@/components/ui/AppInput.vue';
import EmptyState from '@/components/ui/EmptyState.vue';
import StatusBadge from '@/components/ui/StatusBadge.vue';
import { ask, tell } from '@/composables/useMessages';
import { useReferenceList } from '@/composables/useReferenceList';
import { getApiBaseUrl } from '@/config/api';
import { useAuthStore } from '@/stores/auth';
import { findTeams } from '@/utils/adminTeams';
import AdminPage from './AdminPage.vue';
import AdminTable from './AdminTable.vue';
import EditTeamDialog from './teams/EditTeamDialog.vue';
import NewTeamDialog from './teams/NewTeamDialog.vue';
import TeamLeaguesDialog from './teams/TeamLeaguesDialog.vue';
import { currentSeason } from '@/utils/referenceLists';

const COLUMNS = [
  'Name',
  'Parent Club',
  'League',
  'Age Groups',
  { label: 'Actions', hidden: true },
];

const authStore = useAuthStore();
const teams = ref([]);
const loading = ref(true);
const error = ref(null);
const search = ref('');
const found = computed(() => findTeams(teams.value, search.value));

const load = async () => {
  loading.value = !teams.value.length;
  error.value = null;
  try {
    teams.value =
      (await authStore.apiRequest(
        `${getApiBaseUrl()}/api/teams?include_parent=true`
      )) || [];
  } catch (err) {
    error.value = err.message;
  } finally {
    loading.value = false;
  }
};

// A club manager works on their own club's teams; an admin picks the club.
const ownClubId = computed(() =>
  authStore.userRole.value === 'club_manager'
    ? authStore.userClubId.value
    : null
);
const clubs = ref(null);
const loadClubs = async () => {
  const base = `${getApiBaseUrl()}/api/clubs`;
  try {
    clubs.value = ownClubId.value
      ? [await authStore.apiRequest(`${base}/${ownClubId.value}`)]
      : (await authStore.apiRequest(`${base}?include_empty=true`)).sort(
          (a, b) => a.name.localeCompare(b.name)
        );
  } catch (err) {
    console.error('Could not load the clubs:', err);
  }
};

const { list: ageGroups, load: loadAgeGroups } = useReferenceList('age-groups');
const { list: divisions, load: loadDivisions } = useReferenceList('divisions');
const { list: leagues, load: loadLeagues } = useReferenceList('leagues');
const { list: matchTypes, load: loadMatchTypes } =
  useReferenceList('match-types');
const { list: seasons, load: loadSeasons } = useReferenceList('seasons');
// The current season, else the newest: the list is newest first.
const currentSeasonId = computed(
  () => currentSeason(seasons.value)?.id ?? null
);

// The dialog that is open, and the team it is about.
const adding = ref(false);
const editing = ref(null);
const leaguesOf = ref(null);
const squadOf = ref(null);

const add = () => (adding.value = true);
const saved = () => {
  adding.value = false;
  editing.value = null;
  return load();
};
const reloadLeaguesTeam = async () => {
  await load();
  leaguesOf.value = teams.value.find(t => t.id === leaguesOf.value?.id) || null;
};

const remove = async team => {
  const yes = await ask({
    title: 'Delete team?',
    message: `"${team.name}" will be deleted.`,
    confirmText: 'Delete',
    danger: true,
  });
  if (!yes) return;
  try {
    await authStore.apiRequest(`${getApiBaseUrl()}/api/teams/${team.id}`, {
      method: 'DELETE',
    });
    await load();
  } catch (err) {
    tell(err.message || 'Could not delete the team.', 'danger');
  }
};

onMounted(() =>
  Promise.all([
    load(),
    loadClubs(),
    loadAgeGroups(),
    loadDivisions(),
    loadLeagues(),
    loadMatchTypes(),
    loadSeasons(),
  ])
);
</script>
