<template>
  <td>
    <div class="-my-3 -mr-2 flex justify-end whitespace-nowrap">
      <slot />
      <AppButton variant="quiet" @click="$emit('edit')">Edit</AppButton>
      <AppButton
        variant="quiet"
        :disabled="!!keepBecause"
        :title="keepBecause || undefined"
        @click="$emit('delete')"
        >Delete</AppButton
      >
    </div>
  </td>
</template>

<script setup>
import AppButton from '@/components/ui/AppButton.vue';

/** The last cell of an admin row (SB-2253). `keepBecause` says why Delete is off. */
defineProps({ keepBecause: { type: String, default: null } });
defineEmits(['edit', 'delete']);
</script>
