<template>
  <div data-testid="support-thread-view">
    <div class="mb-4 flex flex-wrap items-center justify-between gap-2">
      <AppButton
        variant="quiet"
        data-testid="thread-back"
        @click="$emit('back')"
      >
        ← Back to inbox
      </AppButton>
      <div class="flex flex-wrap items-center gap-2">
        <AppButton
          v-if="thread.unread_count > 0"
          data-testid="thread-mark-all-read"
          @click="$emit('mark-all-read')"
        >
          Mark all read
        </AppButton>
        <AppButton
          v-for="choice in STATUS_CHOICES"
          :key="choice.status"
          :data-testid="`thread-status-${choice.id}`"
          @click="$emit('set-status', choice.status)"
        >
          {{ choice.label }}
        </AppButton>
      </div>
    </div>

    <div class="mb-4 border-b border-line pb-4">
      <div class="mb-2 flex items-center gap-2">
        <StatusBadge data-testid="thread-case-number"
          >MT-{{ thread.case_number }}</StatusBadge
        >
        <StatusBadge
          :tone="threadStatus(thread.status).tone"
          data-testid="thread-status-pill"
          >{{ threadStatus(thread.status).label }}</StatusBadge
        >
      </div>
      <h3 class="text-lg font-semibold text-fg">
        {{ thread.subject || '(no subject)' }}
      </h3>
      <p class="text-sm text-fg-muted">{{ threadParticipant(thread) }}</p>
    </div>

    <ul class="mb-6 space-y-3">
      <li
        v-for="msg in thread.messages || []"
        :key="msg.id"
        :data-testid="`message-${msg.id}`"
        :data-direction="msg.direction"
        :class="[
          'flex',
          msg.direction === 'outbound' ? 'justify-end' : 'justify-start',
        ]"
      >
        <div
          :class="[
            'max-w-[80%] rounded-lg border px-4 py-3 text-sm text-fg',
            msg.direction === 'outbound'
              ? 'border-brand-200 bg-brand-50 dark:border-brand-700 dark:bg-brand-900/40'
              : 'border-line bg-surface-alt',
          ]"
        >
          <p class="mb-1 text-xs text-fg-muted">
            <span class="font-medium">{{ sender(msg) }}</span>
            ·
            <time :datetime="msg.created_at">{{
              dateTime(msg.created_at)
            }}</time>
          </p>
          <div
            v-if="msg.body_html"
            class="prose prose-sm max-w-none text-fg"
            data-testid="message-body-html"
            v-html="msg.body_html"
          />
          <div
            v-else
            class="whitespace-pre-wrap"
            data-testid="message-body-text"
          >
            {{ msg.body_text }}
          </div>
          <p
            v-if="msg.had_attachments"
            class="mt-2 text-xs italic text-fg-muted"
            data-testid="message-attachments-notice"
          >
            Attachments stripped. Reply via your email client to view them.
          </p>
          <div v-if="msg.direction === 'outbound'" class="mt-2 text-right">
            <EmailDeliveryBadge
              :row="msg"
              :data-testid="`message-delivery-${msg.id}`"
            />
          </div>
        </div>
      </li>
    </ul>

    <form
      class="border-t border-line pt-4"
      data-testid="reply-composer"
      @submit.prevent="reply"
    >
      <AppInput
        v-model="replyBody"
        multiline
        rows="4"
        aria-label="Reply"
        placeholder="Write a reply…"
        data-testid="reply-textarea"
      />
      <div class="mt-2 flex justify-end">
        <AppButton
          type="submit"
          variant="primary"
          data-testid="reply-submit"
          :disabled="sending || !replyBody.trim()"
        >
          {{ sending ? 'Sending…' : 'Send reply' }}
        </AppButton>
      </div>
    </form>
  </div>
</template>

<script setup>
import { ref } from 'vue';
import AppButton from '@/components/ui/AppButton.vue';
import AppInput from '@/components/ui/AppInput.vue';
import StatusBadge from '@/components/ui/StatusBadge.vue';
import { dateTime } from '@/utils/dates';
import { threadParticipant, threadStatus } from '@/utils/supportThreads';
import EmailDeliveryBadge from './EmailDeliveryBadge.vue';

defineProps({
  thread: { type: Object, required: true },
  sending: { type: Boolean, default: false },
});
const emit = defineEmits(['back', 'reply', 'set-status', 'mark-all-read']);

const STATUS_CHOICES = [
  { id: 'resolved', status: 'resolved', label: 'Mark resolved' },
  { id: 'spam', status: 'spam', label: 'Mark spam' },
  { id: 'reopen', status: 'awaiting_admin', label: 'Reopen' },
];

const replyBody = ref('');
const reply = () => {
  const body = replyBody.value.trim();
  if (!body) return;
  emit('reply', body);
  replyBody.value = '';
};

const sender = msg =>
  msg.from_name || (msg.direction === 'outbound' ? 'Support' : msg.from_email);
</script>
