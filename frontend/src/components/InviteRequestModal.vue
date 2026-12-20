<template>
  <!-- Request an invite, from the signed-out landing page (SB-2272, from
       App.vue). -->
  <ModalOverlay
    label="Request Invite"
    align="center"
    max-width="max-w-[460px]"
    @close="$emit('close')"
  >
    <div class="p-6">
      <h3 class="mb-2 text-xl font-bold text-fg">Request Invite</h3>
      <p class="mb-5 text-fg-muted">
        Missing Table is currently invite-only. Please provide your information
        and we'll reach out when spots are available.
      </p>
      <InviteRequestForm @cancel="$emit('close')" />
    </div>
  </ModalOverlay>
</template>

<script setup>
import InviteRequestForm from './InviteRequestForm.vue';
import ModalOverlay from './ui/ModalOverlay.vue';

defineEmits(['close']);
</script>
