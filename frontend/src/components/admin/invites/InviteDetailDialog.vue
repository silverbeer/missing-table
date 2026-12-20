<template>
  <AppDialog
    title="Invitation details"
    max-width="max-w-2xl"
    data-testid="invite-detail-modal"
    @close="$emit('close')"
  >
    <dl class="grid gap-x-6 gap-y-4 text-sm sm:grid-cols-2">
      <div
        v-for="field in fields"
        :key="field.label"
        :class="field.wide && 'sm:col-span-2'"
      >
        <dt class="text-xs font-semibold uppercase tracking-wide text-fg-muted">
          {{ field.label }}
        </dt>
        <dd
          :class="[
            'mt-1 wrap-break-word',
            field.code && 'break-all font-mono',
            field.wide && 'whitespace-pre-wrap',
            !field.value && 'text-fg-muted',
          ]"
          :data-testid="field.testid"
        >
          {{ field.value || field.absent || '—' }}
        </dd>
      </div>
    </dl>
    <div class="flex flex-wrap items-center gap-2 text-sm">
      <InviteStatus :invite="invite" />
      <InviteTestflight
        :invite="invite"
        :is-admin="isAdmin"
        :busy="busy"
        @retry="$emit('retry-testflight')"
      />
      <span v-if="invite.testflight_status" class="text-fg-muted">{{
        invite.testflight_email
      }}</span>
    </div>
    <p
      v-if="invite.testflight_error"
      class="wrap-break-word text-xs text-danger"
    >
      {{ invite.testflight_error }}
    </p>

    <template #footer>
      <AppButton
        v-if="isAdmin && canResendInvite(invite)"
        data-testid="modal-resend-invite-button"
        :disabled="busy"
        @click="$emit('resend')"
      >
        {{ busy ? 'Sending…' : resendLabel(invite) }}
      </AppButton>
      <AppButton v-if="invite.status === 'pending'" @click="$emit('cancel')">
        Cancel invite
      </AppButton>
      <AppButton variant="primary" @click="$emit('close')">Close</AppButton>
    </template>
  </AppDialog>
</template>

<script setup>
import { computed } from 'vue';
import AppButton from '@/components/ui/AppButton.vue';
import AppDialog from '@/components/ui/AppDialog.vue';
import { dateTime } from '@/utils/dates';
import { canResendInvite, resendLabel } from '@/utils/inviteResend';
import { invitedTo, inviteTypeLabel, redeemedBy } from '@/utils/invites';
import InviteStatus from './InviteStatus.vue';
import InviteTestflight from './InviteTestflight.vue';

/** Everything about one invitation; the table cannot fit it all. */
const props = defineProps({
  invite: { type: Object, required: true },
  isAdmin: { type: Boolean, default: false },
  busy: { type: Boolean, default: false },
});
defineEmits(['close', 'resend', 'cancel', 'retry-testflight']);

const fields = computed(() => {
  const { invite } = props;
  return [
    { label: 'Code', value: invite.invite_code, code: true },
    { label: 'Type', value: inviteTypeLabel(invite.invite_type) },
    { label: 'Club / Team', value: invitedTo(invite) },
    {
      label: 'Email Sent To',
      value: invite.email,
      absent: '— (none provided)',
    },
    { label: 'Used By', value: redeemedBy(invite), absent: '— (not redeemed)' },
    { label: 'Created', value: dateTime(invite.created_at) },
    invite.expires_at && {
      label: 'Expires',
      value: dateTime(invite.expires_at),
    },
    invite.jersey_number && { label: 'Shirt #', value: invite.jersey_number },
    {
      label: 'Note',
      value: invite.note,
      absent: '— (no note)',
      wide: true,
      testid: 'invite-detail-note',
    },
    {
      label: 'Redemption link',
      value: `${window.location.origin}/?code=${invite.invite_code}`,
      code: true,
      wide: true,
    },
  ].filter(Boolean);
});
</script>
