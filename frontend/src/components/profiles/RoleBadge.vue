<template>
  <span
    :class="[
      'inline-block rounded-full px-3 py-1 text-xs font-semibold uppercase',
      TONES[kind] || TONES['team-fan'],
    ]"
  >
    {{ label || ROLE_NAMES[kind] || role }}
  </span>
</template>

<script setup>
import { computed } from 'vue';

/** What an account may do, as a pill. */
const ROLE_NAMES = {
  admin: 'Administrator',
  'club-manager': 'Club Manager',
  'team-manager': 'Team Manager',
  'team-player': 'Team Player',
  'club-fan': 'Club Fan',
  'team-fan': 'Team Fan',
};
const TONES = {
  admin: 'bg-danger/15 text-danger',
  'club-manager': 'bg-brand-400/15 text-brand-500 dark:text-brand-300',
  'team-manager': 'bg-brand-400/15 text-brand-500 dark:text-brand-300',
  'team-player': 'bg-success/15 text-success',
  'team-fan': 'bg-fg-muted/15 text-fg-muted',
};

const props = defineProps({
  role: { type: String, default: 'team-fan' },
  label: { type: String, default: null },
});
// Roles are stored in both spellings (SB-668).
const kind = computed(() => props.role?.replace('_', '-'));
</script>
