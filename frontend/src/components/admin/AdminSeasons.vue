<template>
  <AdminPage
    title="Seasons Management"
    testid="admin-seasons"
    :loading="loading"
    :error="error"
    :empty="!records.length"
    empty-title="No seasons yet"
    @retry="load"
  >
    <template #actions>
      <AppButton variant="primary" @click="open()">Add Season</AppButton>
    </template>

    <AdminTable :columns="COLUMNS">
      <tr
        v-for="season in records"
        :key="season.id"
        :class="season.is_current && 'bg-surface-alt'"
      >
        <td class="whitespace-nowrap font-semibold">
          {{ season.name }}
          <StatusBadge
            v-if="season.is_current"
            tone="info"
            data-testid="current-season-badge"
            >Current</StatusBadge
          >
        </td>
        <td class="whitespace-nowrap text-fg-muted">
          {{ calendarDay(season.start_date) }}
        </td>
        <td class="whitespace-nowrap text-fg-muted">
          {{ calendarDay(season.end_date) }}
        </td>
        <td class="text-fg-muted" :data-testid="`matches-count-${season.id}`">
          {{ matchCount(season) ?? '—' }}
        </td>
        <AdminRowActions
          :keep-because="whyKeep(matchCount(season), 'matches')"
          @edit="open(season)"
          @delete="remove(season)"
        >
          <AppButton
            v-if="!season.is_current"
            variant="quiet"
            :disabled="switching"
            :data-testid="`set-current-${season.id}`"
            @click="setCurrent(season)"
            >Set current</AppButton
          >
        </AdminRowActions>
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
    <AppField label="Season Name" for="season-name">
      <AppInput
        id="season-name"
        v-model="form.name"
        required
        placeholder="e.g., 2024-2025, 2025-2026..."
      />
    </AppField>
    <div class="grid grid-cols-2 gap-4">
      <AppField label="Start Date" for="season-start">
        <AppInput
          id="season-start"
          v-model="form.start_date"
          type="date"
          required
        />
      </AppField>
      <AppField label="End Date" for="season-end">
        <AppInput
          id="season-end"
          v-model="form.end_date"
          type="date"
          required
        />
      </AppField>
    </div>
    <div>
      <AppCheck
        v-model="form.is_current"
        data-testid="season-is-current-checkbox"
        >Set as current season</AppCheck
      >
      <p class="text-xs text-fg-muted">
        Season dropdowns across the app default to the current season. Setting
        this clears the flag from any other season.
      </p>
    </div>
  </AdminRecordDialog>
</template>

<script setup>
import { onMounted, ref } from 'vue';
import AppButton from '@/components/ui/AppButton.vue';
import AppCheck from '@/components/ui/AppCheck.vue';
import AppField from '@/components/ui/AppField.vue';
import AppInput from '@/components/ui/AppInput.vue';
import StatusBadge from '@/components/ui/StatusBadge.vue';
import { useAdminRecords } from '@/composables/useAdminRecords';
import { tell } from '@/composables/useMessages';
import { useReferenceList } from '@/composables/useReferenceList';
import { getApiBaseUrl } from '@/config/api';
import { useAuthStore } from '@/stores/auth';
import { whyKeep } from '@/utils/adminRecords';
import { calendarDay } from '@/utils/dates';
import AdminPage from './AdminPage.vue';
import AdminRecordDialog from './AdminRecordDialog.vue';
import AdminRowActions from './AdminRowActions.vue';
import AdminTable from './AdminTable.vue';

const COLUMNS = [
  'Name',
  'Start Date',
  'End Date',
  {
    label: 'Matches Count',
    attrs: { 'data-testid': 'matches-count-header' },
  },
  { label: 'Actions', hidden: true },
];

const authStore = useAuthStore();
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
} = useAdminRecords('seasons', {
  noun: 'season',
  blank: { name: '', start_date: '', end_date: '', is_current: false },
});

// The server counts: the browser only ever saw the first 1,000 matches (SB-61).
const { list: counts, load: loadCounts } = useReferenceList(
  'seasons/match-counts'
);
const matchCount = season =>
  counts.value &&
  (counts.value.find(row => row.season_id === season.id)?.match_count ?? 0);

const switching = ref(false);
const setCurrent = async season => {
  switching.value = true;
  try {
    await authStore.apiRequest(
      `${getApiBaseUrl()}/api/seasons/${season.id}/current`,
      { method: 'PUT' }
    );
    await load();
  } catch (err) {
    tell(err.message || 'Could not change the current season.', 'danger');
  } finally {
    switching.value = false;
  }
};

onMounted(() => Promise.all([load(), loadCounts()]));
</script>
