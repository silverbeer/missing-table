<template>
  <div
    :role="tone === 'danger' ? 'alert' : 'status'"
    :class="['rounded-lg px-3 py-2 text-sm', TONES[tone]]"
  >
    <slot />
  </div>
</template>

<script setup>
/** The answer to something just done: it failed, or it worked (SB-2249). */
const TONES = {
  danger: 'bg-danger-panel text-on-danger-panel',
  success: 'bg-success/15 text-success',
};

defineProps({
  tone: {
    type: String,
    default: 'danger',
    validator: v => ['danger', 'success'].includes(v),
  },
});
</script>
