<template>
  <ModalOverlay
    :label="title"
    align="center"
    :max-width="maxWidth"
    @close="emit('close')"
  >
    <div v-bind="$attrs" class="text-fg">
      <h3 class="border-b border-line px-5 py-4 text-lg font-bold">
        {{ title }}
      </h3>
      <div class="space-y-4 p-5"><slot /></div>
      <div
        v-if="$slots.footer"
        class="flex items-center justify-end gap-3 border-t border-line px-5 py-4"
      >
        <slot name="footer" />
      </div>
    </div>
  </ModalOverlay>
</template>

<script setup>
import ModalOverlay from './ModalOverlay.vue';

/** A pop-up with a title, something to fill in and buttons (SB-2250). */
defineOptions({ inheritAttrs: false });
defineProps({
  title: { type: String, required: true },
  maxWidth: { type: String, default: 'max-w-[480px]' },
});
const emit = defineEmits(['close']);
</script>
