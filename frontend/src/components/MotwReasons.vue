<template>
  <!--
    "Why this is the Match of the Week" (SB-1552, SB-1577). Shared by the hero
    and the match detail page so the two never disagree. null and [] render
    nothing: no heading over an empty list.
  -->
  <div
    v-if="hasReasons(reasons)"
    class="max-w-[62ch]"
    data-testid="motw-reasons"
  >
    <h3
      class="mb-1 text-xs font-bold uppercase tracking-wider text-accent-600 dark:text-accent-400"
    >
      {{ title }}
    </h3>
    <ul class="flex flex-col gap-1">
      <li
        v-for="(reason, i) in reasons"
        :key="i"
        class="flex gap-2 text-sm text-fg"
        data-testid="motw-reason"
        :data-kind="marker(reason.kind).value || 'none'"
      >
        <span
          class="w-[1.25em] shrink-0 text-center text-accent-400"
          aria-hidden="true"
          data-testid="motw-reason-mark"
          >{{ marker(reason.kind).icon }}</span
        >
        <span>
          <span v-if="marker(reason.kind).label" class="sr-only"
            >{{ marker(reason.kind).label }}:
          </span>
          {{ reason.text }}
        </span>
      </li>
    </ul>
  </div>
</template>

<script setup>
import { hasReasons, reasonMarker as marker } from '@/utils/featuredReasons';

defineProps({
  // [{text, kind}] or null.
  reasons: { type: Array, default: null },
  title: { type: String, default: 'Why this is the Match of the Week' },
});
</script>
