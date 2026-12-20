<template>
  <div>
    <label :for="$props.for" class="mb-1 block text-sm font-semibold text-fg">
      {{ label }}
      <span v-if="optional" class="font-normal text-fg-muted">(optional)</span>
    </label>
    <slot />
    <p v-if="hint" class="mt-1 text-xs text-fg-muted">{{ hint }}</p>
  </div>
</template>

<script setup>
/** A form control with its label above it (SB-2249). `for` is the control's id. */
defineProps({
  label: { type: String, required: true },
  for: { type: String, required: true },
  optional: { type: Boolean, default: false },
  // One line under the control: who sees it, what it is for.
  hint: { type: String, default: null },
});
</script>
