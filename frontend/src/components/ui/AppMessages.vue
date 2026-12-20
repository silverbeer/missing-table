<template>
  <ConfirmModal
    v-if="messages.question"
    show
    :title="messages.question.title"
    :message="messages.question.message"
    :confirm-text="messages.question.confirmText"
    :cancel-text="messages.question.cancelText"
    :variant="messages.question.danger ? 'danger' : 'info'"
    @confirm="answer(true)"
    @cancel="answer(false)"
  />
  <Teleport to="body">
    <div
      v-if="messages.notice"
      class="fixed inset-x-3 bottom-4 z-toast mx-auto max-w-md rounded-lg bg-card shadow-xl"
      data-testid="app-message"
    >
      <AppNotice
        :tone="messages.notice.tone"
        class="flex items-center justify-between gap-3"
      >
        <p class="min-w-0 wrap-break-word">{{ messages.notice.text }}</p>
        <button
          type="button"
          class="h-11 w-11 shrink-0 text-lg"
          aria-label="Dismiss"
          @click="dismiss"
        >
          ×
        </button>
      </AppNotice>
    </div>
  </Teleport>
</template>

<script setup>
import ConfirmModal from '@/components/ConfirmModal.vue';
import { answer, dismiss, messages } from '@/composables/useMessages';
import AppNotice from './AppNotice.vue';

/** Draws what `useMessages` asks or tells. Mounted once, in App.vue. */
</script>
