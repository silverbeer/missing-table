<template>
  <span
    v-if="invite.testflight_status"
    class="inline-flex flex-wrap items-center gap-1"
    data-testid="invite-testflight"
  >
    <StatusBadge
      :tone="testflightTone(invite.testflight_status)"
      :title="invite.testflight_error || undefined"
      >TestFlight: {{ invite.testflight_status }}</StatusBadge
    >
    <AppButton
      v-if="isAdmin && canRetryTestflight(invite)"
      variant="quiet"
      class="-my-3"
      data-testid="retry-testflight-button"
      :disabled="busy"
      @click="$emit('retry')"
    >
      Retry
    </AppButton>
  </span>
</template>

<script setup>
import AppButton from '@/components/ui/AppButton.vue';
import StatusBadge from '@/components/ui/StatusBadge.vue';
import { canRetryTestflight, testflightTone } from '@/utils/invites';

/** The iPhone beta half of an invite (SB-1314); nothing when not asked for. */
defineProps({
  invite: { type: Object, required: true },
  isAdmin: { type: Boolean, default: false },
  busy: { type: Boolean, default: false },
});
defineEmits(['retry']);
</script>
