<template>
  <ul class="space-y-3">
    <li
      v-for="entry in history"
      :key="entry.id"
      :class="[
        'rounded-lg border-l-4 p-3',
        entry.is_current
          ? 'border-success bg-success/10'
          : 'border-line bg-surface-alt',
      ]"
    >
      <div class="flex items-center gap-2 font-semibold">
        {{ entry.season?.name }}
        <span
          v-if="entry.is_current"
          class="rounded-sm bg-success/15 px-1.5 py-0.5 text-[10px] uppercase text-success"
        >
          Current
        </span>
      </div>
      <div class="mt-1 text-sm text-fg-muted">{{ entry.team?.name }}</div>
      <div class="mt-2 flex flex-wrap gap-2">
        <span
          v-for="fact in facts(entry)"
          :key="fact"
          class="rounded-sm bg-card px-2 py-0.5 text-xs text-fg-muted"
        >
          {{ fact }}
        </span>
      </div>
    </li>
  </ul>
</template>

<script setup>
/** The squads a player has been in, season by season. */
defineProps({ history: { type: Array, required: true } });

const facts = entry =>
  [
    entry.age_group?.name,
    entry.jersey_number && `#${entry.jersey_number}`,
    entry.positions?.join(', '),
  ].filter(Boolean);
</script>
