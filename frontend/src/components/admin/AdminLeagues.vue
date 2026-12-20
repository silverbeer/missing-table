<template>
  <AdminPage
    title="Leagues Management"
    testid="admin-leagues"
    :loading="loading"
    :error="error"
    :empty="!records.length"
    empty-title="No leagues yet"
    @retry="load"
  >
    <template #actions>
      <AppButton variant="primary" @click="open()">Add League</AppButton>
    </template>

    <AdminTable :columns="COLUMNS">
      <tr v-for="league in records" :key="league.id">
        <td class="font-semibold">{{ league.name }}</td>
        <td class="text-fg-muted">{{ league.description || '—' }}</td>
        <td>
          <StatusBadge
            :tone="league.sport_type === 'futsal' ? 'info' : 'success'"
            >{{
              league.sport_type === 'futsal' ? 'Futsal' : 'Soccer'
            }}</StatusBadge
          >
        </td>
        <td class="text-fg-muted">{{ divisionCount(league) ?? '—' }}</td>
        <td>
          <StatusBadge :tone="league.is_active ? 'success' : 'neutral'">{{
            league.is_active ? 'Active' : 'Inactive'
          }}</StatusBadge>
        </td>
        <td class="whitespace-nowrap text-fg-muted">
          {{ dayMonthYear(league.created_at) }}
        </td>
        <AdminRowActions
          :keep-because="whyKeep(divisionCount(league), 'divisions')"
          @edit="open(league)"
          @delete="remove(league)"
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
    <AppField label="League Name" for="league-name">
      <AppInput
        id="league-name"
        v-model="form.name"
        required
        placeholder="e.g., Homegrown, ECNL, MLS Next..."
      />
    </AppField>
    <AppField label="Description" for="league-description" optional>
      <AppInput
        id="league-description"
        v-model="form.description"
        multiline
        rows="3"
        placeholder="Description of the league..."
      />
    </AppField>
    <AppField label="Sport Type" for="league-sport">
      <AppSelect id="league-sport" v-model="form.sport_type" class="w-full">
        <option value="soccer">Soccer (11v11)</option>
        <option value="futsal">Futsal (5v5)</option>
      </AppSelect>
    </AppField>
    <div>
      <AppCheck v-model="form.is_active">Active League</AppCheck>
      <p class="text-xs text-fg-muted">
        Inactive leagues won't be available for selection
      </p>
    </div>
    <template v-if="editing" #after>
      <InstagramTagsEditor kind="leagues" :entity-id="editing.id" />
    </template>
  </AdminRecordDialog>
</template>

<script setup>
import { onMounted } from 'vue';
import AppButton from '@/components/ui/AppButton.vue';
import AppCheck from '@/components/ui/AppCheck.vue';
import AppField from '@/components/ui/AppField.vue';
import AppInput from '@/components/ui/AppInput.vue';
import AppSelect from '@/components/ui/AppSelect.vue';
import StatusBadge from '@/components/ui/StatusBadge.vue';
import { useAdminRecords } from '@/composables/useAdminRecords';
import { useReferenceList } from '@/composables/useReferenceList';
import { countWhere, whyKeep } from '@/utils/adminRecords';
import { dayMonthYear } from '@/utils/dates';
import AdminPage from './AdminPage.vue';
import AdminRecordDialog from './AdminRecordDialog.vue';
import AdminRowActions from './AdminRowActions.vue';
import AdminTable from './AdminTable.vue';
import InstagramTagsEditor from './InstagramTagsEditor.vue';

const COLUMNS = [
  'Name',
  'Description',
  'Sport',
  'Divisions Count',
  'Active',
  'Created',
  { label: 'Actions', hidden: true },
];

const {
  records,
  loading,
  error,
  load,
  form,
  editing,
  saving,
  formError,
  dialogTitle,
  open,
  close,
  save,
  remove,
} = useAdminRecords('leagues', {
  noun: 'league',
  blank: { name: '', description: '', sport_type: 'soccer', is_active: true },
});

const { list: divisions, load: loadDivisions } = useReferenceList('divisions');
const divisionCount = league =>
  countWhere(divisions.value, d => d.league_id === league.id);

onMounted(() => Promise.all([load(), loadDivisions()]));
</script>
