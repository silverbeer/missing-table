<template>
  <AppField :label="label" :for="id" :hint="helpText">
    <div class="flex items-center gap-2">
      <input
        :value="modelValue"
        type="color"
        class="h-11 w-11 shrink-0 cursor-pointer rounded-lg border border-line bg-card p-1"
        :aria-label="`${label}: pick`"
        @input="$emit('update:modelValue', $event.target.value)"
      />
      <AppInput
        :id="id"
        :model-value="modelValue"
        class="font-mono uppercase"
        placeholder="#3B82F6"
        maxlength="7"
        @update:model-value="type"
      />
    </div>
  </AppField>
</template>

<script setup>
import { useId } from 'vue';
import AppField from '../ui/AppField.vue';
import AppInput from '../ui/AppInput.vue';

/** A colour, picked or typed as a hex code. */
defineProps({
  modelValue: { type: String, default: '#3B82F6' },
  label: { type: String, required: true },
  helpText: { type: String, default: null },
});
const emit = defineEmits(['update:modelValue']);
const id = useId();

// Only a hex colour, whole or half typed, gets out.
const type = text => {
  const value = text && !text.startsWith('#') ? `#${text}` : text;
  if (/^#[0-9A-Fa-f]{0,6}$/.test(value)) emit('update:modelValue', value);
};
</script>
