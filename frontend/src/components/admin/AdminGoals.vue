<template>
  <AdminPage
    title="Goals Management"
    testid="admin-goals"
    :loading="loading"
    :error="error"
    :empty="!goals.length"
    empty-title="No goals found"
    @retry="load"
  >
    <template #actions>
      <AppSelect v-model="filters.season_id" aria-label="Season">
        <option value="">All Seasons</option>
        <option v-for="s in seasons" :key="s.id" :value="s.id">
          {{ s.name }}
        </option>
      </AppSelect>
      <AppSelect v-model="filters.age_group_id" aria-label="Age group">
        <option value="">All Age Groups</option>
        <option v-for="a in ageGroups" :key="a.id" :value="a.id">
          {{ a.name }}
        </option>
      </AppSelect>
      <AppSelect v-model="filters.match_type_id" aria-label="Match type">
        <option value="">All Match Types</option>
        <option v-for="t in matchTypes" :key="t.id" :value="t.id">
          {{ t.name }}
        </option>
      </AppSelect>
    </template>

    <AdminTable :columns="COLUMNS">
      <tr v-for="goal in goals" :key="goal.id">
        <td class="font-semibold">{{ goalFixture(goal) }}</td>
        <td class="whitespace-nowrap text-fg-muted">
          {{ calendarDay(goal.match?.match_date) }}
        </td>
        <td>{{ goal.player_name || 'Unknown' }}</td>
        <td class="text-fg-muted">{{ goalMinute(goal) }}</td>
        <td class="whitespace-nowrap text-fg-muted">
          {{ goal.match?.season?.name || '—' }}
        </td>
        <td class="text-fg-muted">{{ goal.match?.age_group?.name || '—' }}</td>
        <AdminRowActions @edit="edit(goal)" @delete="remove(goal)" />
      </tr>
    </AdminTable>
  </AdminPage>

  <AdminRecordDialog
    v-if="editing"
    title="Edit Goal"
    save-label="Save Changes"
    :saving="saving"
    :error="formError"
    @save="save"
    @close="editing = null"
  >
    <p class="text-sm text-fg-muted">
      {{ goalFixture(editing) }} ({{ calendarDay(editing.match?.match_date) }})
    </p>
    <div class="grid grid-cols-2 gap-4">
      <AppField label="Match Minute" for="goal-minute">
        <AppInput
          id="goal-minute"
          v-model="form.match_minute"
          type="number"
          min="0"
          max="120"
          placeholder="e.g. 45"
        />
      </AppField>
      <AppField label="Extra Time" for="goal-extra">
        <AppInput
          id="goal-extra"
          v-model="form.extra_time"
          type="number"
          min="0"
          max="30"
          placeholder="e.g. 3"
        />
      </AppField>
    </div>
    <AppField label="Player Name" for="goal-player">
      <AppInput
        id="goal-player"
        v-model="form.player_name"
        maxlength="200"
        placeholder="Goal scorer name"
      />
    </AppField>
  </AdminRecordDialog>
</template>

<script setup>
import { onMounted, reactive, ref, watch } from 'vue';
import AppField from '@/components/ui/AppField.vue';
import AppInput from '@/components/ui/AppInput.vue';
import AppSelect from '@/components/ui/AppSelect.vue';
import { ask, tell } from '@/composables/useMessages';
import { useReferenceList } from '@/composables/useReferenceList';
import { getApiBaseUrl } from '@/config/api';
import { useAuthStore } from '@/stores/auth';
import { goalChanges, goalFixture, goalMinute } from '@/utils/adminGoals';
import { calendarDay } from '@/utils/dates';
import AdminPage from './AdminPage.vue';
import AdminRecordDialog from './AdminRecordDialog.vue';
import AdminRowActions from './AdminRowActions.vue';
import AdminTable from './AdminTable.vue';

const COLUMNS = [
  'Match',
  'Date',
  'Scorer',
  'Minute',
  'Season',
  'Age Group',
  { label: 'Actions', hidden: true },
];

const authStore = useAuthStore();
const goals = ref([]);
const loading = ref(true);
const error = ref(null);
const filters = reactive({
  season_id: '',
  age_group_id: '',
  match_type_id: '',
});

const { list: seasons, load: loadSeasons } = useReferenceList('seasons');
const { list: ageGroups, load: loadAgeGroups } = useReferenceList('age-groups');
const { list: matchTypes, load: loadMatchTypes } =
  useReferenceList('match-types');

const load = async () => {
  loading.value = true;
  error.value = null;
  const params = new URLSearchParams(
    Object.entries(filters).filter(([, value]) => value)
  );
  try {
    goals.value =
      (await authStore.apiRequest(
        `${getApiBaseUrl()}/api/admin/goals?${params}`
      )) || [];
  } catch (err) {
    error.value = err.message;
  } finally {
    loading.value = false;
  }
};

const editing = ref(null);
const form = ref({});
const saving = ref(false);
const formError = ref('');

const edit = goal => {
  editing.value = goal;
  form.value = {
    match_minute: goal.match_minute,
    extra_time: goal.extra_time,
    player_name: goal.player_name || '',
  };
  formError.value = '';
};

const save = async () => {
  saving.value = true;
  formError.value = '';
  try {
    await authStore.apiRequest(
      `${getApiBaseUrl()}/api/admin/goals/${editing.value.id}`,
      {
        method: 'PATCH',
        body: JSON.stringify(goalChanges(form.value, editing.value)),
      }
    );
    editing.value = null;
    await load();
  } catch (err) {
    formError.value = err.message || 'Could not update the goal.';
  } finally {
    saving.value = false;
  }
};

const remove = async goal => {
  const yes = await ask({
    title: 'Delete goal?',
    message: `The goal by ${goal.player_name || 'Unknown'} in ${goalFixture(goal)} will be deleted. This will also update the match score.`,
    confirmText: 'Delete',
    danger: true,
  });
  if (!yes) return;
  try {
    await authStore.apiRequest(
      `${getApiBaseUrl()}/api/matches/${goal.match_id}/live/events/${goal.id}`,
      { method: 'DELETE' }
    );
    await load();
  } catch (err) {
    tell(err.message || 'Could not delete the goal.', 'danger');
  }
};

watch(filters, load);
onMounted(() =>
  Promise.all([load(), loadSeasons(), loadAgeGroups(), loadMatchTypes()])
);
</script>
