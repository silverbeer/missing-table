<template>
  <div class="border-t border-line">
    <div
      v-if="title"
      class="text-center text-[11px] font-semibold uppercase tracking-wider text-fg-muted mb-2"
    >
      {{ title }}
    </div>
    <div class="flex justify-center gap-4">
      <div class="flex-1 text-right max-w-[220px]">
        <div
          v-for="row in rows.home"
          :key="row.id"
          class="text-sm text-fg mb-1"
          :data-testid="rowTestid ? `${rowTestid}-home` : undefined"
        >
          <slot :row="row" side="home" />
        </div>
      </div>
      <div class="w-px bg-line shrink-0"></div>
      <div class="flex-1 text-left max-w-[220px]">
        <div
          v-for="row in rows.away"
          :key="row.id"
          class="text-sm text-fg mb-1"
          :data-testid="rowTestid ? `${rowTestid}-away` : undefined"
        >
          <slot :row="row" side="away" />
        </div>
      </div>
    </div>
  </div>
</template>

<script setup>
/**
 * Goals, cards or penalties under the score (SB-2247): the home team's on the
 * left, the away team's on the right, meeting in the middle.
 */
defineProps({
  // { home: [], away: [] }, each row with an id
  rows: { type: Object, required: true },
  title: { type: String, default: null },
  rowTestid: { type: String, default: null },
});
</script>
