<template>
  <AppDialog title="Edit User" @close="emit('close')">
    <AppField label="Display Name" :for="`${uid}-name`">
      <AppInput
        :id="`${uid}-name`"
        v-model="form.display_name"
        placeholder="Display Name"
      />
    </AppField>
    <AppField label="Username" :for="`${uid}-username`">
      <AppInput
        :id="`${uid}-username`"
        v-model="form.username"
        placeholder="username (3-50 chars, letters, numbers, underscores)"
      />
      <p v-if="usernameError" class="mt-1 text-sm text-danger">
        {{ usernameError }}
      </p>
      <p v-else-if="form.username" class="mt-1 text-sm text-fg-muted">
        Login with: {{ form.username }}
      </p>
    </AppField>
    <AppField label="Email (for notifications)" :for="`${uid}-email`">
      <AppInput
        :id="`${uid}-email`"
        v-model="form.email"
        type="email"
        placeholder="email@example.com"
      />
      <p v-if="emailError" class="mt-1 text-sm text-danger">{{ emailError }}</p>
    </AppField>
    <AppNotice v-if="error">{{ error }}</AppNotice>
    <template #footer>
      <AppButton @click="emit('close')">Cancel</AppButton>
      <AppButton
        variant="primary"
        :disabled="saving || !!usernameError || !!emailError"
        @click="save"
      >
        {{ saving ? 'Saving...' : 'Save Changes' }}
      </AppButton>
    </template>
  </AppDialog>
</template>

<script setup>
import { computed, reactive, ref, useId } from 'vue';
import { getApiBaseUrl } from '@/config/api';
import { useAuthStore } from '@/stores/auth';
import { isEmail } from '@/utils/email';
import AppButton from '@/components/ui/AppButton.vue';
import AppDialog from '@/components/ui/AppDialog.vue';
import AppField from '@/components/ui/AppField.vue';
import AppInput from '@/components/ui/AppInput.vue';
import AppNotice from '@/components/ui/AppNotice.vue';

/** An admin changes somebody's name, username or email. */
const props = defineProps({ user: { type: Object, required: true } });
const emit = defineEmits(['close', 'saved']);

const FIELDS = ['display_name', 'username', 'email'];

const authStore = useAuthStore();
const uid = useId();
const form = reactive(
  Object.fromEntries(FIELDS.map(key => [key, props.user[key] || '']))
);
const saving = ref(false);
const error = ref('');

const usernameError = computed(() =>
  form.username.trim() && !/^[a-zA-Z0-9_]{3,50}$/.test(form.username.trim())
    ? 'Username must be 3-50 characters (letters, numbers, underscores only)'
    : ''
);
const emailError = computed(() =>
  form.email.trim() && !isEmail(form.email.trim()) ? 'Invalid email format' : ''
);

const save = async () => {
  saving.value = true;
  error.value = '';
  // Only what changed.
  const changes = Object.fromEntries(
    FIELDS.filter(key => form[key] !== (props.user[key] || '')).map(key => [
      key,
      form[key],
    ])
  );
  try {
    await authStore.apiRequest(`${getApiBaseUrl()}/api/auth/users/profile`, {
      method: 'PUT',
      body: JSON.stringify({ user_id: props.user.id, ...changes }),
    });
    emit('saved');
    emit('close');
  } catch (err) {
    console.error('Error updating user profile:', err);
    error.value = err.message || 'Failed to update user profile';
  } finally {
    saving.value = false;
  }
};
</script>
