<template>
  <li
    class="flex flex-wrap items-center justify-between gap-x-3 gap-y-2 rounded-lg border border-line bg-surface-alt px-3.5 py-2.5"
  >
    <div class="min-w-0 flex-1 basis-40">
      <p
        class="text-sm font-semibold text-fg wrap-anywhere"
        data-testid="row-title"
      >
        {{ title }}
      </p>
      <p
        v-if="note"
        class="mt-0.5 text-xs text-fg-muted"
        data-testid="row-note"
      >
        {{ note }}
      </p>
      <slot name="more" />
    </div>
    <div v-if="$slots.default" class="flex flex-wrap items-center gap-2">
      <slot />
    </div>
  </li>
</template>

<script setup>
/** One thing in a list: its name, a line under it, what to do with it. */
defineProps({
  title: { type: String, required: true },
  note: { type: String, default: null },
});
</script>
