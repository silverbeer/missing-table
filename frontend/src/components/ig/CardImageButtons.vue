<template>
  <div class="grid grid-cols-2 gap-2">
    <AppButton
      :disabled="disabled"
      :data-testid="`${id}-copy`"
      @click="$emit('copy')"
    >
      {{ copyText }}
    </AppButton>
    <AppButton
      variant="primary"
      :disabled="disabled"
      :data-testid="`${id}-save`"
      @click="$emit('save')"
    >
      {{ saveText }}
    </AppButton>
  </div>
</template>

<script setup>
import AppButton from '../ui/AppButton.vue';

/** Copy and Download under a share card (SB-2255); words from useCardImage. */
defineProps({
  // Starts the test ids: `<id>-copy`, `<id>-save`.
  id: { type: String, required: true },
  copyText: { type: String, required: true },
  saveText: { type: String, required: true },
  disabled: { type: Boolean, default: false },
});
defineEmits(['copy', 'save']);
</script>
