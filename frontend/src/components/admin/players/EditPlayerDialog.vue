<template>
  <AdminRecordDialog
    title="Edit Player"
    :saving="saving"
    :error="error"
    @save="save"
    @close="$emit('close')"
  >
    <AppField label="Display Name" for="player-name">
      <AppInput id="player-name" v-model="form.display_name" />
    </AppField>
    <AppField label="Shirt Number" for="player-number" optional>
      <AppInput
        id="player-number"
        v-model="form.player_number"
        type="number"
        min="1"
        max="99"
      />
    </AppField>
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
import { parsePositions } from '@/constants/positions';
import { useAuthStore } from '@/stores/auth';
import AdminRecordDialog from '../AdminRecordDialog.vue';

/** A player with an account: their name, number and positions (SB-2253). */
const props = defineProps({ player: { type: Object, required: true } });
const emit = defineEmits(['saved', 'close']);

const authStore = useAuthStore();
const form = ref({
  display_name: props.player.display_name || '',
  player_number: props.player.player_number || null,
  // user_profiles.positions is a TEXT column returned as a JSON string
  positions: parsePositions(props.player.positions),
});
const saving = ref(false);
const error = ref('');

const save = async () => {
  saving.value = true;
  error.value = '';
  try {
    await authStore.apiRequest(
      `${getApiBaseUrl()}/api/admin/players/${props.player.id}`,
      {
        method: 'PUT',
        body: JSON.stringify({
          ...form.value,
          player_number: form.value.player_number || null,
        }),
      }
    );
    emit('saved');
  } catch (err) {
    error.value = err.message || 'Could not save the player.';
  } finally {
    saving.value = false;
  }
};
</script>
