<template>
  <div class="space-y-2">
    <!-- Half-time break countdown (SB-1353) -->
    <p
      v-if="matchPeriod === 'Halftime' && breakLeft !== null"
      :class="[
        'text-center text-[15px] font-semibold tabular-nums',
        overdue ? 'text-danger' : 'text-warning',
      ]"
      data-testid="halftime-countdown"
    >
      <template v-if="overdue"
        >2nd half overdue &middot; {{ countdownText(breakLeft) }}</template
      >
      <template v-else
        >Half time &middot; {{ countdownText(breakLeft) }} left</template
      >
    </p>

    <div class="flex justify-center gap-2">
      <LiveButton
        v-if="matchPeriod === 'Not Started'"
        variant="primary"
        data-testid="start-match"
        @click="dialog = 'start'"
        >Start Match</LiveButton
      >
      <LiveButton
        v-if="matchPeriod === '1st Half'"
        data-testid="half-time"
        @click="halftime"
        >Half-time</LiveButton
      >
      <template v-if="matchPeriod === 'Halftime'">
        <LiveButton
          :variant="overdue ? 'danger' : 'primary'"
          data-testid="start-second-half"
          @click="secondHalf"
          >Start 2nd Half</LiveButton
        >
        <LiveButton
          title="Roll back to first half if half-time was clicked by mistake"
          data-testid="back-to-first-half"
          @click="backToFirstHalf"
          >Back to 1st Half</LiveButton
        >
      </template>
      <LiveButton
        v-if="matchPeriod === '2nd Half'"
        variant="danger"
        data-testid="end-match"
        @click="$emit('end')"
        >End Match</LiveButton
      >
      <LiveButton
        v-if="matchPeriod === 'Full Time'"
        data-testid="reopen-match"
        @click="reopen"
        >Reopen Match</LiveButton
      >
    </div>

    <StartMatchDialog
      v-if="dialog === 'start'"
      :match-state="matchState"
      @close="dialog = null"
      @start="send({ action: 'start_first_half', half_duration: $event })"
    />

    <!-- Backdated 2nd-half start (SB-1353) -->
    <AppDialog
      v-if="dialog === 'second-half'"
      title="Start the 2nd half"
      max-width="max-w-[420px]"
      data-testid="second-half-modal"
      @close="dialog = null"
    >
      <p>
        The {{ BREAK_MINUTES }}-minute break ended at
        <strong>{{ clock(breakEnd) }}</strong> &mdash; when did the 2nd half
        kick off?
      </p>
      <div class="grid gap-2">
        <AppButton
          variant="primary"
          data-testid="second-half-at-break-end"
          @click="
            send({
              action: 'start_second_half',
              occurred_at: breakEnd.toISOString(),
            })
          "
          >At {{ clock(breakEnd) }} (end of break)</AppButton
        >
        <AppButton
          data-testid="second-half-now"
          @click="send('start_second_half')"
          >Just now</AppButton
        >
        <AppButton
          variant="quiet"
          data-testid="second-half-cancel"
          @click="dialog = null"
          >Cancel</AppButton
        >
      </div>
    </AppDialog>
  </div>
</template>

<script setup>
import { computed, onUnmounted, ref, watch } from 'vue';
import AppButton from '@/components/ui/AppButton.vue';
import AppDialog from '@/components/ui/AppDialog.vue';
import { ask } from '@/composables/useMessages';
import { clock } from '@/utils/dates';
import {
  BREAK_MINUTES,
  countdownText,
  expectedSecondHalfStart,
  isOverdue,
  remainingSeconds,
  shouldOfferBackdate,
} from '@/utils/halftimeBreak';
import {
  formatClock,
  isEarlyHalftime,
  secondsPlayed,
} from '@/utils/liveScoring';
import LiveButton from './LiveButton.vue';
import StartMatchDialog from './StartMatchDialog.vue';

/**
 * The button that moves the match on, and the one that takes it back. `clock`
 * is an action name, or an object with `action` and its details.
 */
const props = defineProps({
  matchState: { type: Object, required: true },
  matchPeriod: { type: String, required: true },
});
const emit = defineEmits(['clock', 'end', 'reopen']);

// 'start' or 'second-half', while that dialog is open.
const dialog = ref(null);
const send = action => {
  dialog.value = null;
  emit('clock', action);
};

const halftime = async () => {
  const played = secondsPlayed(props.matchState.kickoff_time);
  const half = props.matchState.half_duration ?? 45;
  const early = isEarlyHalftime(played, half);
  if (
    early &&
    !(await ask({
      title: 'Half-time already?',
      message: `Only ${formatClock(played)} has been played. Each half is set to ${half}:00. If this was a mistake, hit Cancel and keep playing — the clock keeps running.`,
      confirmText: 'Yes, start half-time',
    }))
  ) {
    return;
  }
  send('start_halftime');
};

const backToFirstHalf = async () => {
  const resumesAt = formatClock(secondsPlayed(props.matchState.kickoff_time));
  if (
    await ask({
      title: 'Back to first half?',
      message: `The match clock will resume at ${resumesAt} match time (counted from kick-off). Use this if half-time was clicked by mistake. Goals and cards are unaffected.`,
      confirmText: 'Yes, roll back',
    })
  ) {
    send('cancel_halftime');
  }
};

const reopen = async () => {
  if (
    await ask({
      title: 'Reopen Match?',
      message:
        'The match will return to the 2nd Half so you can keep scoring. The existing score and events are preserved.',
      confirmText: 'Reopen Match',
    })
  ) {
    emit('reopen');
  }
};

const now = ref(Date.now());
let timer = null;
watch(
  () => props.matchPeriod,
  period => {
    clearInterval(timer);
    if (period !== 'Halftime') return;
    now.value = Date.now();
    timer = setInterval(() => (now.value = Date.now()), 1000);
  },
  { immediate: true }
);
onUnmounted(() => clearInterval(timer));

const breakLeft = computed(() =>
  remainingSeconds(props.matchState.halftime_start, now.value)
);
const overdue = computed(() => isOverdue(breakLeft.value));

const breakEnd = ref(null);
const secondHalf = () => {
  const start = props.matchState.halftime_start;
  if (!shouldOfferBackdate(start, Date.now())) return send('start_second_half');
  breakEnd.value = expectedSecondHalfStart(start, Date.now());
  dialog.value = 'second-half';
};
</script>
