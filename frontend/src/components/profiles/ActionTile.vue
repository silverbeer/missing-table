<template>
  <component
    :is="onClick ? 'button' : 'div'"
    :type="onClick ? 'button' : undefined"
    :class="[
      'flex flex-col items-center rounded-lg border border-line bg-card p-5 text-center text-fg',
      onClick &&
        'transition-colors hover:border-fg-muted hover:bg-surface-alt focus-visible:outline-solid focus-visible:outline-2 focus-visible:outline-brand-400',
    ]"
    @click="onClick?.()"
  >
    <span class="text-2xl" aria-hidden="true">{{ icon }}</span>
    <span class="mt-2 font-semibold">{{ title }}</span>
    <span class="mt-1 text-sm text-fg-muted"><slot /></span>
    <span v-if="note" class="mt-2 text-xs font-semibold text-success">
      {{ note }}
    </span>
  </component>
</template>

<script setup>
/** Something to do, with an icon. Only a tile with a click looks clickable. */
defineProps({
  icon: { type: String, required: true },
  title: { type: String, required: true },
  note: { type: String, default: null },
  onClick: { type: Function, default: null },
});
</script>
