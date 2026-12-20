<template>
  <AppDialog
    :title="`Delete ${user.username}?`"
    data-testid="delete-dialog"
    @close="emit('close')"
  >
    <p v-if="!preflight && !error" class="text-sm text-fg-muted" role="status">
      Checking what this would delete…
    </p>
    <AppNotice v-else-if="preflight?.refusal" data-testid="delete-refusal">{{
      preflight.refusal
    }}</AppNotice>
    <template v-else-if="preflight">
      <p class="text-sm text-fg-muted">This cannot be undone.</p>
      <!-- The counts are the point: squad history is typed in by people and
           nobody can reconstruct it. -->
      <AppNotice
        v-if="preflight.destroys?.length"
        data-testid="delete-destroys"
      >
        <p class="font-semibold">Also deleted</p>
        <ul class="mt-1">
          <li v-for="item in preflight.destroys" :key="item.what">
            {{ item.count }} {{ item.what }}
          </li>
        </ul>
      </AppNotice>
      <p
        v-if="preflight.orphans?.length"
        class="text-xs text-fg-muted"
        data-testid="delete-orphans"
      >
        Kept, but no longer attributed to anyone:
        {{ preflight.orphans.map(o => `${o.count} ${o.what}`).join(', ') }}
      </p>
      <AppField :label="`Type ${user.username} to confirm`" :for="uid">
        <AppInput
          :id="uid"
          v-model="typed"
          autocomplete="off"
          data-testid="delete-confirm-input"
        />
      </AppField>
    </template>
    <AppNotice v-if="error" data-testid="delete-error">{{ error }}</AppNotice>

    <template #footer>
      <AppButton data-testid="delete-cancel" @click="emit('close')">
        Cancel
      </AppButton>
      <AppButton
        variant="danger"
        data-testid="delete-confirm"
        :disabled="!canDelete"
        @click="remove"
      >
        {{ deleting ? 'Deleting…' : 'Delete' }}
      </AppButton>
    </template>
  </AppDialog>
</template>

<script setup>
import { computed, onMounted, ref, useId } from 'vue';
import AppButton from '@/components/ui/AppButton.vue';
import AppDialog from '@/components/ui/AppDialog.vue';
import AppField from '@/components/ui/AppField.vue';
import AppInput from '@/components/ui/AppInput.vue';
import AppNotice from '@/components/ui/AppNotice.vue';
import { getApiBaseUrl } from '@/config/api';
import { useAuthStore } from '@/stores/auth';

/**
 * Delete an account by typing its username (SB-1132). What else would go is
 * fetched first: agreeing to an unknown is worse than no button at all.
 */
const props = defineProps({ user: { type: Object, required: true } });
const emit = defineEmits(['close', 'deleted']);

const authStore = useAuthStore();
const uid = useId();
const url = `${getApiBaseUrl()}/api/auth/users/${props.user.id}`;
const preflight = ref(null);
const typed = ref('');
const error = ref('');
const deleting = ref(false);

const canDelete = computed(
  () =>
    !deleting.value &&
    !!preflight.value &&
    !preflight.value.refusal &&
    typed.value.trim() === props.user.username
);

onMounted(async () => {
  try {
    preflight.value = await authStore.apiRequest(`${url}/delete-preflight`);
  } catch (err) {
    error.value = err.message || 'Could not check what this would delete.';
  }
});

const remove = async () => {
  deleting.value = true;
  error.value = '';
  try {
    await authStore.apiRequest(url, { method: 'DELETE' });
    emit('deleted');
  } catch (err) {
    // A refusal (own account, last admin) is the sentence the admin must read.
    error.value = err.message || 'Failed to delete';
  } finally {
    deleting.value = false;
  }
};
</script>
