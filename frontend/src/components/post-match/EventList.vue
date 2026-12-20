<template>
  <ul v-if="events.length" class="m-0 mb-2 list-none space-y-1 p-0">
    <li
      v-for="event in events"
      :key="event.id"
      class="flex items-center justify-between gap-2 rounded-lg bg-surface-alt py-1 pl-3 pr-1 text-sm text-fg"
    >
      <span class="min-w-0 py-1.5">
        <span class="font-semibold text-warning tabular-nums">{{
          formatMinute(event)
        }}</span>
        {{ ' ' }}<slot :event="event" />
      </span>
      <AppButton
        v-if="canEdit"
        variant="quiet"
        class="shrink-0 text-danger!"
        @click="$emit('remove', event.id)"
        >Remove</AppButton
      >
    </li>
  </ul>
  <p v-else class="m-0 mb-2 text-xs text-fg-muted">{{ empty }}</p>
</template>

<script setup>
import AppButton from '../ui/AppButton.vue';
import { formatMinute } from '@/utils/eventMinute';

/** The goals, substitutions or cards already recorded (SB-2247). */
defineProps({
  events: { type: Array, required: true },
  empty: { type: String, required: true },
  canEdit: { type: Boolean, default: false },
});
defineEmits(['remove']);
</script>
