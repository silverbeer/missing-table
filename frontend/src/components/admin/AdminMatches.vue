<template>
  <AdminPage
    title="Matches Management"
    testid="admin-matches"
    :loading="loading"
    :error="error"
    :empty="!visible.length"
    empty-title="No matches found"
    @retry="load"
  >
    <template #actions>
      <AppSelect
        v-for="f in FILTERS"
        :key="f.id"
        v-model="filters[f.id]"
        :aria-label="f.label"
        :data-testid="`matches-${f.id}-filter`"
      >
        <option value="">{{ f.all }}</option>
        <option v-for="o in f.options.value" :key="o.id" :value="o.id">
          {{ o.name }}
        </option>
      </AppSelect>
    </template>

    <AdminTable :columns="COLUMNS">
      <tr v-for="match in visible" :key="match.id">
        <td class="whitespace-nowrap">
          {{ calendarDay(match.match_date) }}
          <span
            v-if="match.scheduled_kickoff"
            class="block text-xs text-fg-muted"
            >{{ clock(match.scheduled_kickoff) }}</span
          >
        </td>
        <td class="min-w-[13rem]">
          <strong>{{ match.home_team_name }}</strong> vs
          <strong>{{ match.away_team_name }}</strong>
          <span v-if="match.match_id" class="block text-xs text-fg-muted"
            >External ID {{ match.match_id }}</span
          >
        </td>
        <td class="whitespace-nowrap">
          {{ resultText(match) || '' }}
          <em v-if="!resultText(match)" class="text-fg-muted">Not played</em>
        </td>
        <td class="text-fg-muted">
          {{ match.match_type_name }}
          <span
            v-if="match.league_id"
            class="block whitespace-nowrap text-xs"
            >{{ match.league_name }}</span
          >
        </td>
        <td class="whitespace-nowrap text-fg-muted">{{ match.season_name }}</td>
        <td class="text-fg-muted">{{ match.age_group_name }}</td>
        <td>
          <StatusBadge :tone="statusTone(match.match_status)">{{
            statusLabel(match.match_status)
          }}</StatusBadge>
        </td>
        <AdminRowActions @edit="editing = match" @delete="remove(match)" />
      </tr>
    </AdminTable>
  </AdminPage>

  <MatchEditModal
    :show="!!editing"
    :match="editing"
    :teams="teams || []"
    :other-teams="teams || []"
    :seasons="seasons || []"
    :match-types="matchTypes || []"
    :age-groups="ageGroups || []"
    @updated="load"
    @close="editing = null"
  />
</template>

<script setup>
import { computed, onMounted, reactive, ref, watch } from 'vue';
import MatchEditModal from '@/components/MatchEditModal.vue';
import AppSelect from '@/components/ui/AppSelect.vue';
import StatusBadge from '@/components/ui/StatusBadge.vue';
import { ask, tell } from '@/composables/useMessages';
import { useReferenceList } from '@/composables/useReferenceList';
import { getApiBaseUrl } from '@/config/api';
import { useAuthStore } from '@/stores/auth';
import { calendarDay, clock } from '@/utils/dates';
import { resultText, statusLabel, statusTone } from '@/utils/matchEdit';
import AdminPage from './AdminPage.vue';
import AdminRowActions from './AdminRowActions.vue';
import AdminTable from './AdminTable.vue';

const COLUMNS = [
  'Date',
  'Match',
  'Score',
  'Type',
  'Season',
  'Age',
  'Status',
  { label: 'Actions', hidden: true },
];

const authStore = useAuthStore();
const url = `${getApiBaseUrl()}/api/matches`;
const matches = ref([]);
const loading = ref(true);
const error = ref(null);

const { list: teams, load: loadTeams } = useReferenceList(
  'teams?for_match_edit=true'
);
const { list: seasons, load: loadSeasons } = useReferenceList('seasons');
const { list: matchTypes, load: loadMatchTypes } =
  useReferenceList('match-types');
const { list: ageGroups, load: loadAgeGroups } = useReferenceList('age-groups');
const { list: leagues, load: loadLeagues } = useReferenceList('leagues');

const FILTERS = [
  { id: 'season', label: 'Season', all: 'All Seasons', options: seasons },
  {
    id: 'type',
    label: 'Match type',
    all: 'All Match Types',
    options: matchTypes,
  },
  { id: 'league', label: 'League', all: 'All Leagues', options: leagues },
  { id: 'age', label: 'Age group', all: 'All Age Groups', options: ageGroups },
];
const filters = reactive({ season: '', type: '', league: '', age: '' });
// The API does not filter on a league.
const visible = computed(() =>
  matches.value.filter(m => !filters.league || m.league_id === filters.league)
);

// An answer to an older question must not land last.
let asked = 0;
const load = async () => {
  const mine = ++asked;
  loading.value = !matches.value.length;
  error.value = null;
  const params = new URLSearchParams();
  if (filters.season) params.set('season_id', filters.season);
  if (filters.age) params.set('age_group_id', filters.age);
  const type = (matchTypes.value || []).find(t => t.id === filters.type);
  if (type) params.set('match_type', type.name);
  try {
    const answer = await authStore.apiRequest(`${url}?${params}`);
    if (mine === asked) matches.value = answer || [];
  } catch (err) {
    if (mine === asked) error.value = err.message;
  } finally {
    if (mine === asked) loading.value = false;
  }
};

const editing = ref(null);

const remove = async match => {
  const yes = await ask({
    title: 'Delete match?',
    message: `${match.home_team_name} vs ${match.away_team_name} on ${calendarDay(match.match_date)} (${match.age_group_name}) will be deleted.`,
    confirmText: 'Delete',
    danger: true,
  });
  if (!yes) return;
  try {
    await authStore.apiRequest(`${url}/${match.id}`, { method: 'DELETE' });
    await load();
  } catch (err) {
    tell(err.message || 'Could not delete the match.', 'danger');
  }
};

onMounted(async () => {
  loadTeams();
  loadSeasons();
  loadMatchTypes();
  loadLeagues();
  // The list opens on U14, so that has to be known before the first load.
  await loadAgeGroups();
  filters.age = ageGroups.value?.find(a => a.name === 'U14')?.id ?? '';
  await load();
  watch(() => [filters.season, filters.type, filters.age], load);
});
</script>
