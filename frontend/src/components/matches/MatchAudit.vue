<template>
  <dl
    class="space-y-1 rounded-lg border border-line bg-surface-alt p-3 text-xs text-fg-muted"
  >
    <div v-for="[name, value] in facts" :key="name">
      <dt class="inline font-semibold">{{ name }}:</dt>
      {{ ' ' }}
      <dd class="inline text-fg">{{ value }}</dd>
    </div>
  </dl>
</template>

<script setup>
import { computed } from 'vue';
import { dateTime } from '@/utils/dates';

/** Where a match came from and when it last changed (SB-2264). */
const props = defineProps({
  match: { type: Object, required: true },
  isAdmin: { type: Boolean, default: false },
});

const SOURCES = {
  manual: 'Manually entered',
  'match-scraper': 'Auto-scraped',
  'match-scraper-agent': 'Auto-scraped',
  import: 'Imported from backup',
};

const facts = computed(() => {
  const { id, match_id, source, created_at, updated_at } = props.match;
  return [
    ['Match ID', props.isAdmin && id],
    ['External Match ID', match_id],
    ['Source', SOURCES[source] || source],
    ['Created', created_at && dateTime(created_at)],
    ['Last Updated', updated_at && dateTime(updated_at)],
  ].filter(([, value]) => value);
});
</script>
