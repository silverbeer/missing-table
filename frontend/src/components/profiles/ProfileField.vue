<template>
  <div class="mb-4 flex flex-col gap-1 last:mb-0 sm:flex-row sm:items-center">
    <component
      :is="$props.for ? 'label' : 'span'"
      :for="$props.for"
      class="min-w-[130px] font-semibold"
    >
      {{ label }}
    </component>
    <div class="min-w-0 flex-1"><slot /></div>
  </div>
</template>

<script setup>
/** A label and its value, side by side where there is room. */
defineProps({
  label: { type: String, required: true },
  for: { type: String, default: undefined },
});
</script>
