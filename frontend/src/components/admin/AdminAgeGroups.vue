<template>
  <AdminPage
    title="Age Groups Management"
    testid="admin-age-groups"
    :loading="loading"
    :error="error"
    :empty="!records.length"
    empty-title="No age groups yet"
    @retry="load"
  >
    <template #actions>
      <AppButton variant="primary" @click="open()">Add Age Group</AppButton>
    </template>

    <AdminTable :columns="COLUMNS">
      <tr v-for="ageGroup in records" :key="ageGroup.id">
        <td class="font-semibold">{{ ageGroup.name }}</td>
        <td class="text-fg-muted">{{ teamCount(ageGroup) ?? '—' }}</td>
        <td class="text-fg-muted">{{ dayMonthYear(ageGroup.created_at) }}</td>
        <AdminRowActions
          :keep-because="whyKeep(teamCount(ageGroup), 'teams')"
          @edit="open(ageGroup)"
          @delete="remove(ageGroup)"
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
    <AppField label="Name" for="age-group-name">
      <AppInput
        id="age-group-name"
        v-model="form.name"
        required
        placeholder="e.g., U13, U14, U15..."
      />
    </AppField>
  </AdminRecordDialog>
</template>

<script setup>
import { onMounted } from 'vue';
import AppButton from '@/components/ui/AppButton.vue';
import AppField from '@/components/ui/AppField.vue';
import AppInput from '@/components/ui/AppInput.vue';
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
} = useAdminRecords('age-groups', { noun: 'age group', blank: { name: '' } });

const { list: teams, load: loadTeams } = useReferenceList('teams');
const teamCount = ageGroup =>
  countWhere(teams.value, team =>
    team.age_groups?.some(ag => ag.id === ageGroup.id)
  );

onMounted(() => Promise.all([load(), loadTeams()]));
</script>
