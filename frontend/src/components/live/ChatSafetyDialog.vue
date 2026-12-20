<template>
  <AppDialog
    v-if="mode"
    :title="title"
    max-width="max-w-[400px]"
    data-testid="chat-safety-dialog"
    @close="$emit('close')"
  >
    <p class="text-sm">{{ TEXTS[mode] }}</p>
    <div v-if="mode === 'report'" class="grid gap-2">
      <AppButton
        v-for="reason in REPORT_REASONS"
        :key="reason.value"
        class="justify-start!"
        :data-testid="`report-reason-${reason.value}`"
        :disabled="busy"
        @click="$emit('report', reason.value)"
        >{{ reason.label }}</AppButton
      >
    </div>

    <template #footer>
      <AppButton
        v-if="mode === 'reported'"
        variant="primary"
        @click="$emit('close')"
        >OK</AppButton
      >
      <AppButton v-else @click="$emit('close')">Cancel</AppButton>
      <AppButton
        v-if="mode === 'block'"
        variant="danger"
        data-testid="confirm-block"
        :disabled="busy"
        @click="$emit('block')"
        >Block</AppButton
      >
      <AppButton
        v-if="mode === 'rules'"
        variant="primary"
        data-testid="agree-chat-rules"
        @click="$emit('agree')"
        >Agree</AppButton
      >
    </template>
  </AppDialog>
</template>

<script setup>
import { computed } from 'vue';
import AppButton from '@/components/ui/AppButton.vue';
import AppDialog from '@/components/ui/AppDialog.vue';
import { CHAT_RULES_TEXT, REPORT_REASONS } from '@/utils/chatSafety';

/** Live chat safety dialogs (SB-1324); the wording matches the iOS app. */
const props = defineProps({
  // 'report' | 'block' | 'reported' | 'rules' | null (closed)
  mode: { type: String, default: null },
  username: { type: String, default: '' },
  busy: { type: Boolean, default: false },
});
defineEmits(['close', 'report', 'block', 'agree']);

const TEXTS = {
  report: 'Why are you reporting this message?',
  block:
    "You won't see their messages anymore. You can unblock them in Profile.",
  reported:
    "Thanks — we review reports within 24 hours. You won't see messages from this user anymore.",
  // Once, before the first post.
  rules: CHAT_RULES_TEXT,
};
const title = computed(
  () =>
    ({
      report: 'Report Message',
      block: `Block ${props.username || 'this user'}?`,
      reported: 'Report Sent',
      rules: 'Chat Rules',
    })[props.mode]
);
</script>
