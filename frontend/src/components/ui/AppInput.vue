<template>
  <component
    :is="multiline ? 'textarea' : 'input'"
    ref="control"
    :value="modelValue"
    class="min-h-[44px] w-full rounded-lg border border-line bg-surface-alt px-3 py-2 text-base text-fg placeholder:text-fg-muted focus:border-brand-400 focus:bg-card focus:outline-solid focus:outline-2 focus:outline-brand-400 disabled:cursor-not-allowed disabled:text-fg-muted"
    @input="update($event.target.value)"
  />
</template>

<script setup>
import { ref, useAttrs } from 'vue';

/**
 * A text box (SB-2249); `multiline` for a paragraph. `id`, `type`, `required`,
 * `data-testid` and the rest pass straight through. 16px text: iOS zooms the
 * page in on anything smaller.
 */
defineProps({
  modelValue: { type: [String, Number], default: '' },
  multiline: { type: Boolean, default: false },
});
const emit = defineEmits(['update:modelValue']);

// A number, as v-model on a plain number box gives; empty stays ''.
const attrs = useAttrs();
const update = value =>
  emit(
    'update:modelValue',
    attrs.type === 'number' && value !== '' ? Number(value) : value
  );

const control = ref(null);
defineExpose({ focus: () => control.value?.focus() });
</script>
