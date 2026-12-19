<template>
  <select
    v-model="value"
    class="min-h-[44px] min-w-0 max-w-full cursor-pointer text-ellipsis rounded-lg border-line bg-card py-2 pl-3 pr-9 text-sm text-fg hover:border-fg-muted focus:border-brand-400 focus:ring-brand-400"
  >
    <slot />
  </select>
</template>

<script setup>
import { computed } from 'vue';

/**
 * A native select (SB-2225): phones open their own picker. Options go in the
 * slot, and a number stays a number in `v-model`. Needs a `<label for>` or an
 * `aria-label`. For a long list to search, use SearchSelect.
 */
const props = defineProps({
  modelValue: { type: [String, Number], default: null },
});
const emit = defineEmits(['update:modelValue']);

const value = computed({
  get: () => props.modelValue,
  set: v => emit('update:modelValue', v),
});
</script>
