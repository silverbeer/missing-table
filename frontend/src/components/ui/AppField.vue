<template>
  <div>
    <label :for="$props.for" class="mb-1 block text-sm font-semibold text-fg">
      {{ label }}
    </label>
    <slot />
  </div>
</template>

<script setup>
/** A form control with its label above it (SB-2249). `for` is the control's id. */
defineProps({
  label: { type: String, required: true },
  for: { type: String, required: true },
});
</script>
