<template>
  <AdminPage
    title="Divisions Management"
    testid="admin-divisions"
    :loading="loading"
    :error="error"
    :empty="!records.length"
    empty-title="No divisions yet"
    @retry="load"
  >
    <template #actions>
      <AppButton variant="primary" @click="open()">Add Division</AppButton>
    </template>

    <AdminTable :columns="COLUMNS">
      <tr v-for="division in records" :key="division.id">
        <td class="font-semibold">{{ division.name }}</td>
        <td class="text-fg-muted">{{ leagueName(division) }}</td>
        <td class="text-fg-muted">{{ division.description || '—' }}</td>
        <td class="text-fg-muted">{{ teamCount(division) ?? '—' }}</td>
        <td class="whitespace-nowrap text-fg-muted">
          {{ dayMonthYear(division.created_at) }}
        </td>
        <AdminRowActions
          :keep-because="whyKeep(teamCount(division), 'teams')"
          @edit="open(division)"
          @delete="remove(division)"
        />
      </tr>
    </AdminTable>
  </AdminPage>

  <AdminRecordDialog
    v-if="form"
    :title="dialogTitle"
    :saving="saving"
    :error="formError"
    @save="save"
    @close="close"
  >
    <AppField label="Division Name" for="division-name">
      <AppInput
        id="division-name"
        v-model="form.name"
        required
        placeholder="e.g., Northeast, Southeast, Central..."
      />
    </AppField>
    <AppField label="League" for="division-league">
      <AppSelect
        id="division-league"
        v-model="form.league_id"
        class="w-full"
        required
      >
        <option :value="null" disabled>Select a league...</option>
        <option v-for="league in leagues" :key="league.id" :value="league.id">
          {{ league.name }}
        </option>
      </AppSelect>
    </AppField>
    <AppField label="Description" for="division-description" optional>
      <AppInput
        id="division-description"
        v-model="form.description"
        multiline
        rows="3"
        placeholder="Description of the division..."
      />
    </AppField>
  </AdminRecordDialog>
</template>

<script setup>
import { onMounted } from 'vue';
import AppButton from '@/components/ui/AppButton.vue';
import AppField from '@/components/ui/AppField.vue';
import AppInput from '@/components/ui/AppInput.vue';
import AppSelect from '@/components/ui/AppSelect.vue';
import { useAdminRecords } from '@/composables/useAdminRecords';
import { useReferenceList } from '@/composables/useReferenceList';
import { countWhere, whyKeep } from '@/utils/adminRecords';
import { dayMonthYear } from '@/utils/dates';
import AdminPage from './AdminPage.vue';
import AdminRecordDialog from './AdminRecordDialog.vue';
import AdminRowActions from './AdminRowActions.vue';
import AdminTable from './AdminTable.vue';

const COLUMNS = [
  'Name',
  'League',
  'Description',
  'Teams Count',
  'Created',
  { label: 'Actions', hidden: true },
];

const {
  records,
  loading,
  error,
  load,
  form,
  saving,
  formError,
  dialogTitle,
  open,
  close,
  save,
  remove,
} = useAdminRecords('divisions', {
  noun: 'division',
  blank: { name: '', description: '', league_id: null },
});

const { list: teams, load: loadTeams } = useReferenceList('teams');
const { list: leagues, load: loadLeagues } = useReferenceList('leagues');

const leagueName = division =>
  division.leagues?.name ||
  leagues.value?.find(l => l.id === division.league_id)?.name ||
  '—';
const teamCount = division =>
  countWhere(teams.value, team =>
    team.team_mappings?.some(m => m.divisions?.id === division.id)
  );

onMounted(() => Promise.all([load(), loadTeams(), loadLeagues()]));
</script>
