<template>
  <div class="min-w-[140px] flex-1">
    <label :for="id" class="mb-1 block text-xs text-fg-muted">{{
      label
    }}</label>
    <input
      v-if="freeText && players.length === 0"
      :id="id"
      v-model="name"
      type="text"
      placeholder="Enter player name"
      class="min-h-[44px] w-full rounded-lg border-line bg-card px-3 text-sm text-fg"
    />
    <AppSelect v-else :id="id" v-model="playerId" class="w-full">
      <option value="">{{ none }}</option>
      <option v-for="p in players" :key="p.id" :value="p.id">
        #{{ p.jersey_number }} {{ playerName(p) }}
      </option>
    </AppSelect>
  </div>
</template>

<script setup>
import { useId } from 'vue';
import AppSelect from '../ui/AppSelect.vue';

/**
 * Who did it (SB-2247): a squad player, or with `free-text` a typed name when
 * the team has no squad yet.
 */
defineProps({
  label: { type: String, required: true },
  players: { type: Array, required: true },
  none: { type: String, default: 'Select player' },
  freeText: { type: Boolean, default: false },
});
const playerId = defineModel({ type: [Number, String], default: '' });
const name = defineModel('name', { type: String, default: '' });
const id = useId();

const playerName = p =>
  p.display_name ||
  `${p.first_name || ''} ${p.last_name || ''}`.trim() ||
  `#${p.jersey_number}`;
</script>
