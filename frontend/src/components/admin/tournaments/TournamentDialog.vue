<template>
  <AdminRecordDialog
    :title="tournament ? 'Edit Tournament' : 'New Tournament'"
    max-width="max-w-[560px]"
    :save-label="savedId ? 'Update' : 'Create'"
    :saving="saving"
    :error="error"
    @save="save"
    @close="$emit('close')"
  >
    <AppField label="Name" for="tournament-name">
      <AppInput
        id="tournament-name"
        v-model="form.name"
        required
        placeholder="e.g. 2026 Generation adidas Cup"
      />
    </AppField>
    <AppField label="Season" for="tournament-season">
      <AppSelect
        id="tournament-season"
        v-model="form.season_id"
        class="w-full"
        required
        data-testid="tournament-form-season"
      >
        <option :value="null" disabled>Select a season</option>
        <option v-for="s in seasons" :key="s.id" :value="s.id">
          {{ s.name }}
        </option>
      </AppSelect>
    </AppField>
    <div class="grid grid-cols-2 gap-4">
      <AppField label="Start Date" for="tournament-start">
        <AppInput
          id="tournament-start"
          v-model="form.start_date"
          type="date"
          required
        />
      </AppField>
      <AppField label="End Date" for="tournament-end" optional>
        <AppInput id="tournament-end" v-model="form.end_date" type="date" />
      </AppField>
    </div>
    <AppField label="Location" for="tournament-location" optional>
      <AppInput
        id="tournament-location"
        v-model="form.location"
        placeholder="e.g. IMG Academy, Bradenton FL"
      />
    </AppField>
    <fieldset>
      <legend class="text-sm font-semibold">Age Groups</legend>
      <div class="flex flex-wrap gap-x-5">
        <AppCheck
          v-for="ag in ageGroups"
          :key="ag.id"
          v-model="form.age_group_ids"
          :value="ag.id"
          >{{ ag.name }}</AppCheck
        >
      </div>
    </fieldset>
    <AppField label="Description" for="tournament-description" optional>
      <AppInput
        id="tournament-description"
        v-model="form.description"
        multiline
        rows="2"
        placeholder="Notes about format, teams, etc."
      />
    </AppField>
    <AnnouncementLines v-model="form.announcements" />
    <LogoPicker
      v-model="logo"
      label="Logo"
      :url="tournament?.logo_url || ''"
      :disabled="saving"
      hint="PNG, square, transparent background, max 2MB. Upload just the shield, not the wordmark: the logo shows small, next to the tournament name, on light and dark pages."
    />
    <AppCheck v-model="form.is_active">Visible to fans (active)</AppCheck>

    <template v-if="tournament" #after>
      <InstagramTagsEditor kind="tournaments" :entity-id="tournament.id" />
    </template>
  </AdminRecordDialog>
</template>

<script setup>
import { ref } from 'vue';
import AppCheck from '@/components/ui/AppCheck.vue';
import AppField from '@/components/ui/AppField.vue';
import AppInput from '@/components/ui/AppInput.vue';
import AppSelect from '@/components/ui/AppSelect.vue';
import { getApiBaseUrl } from '@/config/api';
import { useAuthStore } from '@/stores/auth';
import { tournamentForm, tournamentPayload } from '@/utils/adminTournaments';
import AdminRecordDialog from '../AdminRecordDialog.vue';
import InstagramTagsEditor from '../InstagramTagsEditor.vue';
import LogoPicker from '../LogoPicker.vue';
import AnnouncementLines from './AnnouncementLines.vue';

/** Add a tournament, or edit one (SB-2264). */
const props = defineProps({
  tournament: { type: Object, default: null },
  seasons: { type: Array, required: true },
  ageGroups: { type: Array, required: true },
});
const emit = defineEmits(['saved', 'close']);

const authStore = useAuthStore();
const url = `${getApiBaseUrl()}/api/admin/tournaments`;
const form = ref(tournamentForm(props.tournament, props.seasons));
const logo = ref(null);
const saving = ref(false);
const error = ref('');
// Set once a new one exists: when its logo then fails, saving again updates it
// rather than adding a second.
const savedId = ref(props.tournament?.id ?? null);

const save = async () => {
  saving.value = true;
  error.value = '';
  try {
    const answer = await authStore.apiRequest(
      savedId.value ? `${url}/${savedId.value}` : url,
      {
        method: savedId.value ? 'PUT' : 'POST',
        body: JSON.stringify(tournamentPayload(form.value)),
      }
    );
    savedId.value ??= answer?.id;
    if (logo.value) {
      const body = new FormData();
      body.append('file', logo.value);
      await authStore.apiRequest(`${url}/${savedId.value}/logo`, {
        method: 'POST',
        body,
      });
    }
    emit('saved');
  } catch (err) {
    error.value = err.message || 'Could not save the tournament.';
  } finally {
    saving.value = false;
  }
};
</script>
