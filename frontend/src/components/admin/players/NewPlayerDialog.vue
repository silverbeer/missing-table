<template>
  <AdminRecordDialog
    title="Add Player"
    max-width="max-w-[600px]"
    save-label="Add Player"
    :saving="saving"
    :error="error"
    data-testid="admin-add-player-modal"
    @save="save"
    @close="$emit('close')"
  >
    <p class="text-sm text-fg-muted">
      Creates a squad entry — no account needed. The player can claim it later
      via an invite with their shirt number.
    </p>
    <TeamSeasonFields
      v-model="form"
      :teams="teams"
      :seasons="seasons"
      :age-groups="ageGroups"
      no-age="No age group"
      shirt-required
    />
    <div class="grid grid-cols-2 gap-4">
      <AppField label="First Name" for="player-first" optional>
        <AppInput id="player-first" v-model="form.first_name" maxlength="100" />
      </AppField>
      <AppField label="Last Name" for="player-last" optional>
        <AppInput id="player-last" v-model="form.last_name" maxlength="100" />
      </AppField>
    </div>
    <div>
      <p class="mb-1 text-sm font-semibold">Positions</p>
      <PositionPicker v-model="form.positions" />
    </div>
  </AdminRecordDialog>
</template>

<script setup>
import { ref } from 'vue';
import PositionPicker from '@/components/shared/PositionPicker.vue';
import AppField from '@/components/ui/AppField.vue';
import AppInput from '@/components/ui/AppInput.vue';
import { getApiBaseUrl } from '@/config/api';
import { useAuthStore } from '@/stores/auth';
import AdminRecordDialog from '../AdminRecordDialog.vue';
import TeamSeasonFields from './TeamSeasonFields.vue';

/** Put a player without an account in a squad (SB-2253). */
const props = defineProps({
  teams: { type: Array, required: true },
  // The team the list is filtered on, to start from.
  teamId: { type: Number, default: null },
  seasons: { type: Array, required: true },
  ageGroups: { type: Array, required: true },
});
const emit = defineEmits(['saved', 'close']);

const authStore = useAuthStore();
const form = ref({
  team_id: props.teamId,
  season_id: null,
  age_group_id: null,
  jersey_number: null,
  first_name: '',
  last_name: '',
  positions: [],
});
const saving = ref(false);
const error = ref('');

const save = async () => {
  saving.value = true;
  error.value = '';
  const { team_id, first_name, last_name, positions, ...rest } = form.value;
  try {
    await authStore.apiRequest(
      `${getApiBaseUrl()}/api/teams/${team_id}/roster`,
      {
        method: 'POST',
        body: JSON.stringify({
          ...rest,
          first_name: first_name || null,
          last_name: last_name || null,
          positions: positions.length ? positions : null,
        }),
      }
    );
    emit('saved');
  } catch (err) {
    error.value = err.message || 'Could not add the player.';
  } finally {
    saving.value = false;
  }
};
</script>
