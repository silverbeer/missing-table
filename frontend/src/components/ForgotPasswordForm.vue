<template>
  <AuthPanel :title="sent ? 'Check Your Email' : 'Forgot Password'">
    <form v-if="!sent" class="space-y-4" @submit.prevent="submitIdentifier">
      <p class="text-sm text-fg-muted">
        Enter your username or email address and we'll send you a reset link.
      </p>
      <AppField label="Username or Email:" for="fp-identifier">
        <AppInput
          id="fp-identifier"
          v-model="identifier"
          type="text"
          required
          :disabled="authStore.state.loading"
          placeholder="Your username or email"
          data-testid="fp-identifier-input"
        />
      </AppField>
      <AppNotice v-if="authStore.state.error">
        {{ authStore.state.error }}
      </AppNotice>
      <AppButton
        type="submit"
        variant="primary"
        class="w-full"
        :disabled="authStore.state.loading"
      >
        {{ authStore.state.loading ? 'Sending…' : 'Send Reset Link' }}
      </AppButton>
    </form>

    <div v-else class="space-y-4 text-sm text-fg-muted">
      <p>
        If an account exists for <strong>{{ identifier }}</strong>, a password
        reset link has been sent. The link expires in 1 hour.
      </p>
      <p>
        Didn't receive it? Check your spam folder. If your account has no email
        address on file, ask your club admin to add one — then try again.
      </p>
    </div>

    <template #footer>
      <AppButton variant="quiet" @click="$emit('back-to-login')">
        ← Back to Login
      </AppButton>
    </template>
  </AuthPanel>
</template>

<script setup>
import { ref } from 'vue';
import { useAuthStore } from '@/stores/auth';
import AppButton from '@/components/ui/AppButton.vue';
import AppField from '@/components/ui/AppField.vue';
import AppInput from '@/components/ui/AppInput.vue';
import AppNotice from '@/components/ui/AppNotice.vue';
import AuthPanel from '@/components/auth/AuthPanel.vue';

defineEmits(['back-to-login']);

const authStore = useAuthStore();
const identifier = ref('');
const sent = ref(false);

const submitIdentifier = async () => {
  authStore.clearError();
  const result = await authStore.requestPasswordReset(identifier.value);
  if (result.success) sent.value = true;
};
</script>
