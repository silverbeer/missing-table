<template>
  <AppDialog
    title="Start Match"
    data-testid="start-dialog"
    @close="$emit('close')"
  >
    <!-- Warns, never blocks (SB-2204) -->
    <MatchChecks
      v-if="matchState.match_id"
      :match-id="matchState.match_id"
      @loaded="warnings = $event.length"
    />
    <AppField label="Half Duration (minutes)" for="half-minutes">
      <div
        role="group"
        aria-label="Usual half durations"
        class="mb-3 grid grid-cols-3 gap-2"
      >
        <AppChip
          v-for="preset in PRESETS"
          :key="preset.minutes"
          class="px-1!"
          :selected="minutes === preset.minutes"
          data-testid="half-preset"
          @click="minutes = preset.minutes"
          >{{ preset.minutes }} ({{ preset.ages }})</AppChip
        >
      </div>
      <div class="flex items-center gap-3">
        <span class="w-20">
          <AppInput
            id="half-minutes"
            v-model="minutes"
            type="number"
            min="20"
            max="60"
            inputmode="numeric"
            data-testid="half-minutes"
          />
        </span>
        <span class="text-sm text-fg-muted">
          <template v-if="valid"
            >min/half = {{ minutes * 2 }} min total</template
          >
          <template v-else>From 20 to 60 minutes a half</template>
        </span>
      </div>
    </AppField>

    <template #footer>
      <AppButton @click="$emit('close')">Cancel</AppButton>
      <AppButton
        variant="primary"
        :disabled="!valid"
        data-testid="confirm-start-match"
        @click="$emit('start', minutes)"
        >{{ warnings ? 'Start anyway' : 'Start Match' }}</AppButton
      >
    </template>
  </AppDialog>
</template>

<script setup>
import { computed, ref } from 'vue';
import AppButton from '@/components/ui/AppButton.vue';
import AppChip from '@/components/ui/AppChip.vue';
import AppDialog from '@/components/ui/AppDialog.vue';
import AppField from '@/components/ui/AppField.vue';
import AppInput from '@/components/ui/AppInput.vue';
import { halfMinutesFor } from '@/utils/liveScoring';
import MatchChecks from './MatchChecks.vue';

const PRESETS = [
  { minutes: 35, ages: 'U13' },
  { minutes: 40, ages: 'U14' },
  { minutes: 45, ages: 'U15+' },
];

const props = defineProps({ matchState: { type: Object, required: true } });
defineEmits(['close', 'start']);

const warnings = ref(0);
const minutes = ref(halfMinutesFor(props.matchState.age_group_name));
const valid = computed(() => minutes.value >= 20 && minutes.value <= 60);
</script>
