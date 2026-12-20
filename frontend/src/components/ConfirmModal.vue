<template>
  <ModalOverlay
    v-if="show"
    :label="title"
    align="center"
    max-width="max-w-[480px]"
    @close="$emit('cancel')"
  >
    <div class="p-6">
      <div class="mb-4 flex items-start gap-4">
        <div
          :class="[
            'flex h-10 w-10 shrink-0 items-center justify-center rounded-full',
            TINTS[variant],
          ]"
        >
          <svg
            class="h-6 w-6"
            fill="none"
            stroke="currentColor"
            viewBox="0 0 24 24"
            aria-hidden="true"
          >
            <path
              stroke-linecap="round"
              stroke-linejoin="round"
              stroke-width="2"
              :d="variant === 'info' ? INFO : TRIANGLE"
            />
          </svg>
        </div>
        <div class="min-w-0">
          <h3 class="text-lg font-semibold text-fg">{{ title }}</h3>
          <p v-if="message" class="mt-1 text-sm text-fg-muted">{{ message }}</p>
        </div>
      </div>

      <div v-if="$slots.default" class="mb-4"><slot /></div>

      <div class="flex justify-end gap-3">
        <AppButton @click="$emit('cancel')">{{ cancelText }}</AppButton>
        <AppButton
          :variant="variant === 'danger' ? 'danger' : 'primary'"
          :disabled="loading"
          @click="$emit('confirm')"
        >
          {{ loading ? loadingText : confirmText }}
        </AppButton>
      </div>
    </div>
  </ModalOverlay>
</template>

<script setup>
import AppButton from './ui/AppButton.vue';
import ModalOverlay from './ui/ModalOverlay.vue';

/** "Are you sure?" `danger` is for what cannot be undone. */
const TRIANGLE =
  'M12 9v2m0 4h.01m-6.938 4h13.856c1.54 0 2.502-1.667 1.732-3L13.732 4c-.77-1.333-2.694-1.333-3.464 0L3.34 16c-.77 1.333.192 3 1.732 3z';
const INFO = 'M13 16h-1v-4h-1m1-4h.01M21 12a9 9 0 11-18 0 9 9 0 0118 0z';
const TINTS = {
  info: 'bg-brand-400/15 text-brand-500 dark:text-brand-300',
  warning: 'bg-warning/15 text-warning',
  danger: 'bg-danger/15 text-danger',
};

defineOptions({ name: 'ConfirmModal' });
defineProps({
  show: { type: Boolean, default: false },
  title: { type: String, default: 'Confirm Action' },
  message: { type: String, default: '' },
  confirmText: { type: String, default: 'Confirm' },
  cancelText: { type: String, default: 'Cancel' },
  loadingText: { type: String, default: 'Processing...' },
  loading: { type: Boolean, default: false },
  variant: {
    type: String,
    default: 'info',
    validator: value => ['info', 'warning', 'danger'].includes(value),
  },
});
defineEmits(['confirm', 'cancel']);
</script>
