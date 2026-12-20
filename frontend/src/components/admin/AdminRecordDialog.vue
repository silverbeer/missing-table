<template>
  <AppDialog :title="title" :max-width="maxWidth" @close="$emit('close')">
    <form :id="formId" class="space-y-4" @submit.prevent="$emit('save')">
      <slot />
    </form>
    <AppNotice v-if="error" data-testid="record-error">{{ error }}</AppNotice>
    <slot name="after" />
    <template #footer>
      <slot name="footer" />
      <AppButton data-testid="record-cancel" @click="$emit('close')"
        >Cancel</AppButton
      >
      <AppButton
        variant="primary"
        type="submit"
        :form="formId"
        :disabled="saving || disabled"
        data-testid="record-save"
        >{{ saving ? 'Saving…' : saveLabel }}</AppButton
      >
    </template>
  </AppDialog>
</template>

<script setup>
import { useId } from 'vue';
import AppButton from '@/components/ui/AppButton.vue';
import AppDialog from '@/components/ui/AppDialog.vue';
import AppNotice from '@/components/ui/AppNotice.vue';

/**
 * Add or edit one thing (SB-2253): the fields go in the slot. `after` is for
 * what saves by itself, outside the form; `footer` for a button beside Cancel.
 */
defineProps({
  title: { type: String, required: true },
  maxWidth: { type: String, default: undefined },
  saving: { type: Boolean, default: false },
  disabled: { type: Boolean, default: false },
  saveLabel: { type: String, default: 'Save' },
  error: { type: String, default: '' },
});
defineEmits(['save', 'close']);
const formId = useId();
</script>
