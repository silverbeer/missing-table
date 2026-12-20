<template>
  <span class="inline-flex flex-wrap gap-1">
    <StatusBadge :tone="inviteStatusTone(invite.status)">{{
      invite.status
    }}</StatusBadge>
    <EmailDeliveryBadge :row="invite" data-testid="invite-delivery-chip" />
  </span>
</template>

<script setup>
import StatusBadge from '@/components/ui/StatusBadge.vue';
import { inviteStatusTone } from '@/utils/inviteResend';
import EmailDeliveryBadge from '../EmailDeliveryBadge.vue';

/** Where an invite stands, and whether its email arrived. */
defineProps({ invite: { type: Object, required: true } });
</script>
