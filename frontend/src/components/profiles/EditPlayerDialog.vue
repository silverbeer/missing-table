<template>
  <AppDialog title="Edit Profile" @close="emit('close')">
    <AppField
      v-for="field in TEXT_FIELDS"
      :key="field.key"
      :label="field.label"
      :for="`${uid}-${field.key}`"
    >
      <AppInput
        :id="`${uid}-${field.key}`"
        v-model="form[field.key]"
        :placeholder="field.placeholder"
      />
    </AppField>
    <AppField label="Shirt Number" :for="`${uid}-number`">
      <AppInput
        :id="`${uid}-number`"
        :model-value="profile.player_number || '—'"
        disabled
      />
      <p class="mt-1 text-xs text-fg-muted">Set by team manager</p>
    </AppField>
    <div role="group" aria-label="Positions">
      <p class="mb-1 text-sm font-semibold">Positions</p>
      <PositionPicker v-model="positions" />
      <p class="mt-1 text-xs text-fg-muted">First position is your primary</p>
    </div>
    <AppNotice v-if="error">{{ error }}</AppNotice>
    <template #footer>
      <AppButton variant="primary" :disabled="saving" @click="save">
        {{ saving ? 'Saving...' : 'Done' }}
      </AppButton>
    </template>
  </AppDialog>
</template>

<script setup>
import { reactive, ref, useId } from 'vue';
import { getApiBaseUrl } from '@/config/api';
import { useAuthStore } from '@/stores/auth';
import { parsePositions } from '@/utils/playerProfile';
import PositionPicker from '@/components/shared/PositionPicker.vue';
import AppButton from '@/components/ui/AppButton.vue';
import AppDialog from '@/components/ui/AppDialog.vue';
import AppField from '@/components/ui/AppField.vue';
import AppInput from '@/components/ui/AppInput.vue';
import AppNotice from '@/components/ui/AppNotice.vue';

/** A player's own details. The shirt number belongs to the team manager. */
const emit = defineEmits(['close']);

// `account` fields are saved by the route every role has.
const TEXT_FIELDS = [
  { key: 'first_name', label: 'First Name', placeholder: 'Your first name' },
  { key: 'last_name', label: 'Last Name', placeholder: 'Your last name' },
  { key: 'hometown', label: 'Hometown', placeholder: 'City, State' },
  {
    key: 'display_name',
    label: 'Display Name (be creative! Add emojis, nicknames)',
    placeholder: 'Your display name',
    account: true,
  },
  {
    key: 'telegram_handle',
    label: 'Telegram Handle',
    placeholder: '@yourusername',
    account: true,
  },
  {
    key: 'discord_handle',
    label: 'Discord Username',
    placeholder: 'username',
    account: true,
  },
];

const authStore = useAuthStore();
const uid = useId();
const { profile } = authStore.state;
const before = key => profile[key] || '';
const form = reactive(
  Object.fromEntries(TEXT_FIELDS.map(({ key }) => [key, before(key)]))
);
const positions = ref([...parsePositions(profile.positions)]);
const saving = ref(false);
const error = ref('');

// '' clears a field; the API reads null as "not sent". An empty display name
// keeps the old one.
const changed = account =>
  Object.fromEntries(
    TEXT_FIELDS.filter(f => !!f.account === account)
      .map(({ key }) => [key, form[key].trim()])
      .filter(([key, value]) => value !== before(key))
      .filter(([key, value]) => value || key !== 'display_name')
  );

const put = (path, body) =>
  Object.keys(body).length > 0 &&
  authStore.apiRequest(`${getApiBaseUrl()}/api/auth/${path}`, {
    method: 'PUT',
    body: JSON.stringify(body),
  });

const save = async () => {
  saving.value = true;
  error.value = '';
  try {
    const details = changed(false);
    if (
      JSON.stringify(positions.value) !==
      JSON.stringify(parsePositions(profile.positions))
    ) {
      details.positions = positions.value;
    }
    await put('profile/customization', details);
    await put('profile', changed(true));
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
