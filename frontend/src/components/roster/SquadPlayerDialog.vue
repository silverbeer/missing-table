<template>
  <AdminRecordDialog
    :title="player ? `Edit Player #${player.jersey_number}` : 'Add Player'"
    :save-label="player ? 'Save Changes' : 'Add Player'"
    :saving="saving"
    :error="error"
    data-testid="squad-player-dialog"
    @save="save"
    @close="$emit('close')"
  >
    <AppField v-if="!player" label="Shirt Number" for="squad-number">
      <AppInput
        id="squad-number"
        v-model="form.jersey_number"
        type="number"
        min="1"
        max="99"
        required
        placeholder="1-99"
        data-testid="jersey-number-input"
      />
    </AppField>
    <div class="grid gap-4 sm:grid-cols-2">
      <AppField label="First Name" for="squad-first" optional>
        <AppInput
          id="squad-first"
          v-model="form.first_name"
          maxlength="100"
          data-testid="first-name-input"
        />
      </AppField>
      <AppField label="Last Name" for="squad-last" optional>
        <AppInput
          id="squad-last"
          v-model="form.last_name"
          maxlength="100"
          data-testid="last-name-input"
        />
      </AppField>
    </div>
    <AppField v-if="!player" label="Age Group" for="squad-age">
      <AppSelect
        id="squad-age"
        v-model="form.age_group_id"
        class="w-full"
        data-testid="add-player-age-group"
      >
        <option :value="null">No age group</option>
        <option v-for="ag in ageGroups" :key="ag.id" :value="ag.id">
          {{ ag.name }}
        </option>
      </AppSelect>
    </AppField>
    <div>
      <p class="mb-1 text-sm font-semibold">Positions</p>
      <PositionPicker v-model="form.positions" />
    </div>
  </AdminRecordDialog>
</template>

<script setup>
import { ref } from 'vue';
import AdminRecordDialog from '@/components/admin/AdminRecordDialog.vue';
import PositionPicker from '@/components/shared/PositionPicker.vue';
import AppField from '@/components/ui/AppField.vue';
import AppInput from '@/components/ui/AppInput.vue';
import AppSelect from '@/components/ui/AppSelect.vue';
import { getApiBaseUrl } from '@/config/api';
import { useAuthStore } from '@/stores/auth';

/** Put a player in a squad, or change their name and positions (SB-2254). */
const props = defineProps({
  teamId: { type: Number, required: true },
  player: { type: Object, default: null },
  // For a new one:
  seasonId: { type: Number, required: true },
  ageGroupId: { type: Number, default: null },
  ageGroups: { type: Array, required: true },
});
const emit = defineEmits(['saved', 'close']);

const authStore = useAuthStore();
const form = ref({
  jersey_number: null,
  first_name: props.player?.first_name || '',
  last_name: props.player?.last_name || '',
  positions: [...(props.player?.positions || [])],
  age_group_id: props.ageGroupId,
});
const saving = ref(false);
const error = ref('');

const save = async () => {
  saving.value = true;
  error.value = '';
  const { first_name, last_name, positions, ...rest } = form.value;
  const url = `${getApiBaseUrl()}/api/teams/${props.teamId}/roster`;
  try {
    if (props.player)
      // Empty means clear it here; null would mean "keep what is there".
      await authStore.apiRequest(`${url}/${props.player.id}`, {
        method: 'PUT',
        body: JSON.stringify({ first_name, last_name, positions }),
      });
    else
      await authStore.apiRequest(url, {
        method: 'POST',
        body: JSON.stringify({
          ...rest,
          season_id: props.seasonId,
          first_name: first_name || null,
          last_name: last_name || null,
          positions: positions.length ? positions : null,
        }),
      });
    emit('saved');
  } catch (err) {
    error.value = err.message || 'Could not save the player.';
  } finally {
    saving.value = false;
  }
};
</script>
