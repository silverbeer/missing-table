<template>
  <div
    role="group"
    :aria-label="label"
    class="flex w-full rounded-full border border-line bg-surface-alt p-0.5 sm:inline-flex sm:w-auto"
  >
    <button
      v-for="option in options"
      :key="option.id ?? 'all'"
      type="button"
      v-bind="option.attrs"
      :disabled="disabled || option.disabled"
      :aria-pressed="option.id === modelValue"
      :class="[
        'inline-flex min-h-[40px] min-w-0 flex-auto items-center justify-center gap-1.5 whitespace-nowrap rounded-full px-2.5 text-sm font-semibold transition-colors disabled:cursor-not-allowed disabled:opacity-60 sm:px-3.5',
        'focus-visible:outline-solid focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-brand-400',
        option.id === modelValue
          ? 'bg-fg text-card'
          : 'text-fg-muted hover:text-fg',
      ]"
      @click="$emit('update:modelValue', option.id)"
    >
      <slot name="option" :option="option" :selected="option.id === modelValue">
        <span class="truncate">{{ option.label }}</span>
      </slot>
    </button>
  </div>
</template>

<script setup>
/**
 * Two to four ways of looking at the same thing, in one joined control
 * (SB-2248): All / Homegrown / Academy, or List / Bracket / Tables. Fills the
 * row on a phone. For a longer or growing list of choices use `AppChip`s.
 */
defineProps({
  // [{ id, label, disabled?, attrs? }]. `attrs` go on the button: a test id, an aria-label.
  options: { type: Array, required: true },
  modelValue: { type: [String, Number], default: null },
  // What is being chosen, read to a screen reader.
  label: { type: String, required: true },
  disabled: { type: Boolean, default: false },
});
defineEmits(['update:modelValue']);
</script>
