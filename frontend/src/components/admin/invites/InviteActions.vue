<template>
  <div class="-ml-2 flex whitespace-nowrap">
    <AppButton
      variant="quiet"
      data-testid="view-invite-button"
      @click="$emit('view')"
    >
      View
    </AppButton>
    <AppButton
      v-if="isAdmin && canResendInvite(invite)"
      variant="quiet"
      data-testid="resend-invite-button"
      :disabled="busy"
      @click="$emit('resend')"
    >
      {{ busy ? 'Sending…' : resendLabel(invite) }}
    </AppButton>
    <AppButton
      v-if="invite.status === 'pending'"
      variant="quiet"
      data-testid="cancel-invite-button"
      @click="$emit('cancel')"
    >
      Cancel
    </AppButton>
  </div>
</template>

<script setup>
import AppButton from '@/components/ui/AppButton.vue';
import { canResendInvite, resendLabel } from '@/utils/inviteResend';

/** What can be done to an invite in the list. Resending is for admins. */
defineProps({
  invite: { type: Object, required: true },
  isAdmin: { type: Boolean, default: false },
  busy: { type: Boolean, default: false },
});
defineEmits(['view', 'resend', 'cancel']);
</script>
