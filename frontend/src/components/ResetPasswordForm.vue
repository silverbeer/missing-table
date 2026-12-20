<template>
  <AuthPanel :title="success ? 'Password Updated' : 'Set New Password'">
    <form v-if="!success" class="space-y-4" @submit.prevent="handleSubmit">
      <AppField label="New Password:" for="rp-password">
        <PasswordInput
          id="rp-password"
          v-model="newPassword"
          testid="rp-password-input"
          :disabled="authStore.state.loading"
          :placeholder="`At least ${MIN_PASSWORD_LENGTH} characters`"
          autocomplete="new-password"
          show-policy
        />
      </AppField>
      <AppField label="Confirm Password:" for="rp-confirm">
        <PasswordInput
          id="rp-confirm"
          v-model="confirmPassword"
          testid="rp-confirm-input"
          :disabled="authStore.state.loading"
          placeholder="Re-enter your password"
          autocomplete="new-password"
        />
      </AppField>
      <AppNotice v-if="mismatchError">Passwords do not match.</AppNotice>
      <AppNotice v-if="authStore.state.error">
        {{ authStore.state.error }}
      </AppNotice>
      <AppButton
        type="submit"
        variant="primary"
        class="w-full"
        :disabled="authStore.state.loading"
      >
        {{ authStore.state.loading ? 'Saving…' : 'Save New Password' }}
      </AppButton>
    </form>

    <template v-else>
      <p class="text-sm text-fg-muted">
        Your password has been changed successfully.
      </p>
      <AppButton
        variant="primary"
        class="mt-5 w-full"
        @click="$emit('back-to-login')"
      >
        Go to Login
      </AppButton>
    </template>
  </AuthPanel>
</template>

<script setup>
import { ref } from 'vue';
import { useAuthStore } from '@/stores/auth';
import AppButton from '@/components/ui/AppButton.vue';
import AppField from '@/components/ui/AppField.vue';
import AppNotice from '@/components/ui/AppNotice.vue';
import AuthPanel from '@/components/auth/AuthPanel.vue';
import PasswordInput from '@/components/PasswordInput.vue';
import { MIN_PASSWORD_LENGTH, passwordProblem } from '@/constants/password';

const props = defineProps({
  token: { type: String, required: true },
});
defineEmits(['back-to-login']);

const authStore = useAuthStore();
const newPassword = ref('');
const confirmPassword = ref('');
const mismatchError = ref(false);
const success = ref(false);

const handleSubmit = async () => {
  mismatchError.value = false;
  authStore.clearError();

  // Checked here, not by a native `minlength`, so the reason shows
  // inline instead of in a browser tooltip (SB-2080).
  const problem = passwordProblem(newPassword.value);
  if (problem) {
    authStore.setError(problem);
    return;
  }

  if (newPassword.value !== confirmPassword.value) {
    mismatchError.value = true;
    return;
  }

  const result = await authStore.resetPassword(props.token, newPassword.value);
  if (result.success) {
    success.value = true;
  }
};
</script>
