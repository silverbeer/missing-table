<template>
  <div class="w-20">
    <label :for="`${id}-minute`" class="mb-1 block text-xs text-fg-muted"
      >Minute</label
    >
    <input
      :id="`${id}-minute`"
      v-model.number="minute"
      type="number"
      min="1"
      max="130"
      placeholder="Min"
      :class="INPUT"
    />
  </div>
  <div class="w-16">
    <label :for="`${id}-extra`" class="mb-1 block text-xs text-fg-muted"
      >+ET</label
    >
    <input
      :id="`${id}-extra`"
      v-model.number="extra"
      type="number"
      min="1"
      :class="INPUT"
    />
  </div>
</template>

<script setup>
import { useId } from 'vue';

/** The minute an event happened, and any added time (SB-2247). */
const minute = defineModel('minute', { type: [Number, String], default: null });
const extra = defineModel('extra', { type: [Number, String], default: null });
const id = useId();
const INPUT =
  'min-h-[44px] w-full rounded-lg border-line bg-card px-2 text-sm text-fg';
</script>
