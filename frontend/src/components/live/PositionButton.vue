<template>
  <AppButton
    :class="[
      'min-h-[52px]! min-w-0 flex-col gap-0! px-1!',
      empty && 'border-danger!',
    ]"
  >
    <strong>{{ code }}</strong>
    <span class="max-w-full truncate font-normal">{{ detail }}</span>
  </AppButton>
</template>

<script setup>
import AppButton from '@/components/ui/AppButton.vue';

/** A position to move to, and whose it is now (SB-2256). */
defineProps({
  code: { type: String, required: true },
  detail: { type: String, required: true },
  // A gap a sending-off left.
  empty: { type: Boolean, default: false },
});
</script>
