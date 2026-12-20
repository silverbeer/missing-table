<template>
  <AppButton :variant="variant" class="min-h-[52px]! flex-1 px-2! text-base!">
    <slot />
  </AppButton>
</template>

<script setup>
import AppButton from '@/components/ui/AppButton.vue';

/** An AppButton to hit with a thumb at the pitch: taller, and shares its row. */
defineProps({ variant: { type: String, default: 'secondary' } });
</script>
