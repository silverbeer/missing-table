<template>
  <nav
    class="flex gap-1 overflow-x-auto shadow-[inset_0_-2px_0_rgb(var(--color-line))] [scrollbar-width:none]"
    :aria-label="label"
  >
    <button
      v-for="tab in tabs"
      :key="tab.id"
      type="button"
      :class="[
        'min-h-[48px] shrink-0 whitespace-nowrap border-b-4 px-4 text-[17px] font-extrabold transition-colors focus-visible:outline-solid focus-visible:outline-2 focus-visible:-outline-offset-2 focus-visible:outline-brand-400',
        tab.id === modelValue
          ? 'border-brand-500 text-fg dark:border-brand-400'
          : 'border-transparent text-fg-muted hover:text-fg',
      ]"
      :style="
        accent && tab.id === modelValue ? { borderBottomColor: accent } : null
      "
      :aria-current="tab.id === modelValue ? 'page' : undefined"
      :data-testid="`tab-${tab.id}`"
      @click="$emit('update:modelValue', tab.id)"
    >
      <slot name="tab" :tab="tab">{{ tab.label }}</slot>
    </button>
  </nav>
</template>

<script setup>
/**
 * Tabs that each have their own address (SB-2225), so this is navigation and
 * not an ARIA tablist: the browser's Back button moves between them. The `tab`
 * slot is for a label with a chip beside it.
 */
defineProps({
  // [{ id, label }]
  tabs: { type: Array, required: true },
  modelValue: { type: String, required: true },
  // What the tabs are for, read to a screen reader.
  label: { type: String, required: true },
  // A club's colour for the underline, where the page wears one.
  accent: { type: String, default: null },
});
defineEmits(['update:modelValue']);
</script>
