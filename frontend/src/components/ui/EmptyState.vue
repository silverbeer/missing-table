<template>
  <div
    :class="[
      'rounded-2xl px-6 py-9 text-center text-fg-muted',
      invite ? 'border-2 border-dashed border-line bg-card' : 'bg-surface-alt',
    ]"
  >
    <h3 v-if="title" class="text-xl font-extrabold text-fg">{{ title }}</h3>
    <div
      v-if="$slots.default"
      :class="[
        'mx-auto max-w-[460px] text-[15px] leading-normal',
        title && 'mt-2',
      ]"
    >
      <slot />
    </div>
    <div v-if="$slots.actions" class="mt-4 flex justify-center gap-2">
      <slot name="actions" />
    </div>
  </div>
</template>

<script setup>
/**
 * What a section shows when it has nothing to list (SB-2225): not added yet,
 * still loading, or failed. Say which. "Nothing recorded" is never "0".
 *
 * `invite` is for the gap a manager could fill. Pass `role="status"` while
 * loading and `role="alert"` for a failure.
 */
defineProps({
  title: { type: String, default: null },
  invite: { type: Boolean, default: false },
});
</script>
