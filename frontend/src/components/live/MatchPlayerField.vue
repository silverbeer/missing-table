<template>
  <div class="space-y-2">
    <AppField :label="label" :for="id">
      <p v-if="loading" class="text-sm text-fg-muted">Loading squad…</p>
      <AppSelect
        v-else-if="squad.length"
        :id="id"
        v-model="picked"
        class="w-full"
      >
        <option :value="null">Select player...</option>
        <option v-for="player in squad" :key="player.id" :value="player.id">
          {{ playerLabel(player) }}
        </option>
        <option :value="OTHER">Other (type name)</option>
      </AppSelect>
      <p v-else class="text-sm text-fg-muted">No squad available</p>
    </AppField>
    <AppInput
      v-if="!loading && (picked === OTHER || !squad.length)"
      :id="squad.length ? `${id}-name` : id"
      v-model="typed"
      :placeholder="placeholder"
      :aria-label="placeholder"
      :data-testid="`${id}-name`"
    />
  </div>
</template>

<script setup>
import AppField from '@/components/ui/AppField.vue';
import AppInput from '@/components/ui/AppInput.vue';
import AppSelect from '@/components/ui/AppSelect.vue';
import { OTHER } from '@/utils/liveScoring';
import { playerLabel } from '@/utils/playerLabel';

/**
 * Who it was (SB-2256): someone from the squad, or a typed name, which is all
 * there is for a team with no squad. Read the answer with `chosenPlayer`.
 */
defineProps({
  id: { type: String, required: true },
  label: { type: String, required: true },
  squad: { type: Array, default: () => [] },
  loading: { type: Boolean, default: false },
  placeholder: { type: String, default: 'Enter player name' },
});
const picked = defineModel('picked', {
  type: [Number, String],
  default: null,
});
const typed = defineModel('typed', { type: String, default: '' });
</script>
