<template>
  <AppDialog title="Send test rejection email" @close="emit('close')">
    <form
      :id="`${uid}-form`"
      class="space-y-4"
      data-testid="test-rejection-form"
      @submit.prevent="send"
    >
      <AppField
        label="Send the rejection email to which address?"
        :for="`${uid}-email`"
      >
        <AppInput
          :id="`${uid}-email`"
          v-model="email"
          type="email"
          required
          data-testid="test-rejection-to"
        />
      </AppField>
      <AppField label="Name to greet in the email" :for="`${uid}-name`">
        <AppInput
          :id="`${uid}-name`"
          v-model="name"
          data-testid="test-rejection-name"
        />
      </AppField>
      <AppNotice v-if="error">{{ error }}</AppNotice>
    </form>
    <template #footer>
      <AppButton @click="emit('close')">Cancel</AppButton>
      <AppButton
        type="submit"
        :form="`${uid}-form`"
        variant="primary"
        :disabled="sending"
      >
        {{ sending ? 'Sending…' : 'Send' }}
      </AppButton>
    </template>
  </AppDialog>
</template>

<script setup>
import { ref, useId } from 'vue';
import AppButton from '@/components/ui/AppButton.vue';
import AppDialog from '@/components/ui/AppDialog.vue';
import AppField from '@/components/ui/AppField.vue';
import AppInput from '@/components/ui/AppInput.vue';
import AppNotice from '@/components/ui/AppNotice.vue';
import { tell } from '@/composables/useMessages';
import { getApiBaseUrl } from '@/config/api';
import { useAuthStore } from '@/stores/auth';

/** See the email Reject sends before a real one (SB-1407). Touches no request. */
const emit = defineEmits(['close']);

const authStore = useAuthStore();
const uid = useId();
const email = ref('');
const name = ref('Test User');
const sending = ref(false);
const error = ref('');

const send = async () => {
  sending.value = true;
  error.value = '';
  try {
    await authStore.apiRequest(
      `${getApiBaseUrl()}/api/invite-requests/test-rejection-email`,
      {
        method: 'POST',
        body: JSON.stringify({
          to_email: email.value,
          name: name.value || 'Test User',
        }),
      }
    );
    tell(`Sent — check ${email.value}.`);
    emit('close');
  } catch (err) {
    error.value = `Failed to send: ${err.message}`;
  } finally {
    sending.value = false;
  }
};
</script>
