<template>
  <!-- Homegrown vs Academy (SB-1870): always on screen with the day strip, so
       the split is never behind a sheet. Offered only when the server lists
       the leagues. -->
  <AppSegmented
    v-if="options.length > 0"
    label="League"
    :options="options"
    :model-value="selected"
    :disabled="disabled"
    data-testid="tournament-league-toggle"
    @update:model-value="emit('update:league', $event)"
  >
    <template #option="{ option }">
      <span class="truncate">{{ option.label }}</span>
      <span
        v-if="option.count != null"
        class="text-xs font-medium tabular-nums opacity-80"
        aria-hidden="true"
        >{{ option.count }}</span
      >
    </template>
  </AppSegmented>
</template>

<script setup>
import { computed } from 'vue';
import AppSegmented from './ui/AppSegmented.vue';
import { LEAGUES } from '../utils/tournamentDays';

const props = defineProps({
  // [{ league, match_count, team_count }]; null / [] hide the control.
  leagues: { type: Array, default: null },
  // 'Homegrown' | 'Academy' | null (both).
  selected: { type: String, default: null },
  // Matches under All, when known. Never summed from the leagues: a match
  // between a Homegrown and an Academy team is in both.
  allCount: { type: Number, default: null },
  disabled: { type: Boolean, default: false },
});

const emit = defineEmits(['update:league']);

const countOf = value => (typeof value === 'number' ? value : null);
const aria = (label, count) =>
  count == null
    ? label
    : `${label}, ${count} ${count === 1 ? 'match' : 'matches'}`;

const option = (id, label, name, count) => ({
  id,
  label,
  count,
  attrs: {
    'aria-label': aria(name, count),
    'data-league': (id ?? 'all').toLowerCase(),
    'data-testid': 'league-option',
  },
});

// All first, then Homegrown, then Academy — whichever the server lists.
const options = computed(() => {
  const list = Array.isArray(props.leagues) ? props.leagues : [];
  // A league no team here is placed in is not a choice (an uncounted one,
  // `team_count` null, still is).
  const present = LEAGUES.map(name => list.find(l => l.league === name)).filter(
    l => l && l.team_count !== 0
  );
  if (present.length === 0) return [];
  const all = countOf(props.allCount);
  return [
    option(null, 'All', 'All leagues', all),
    ...present.map(l =>
      option(l.league, l.league, l.league, countOf(l.match_count))
    ),
  ];
});
</script>
