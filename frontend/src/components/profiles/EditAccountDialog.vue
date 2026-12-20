<template>
  <AppDialog title="Edit Profile" @close="emit('close')">
    <AppField label="Display Name" :for="`${uid}-name`">
      <AppInput
        :id="`${uid}-name`"
        v-model="form.display_name"
        type="text"
        placeholder="Your display name"
      />
    </AppField>
    <AppField label="Email" :for="`${uid}-email`">
      <AppInput
        :id="`${uid}-email`"
        v-model="form.email"
        type="email"
        placeholder="your@email.com"
      />
    </AppField>
    <AppNotice v-if="error">{{ error }}</AppNotice>
    <template #footer>
      <AppButton @click="emit('close')">Cancel</AppButton>
      <AppButton variant="primary" :disabled="saving" @click="save">
        {{ saving ? 'Saving...' : 'Save Changes' }}
      </AppButton>
    </template>
  </AppDialog>
</template>

<script setup>
import { reactive, ref, useId } from 'vue';
import { getApiBaseUrl } from '@/config/api';
import { useAuthStore } from '@/stores/auth';
import { isEmail } from '@/utils/email';
import AppButton from '@/components/ui/AppButton.vue';
import AppDialog from '@/components/ui/AppDialog.vue';
import AppField from '@/components/ui/AppField.vue';
import AppInput from '@/components/ui/AppInput.vue';
import AppNotice from '@/components/ui/AppNotice.vue';

/** Your own name and email. */
const emit = defineEmits(['close']);

const authStore = useAuthStore();
const uid = useId();
const form = reactive({
  display_name: authStore.state.profile?.display_name || '',
  email: authStore.state.profile?.email || '',
});
const saving = ref(false);
const error = ref('');

const save = async () => {
  error.value = '';
  if (form.email.trim() && !isEmail(form.email.trim())) {
    error.value = 'Please enter a valid email address';
    return;
  }
  saving.value = true;
  try {
    await authStore.apiRequest(`${getApiBaseUrl()}/api/auth/profile`, {
      method: 'PUT',
      body: JSON.stringify({
        email: form.email.trim(),
        // Nobody goes nameless: an empty name leaves the old one.
        ...(form.display_name.trim() && {
          display_name: form.display_name.trim(),
        }),
      }),
    });
    await authStore.fetchProfile();
    emit('close');
  } catch (err) {
    console.error('Error saving profile:', err);
    error.value = err.message || 'Could not save. Please try again.';
  } finally {
    saving.value = false;
  }
};
</script>
