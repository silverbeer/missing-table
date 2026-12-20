<template>
  <AdminRecordDialog
    title="Change Shirt Number"
    max-width="max-w-[400px]"
    save-label="Change Number"
    :saving="saving"
    :error="error"
    @save="save"
    @close="$emit('close')"
  >
    <p class="text-sm text-fg-muted">
      Current: #{{ player.jersey_number }} ({{ player.display_name }})
    </p>
    <AppField label="New Number" for="squad-new-number">
      <AppInput
        id="squad-new-number"
        v-model="number"
        type="number"
        min="1"
        max="99"
        required
        data-testid="new-jersey-number-input"
      />
    </AppField>
  </AdminRecordDialog>
</template>

<script setup>
import { ref } from 'vue';
import AdminRecordDialog from '@/components/admin/AdminRecordDialog.vue';
import AppField from '@/components/ui/AppField.vue';
import AppInput from '@/components/ui/AppInput.vue';
import { getApiBaseUrl } from '@/config/api';
import { useAuthStore } from '@/stores/auth';

const props = defineProps({
  teamId: { type: Number, required: true },
  player: { type: Object, required: true },
});
const emit = defineEmits(['saved', 'close']);

const authStore = useAuthStore();
const number = ref(props.player.jersey_number);
const saving = ref(false);
const error = ref('');

const save = async () => {
  saving.value = true;
  error.value = '';
  try {
    await authStore.apiRequest(
      `${getApiBaseUrl()}/api/teams/${props.teamId}/roster/${props.player.id}/number`,
      { method: 'PUT', body: JSON.stringify({ new_number: number.value }) }
    );
    emit('saved');
  } catch (err) {
    error.value = err.message || 'Could not change the shirt number.';
  } finally {
    saving.value = false;
  }
};
</script>
