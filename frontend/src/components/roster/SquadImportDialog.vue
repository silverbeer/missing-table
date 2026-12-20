<template>
  <AdminRecordDialog
    title="Bulk Import Players"
    save-label="Import Players"
    :saving="saving"
    :disabled="!text.trim()"
    :error="error"
    data-testid="bulk-import-dialog"
    @save="save"
    @close="$emit('close')"
  >
    <p class="text-sm text-fg-muted">
      One player per line: a shirt number, optionally followed by last and first
      name (e.g. <code>7, Smith, Gabe</code>). Names can be added later.
    </p>
    <AppField
      label="Age Group"
      for="squad-import-age"
      hint="Shirt numbers are unique within an age group, so umbrella clubs can reuse numbers across squads."
    >
      <AppSelect
        id="squad-import-age"
        v-model="age"
        class="w-full"
        data-testid="bulk-import-age-group"
      >
        <option :value="null">No age group</option>
        <option v-for="ag in ageGroups" :key="ag.id" :value="ag.id">
          {{ ag.name }}
        </option>
      </AppSelect>
    </AppField>
    <AppField label="Players" for="squad-import-text">
      <AppInput
        id="squad-import-text"
        v-model="text"
        multiline
        rows="8"
        placeholder="1&#10;7, Smith, Gabe&#10;10, Jones&#10;11&#10;23"
        data-testid="bulk-import-textarea"
      />
    </AppField>
  </AdminRecordDialog>
</template>

<script setup>
import { ref } from 'vue';
import AdminRecordDialog from '@/components/admin/AdminRecordDialog.vue';
import AppField from '@/components/ui/AppField.vue';
import AppInput from '@/components/ui/AppInput.vue';
import AppSelect from '@/components/ui/AppSelect.vue';
import { getApiBaseUrl } from '@/config/api';
import { useAuthStore } from '@/stores/auth';
import { parseSquadList } from '@/utils/squad';

/** Paste a whole squad (SB-2254). Emits `saved` with { created, skipped }. */
const props = defineProps({
  teamId: { type: Number, required: true },
  seasonId: { type: Number, required: true },
  ageGroupId: { type: Number, default: null },
  ageGroups: { type: Array, required: true },
});
const emit = defineEmits(['saved', 'close']);

const authStore = useAuthStore();
const age = ref(props.ageGroupId);
const text = ref('');
const saving = ref(false);
const error = ref('');

const save = async () => {
  const { players, unread } = parseSquadList(text.value);
  error.value = unread.length
    ? `Not a shirt number from 1 to 99, or there twice: ${unread.join(' · ')}. Change or remove, then import.`
    : '';
  if (error.value) return;
  saving.value = true;
  try {
    const answer = await authStore.apiRequest(
      `${getApiBaseUrl()}/api/teams/${props.teamId}/roster/bulk`,
      {
        method: 'POST',
        body: JSON.stringify({
          season_id: props.seasonId,
          age_group_id: age.value,
          players,
        }),
      }
    );
    emit('saved', {
      created: answer?.created_count || 0,
      skipped: answer?.skipped_count || 0,
    });
  } catch (err) {
    error.value = err.message || 'Could not import the players.';
  } finally {
    saving.value = false;
  }
};
</script>
