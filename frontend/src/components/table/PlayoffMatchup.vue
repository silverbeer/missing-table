<template>
  <div
    :class="[
      'overflow-hidden rounded-lg bg-card text-[13px]',
      matchup.round === 'final' ? 'border-2' : 'border',
      borderTone,
    ]"
    data-testid="playoff-matchup"
  >
    <div
      v-for="side in ['home', 'away']"
      :key="side"
      :class="[
        'flex items-center px-2 py-1.5',
        side === 'away' && 'border-t border-line',
        isWinner(matchup, side) && 'bg-success/10 font-bold text-success',
      ]"
      :data-testid="`playoff-${side}`"
    >
      <span
        v-if="matchup[`${side}_seed`] && matchup.round !== 'final'"
        class="mr-1.5 w-4 shrink-0 text-right text-[11px] text-fg-muted"
        >{{ matchup[`${side}_seed`] }}</span
      >
      <span class="flex-1 truncate">{{
        matchup[`${side}_team_name`] || 'TBD'
      }}</span>
      <span class="ml-2 min-w-5 text-right font-mono font-semibold">
        {{ matchup[`${side}_score`] ?? '' }}
        <span
          v-if="isForfeitTeam(matchup, side)"
          class="text-[10px] font-normal text-warning"
          >(F)</span
        >
      </span>
    </div>

    <div
      v-if="matchup.match_id"
      class="border-t border-line bg-surface-alt px-2 py-1 text-[11px]"
    >
      <template v-if="!editing">
        <span class="text-fg-muted">
          {{ slotDate(matchup.match_date) }}
          <span v-if="matchup.scheduled_kickoff">{{
            slotTime(matchup.scheduled_kickoff)
          }}</span>
        </span>
        <div
          v-if="canManageSlot(matchup, user)"
          class="mt-1 flex flex-wrap gap-1"
        >
          <AppButton
            title="Edit date/time"
            aria-label="Edit date/time"
            @click="$emit('edit')"
            >✏️</AppButton
          >
          <AppButton
            v-if="canAdvanceSlot(matchup, user)"
            title="Advance winner to next round"
            @click="$emit('advance')"
            >➡️ Advance</AppButton
          >
        </div>
      </template>

      <div v-else class="space-y-2 py-1">
        <input
          v-model="date"
          type="date"
          aria-label="Date"
          :class="INPUT"
          data-testid="playoff-date"
        />
        <input
          v-model="time"
          type="time"
          aria-label="Kick-off"
          :class="INPUT"
          data-testid="playoff-time"
        />
        <div class="flex flex-wrap gap-2">
          <AppButton variant="primary" @click="$emit('save', { date, time })"
            >Save</AppButton
          >
          <AppButton @click="$emit('close')">Cancel</AppButton>
        </div>

        <AppButton
          v-if="canForfeitSlot(matchup, user) && !forfeiting"
          variant="quiet"
          @click="forfeiting = true"
          >Declare Forfeit...</AppButton
        >
        <fieldset
          v-if="forfeiting"
          class="space-y-1 rounded-lg border border-warning/50 bg-warning/10 p-2 text-fg"
        >
          <legend class="sr-only">Forfeit</legend>
          <p class="font-semibold text-warning">Which team is forfeiting?</p>
          <label
            v-for="side in ['home', 'away']"
            :key="side"
            class="flex cursor-pointer items-center gap-1.5 py-1"
          >
            <input
              v-model="forfeitTeamId"
              type="radio"
              :name="`forfeit-${matchup.id}`"
              :value="matchup[`${side}_team_id`]"
            />
            {{ matchup[`${side}_team_name`] }}
          </label>
          <div class="flex flex-wrap gap-2">
            <AppButton
              variant="danger"
              :disabled="!forfeitTeamId"
              @click="$emit('forfeit', forfeitTeamId)"
              >Confirm Forfeit</AppButton
            >
            <AppButton @click="cancelForfeit">Cancel</AppButton>
          </div>
        </fieldset>
      </div>
    </div>
  </div>
</template>

<script setup>
import { computed, ref, watch } from 'vue';
import AppButton from '../ui/AppButton.vue';
import {
  canAdvanceSlot,
  canForfeitSlot,
  canManageSlot,
  isForfeitTeam,
  isWinner,
  slotDate,
  slotTime,
  timeInputValue,
} from '@/utils/playoffSlot';

/**
 * One match in the play-off bracket (SB-2246), the same in every round. A
 * manager of either side can move its kick-off, declare a forfeit, or send
 * their winner through; PlayoffBracket saves.
 */
const props = defineProps({
  matchup: { type: Object, required: true },
  user: { type: Object, default: null },
  editing: { type: Boolean, default: false },
});
defineEmits(['edit', 'close', 'save', 'advance', 'forfeit']);

const INPUT =
  'block min-h-[44px] w-full rounded-lg border-line bg-card px-2 text-sm text-fg';

const date = ref('');
const time = ref('');
const forfeiting = ref(false);
const forfeitTeamId = ref(null);

const cancelForfeit = () => {
  forfeiting.value = false;
  forfeitTeamId.value = null;
};

// Every time it opens it starts from what is saved.
watch(
  () => props.editing,
  () => {
    date.value = props.matchup.match_date || '';
    time.value = timeInputValue(props.matchup.scheduled_kickoff);
    cancelForfeit();
  },
  { immediate: true }
);

const borderTone = computed(() => {
  if (props.matchup.match_status === 'completed') return 'border-success/50';
  if (props.matchup.match_status === 'forfeit') return 'border-warning/50';
  return props.matchup.round === 'final' ? 'border-accent-400' : 'border-line';
});
</script>
