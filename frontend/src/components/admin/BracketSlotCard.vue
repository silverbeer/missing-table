<template>
  <div
    :class="[
      'rounded-lg border bg-card p-3',
      completed ? 'border-success' : 'border-line',
    ]"
    :data-testid="`bracket-slot-${bracketSlot.id}`"
  >
    <div class="divide-y divide-line text-sm">
      <div
        v-for="side in ['home', 'away']"
        :key="side"
        :class="[
          'flex items-center justify-between gap-2 py-1.5',
          winner === side && 'font-bold text-success',
        ]"
      >
        <span class="min-w-0">
          <span
            v-if="bracketSlot[`${side}_seed`]"
            class="mr-1 text-xs font-normal text-fg-muted"
            >{{ bracketSlot[`${side}_seed`] }}</span
          >
          {{ bracketSlot[`${side}_team_name`] || 'TBD' }}
        </span>
        <span class="tabular-nums">{{
          bracketSlot[`${side}_score`] ?? '—'
        }}</span>
      </div>
    </div>

    <form v-if="editing" class="mt-2 space-y-2" @submit.prevent="save">
      <AppInput v-model="date" type="date" required aria-label="Match date" />
      <AppInput v-model="time" type="time" aria-label="Kick-off time" />
      <AppNotice v-if="error">{{ error }}</AppNotice>
      <div class="flex justify-end gap-2">
        <AppButton @click="editing = false">Cancel</AppButton>
        <AppButton variant="primary" type="submit" :disabled="saving">{{
          saving ? 'Saving…' : 'Save'
        }}</AppButton>
      </div>
    </form>
    <div
      v-else-if="bracketSlot.match_id"
      class="-mr-2 flex items-center justify-between text-xs text-fg-muted"
    >
      <span
        >{{ calendarDay(bracketSlot.match_date) }}
        <template v-if="bracketSlot.scheduled_kickoff">{{
          clock(bracketSlot.scheduled_kickoff)
        }}</template></span
      >
      <AppButton variant="quiet" aria-label="Edit date and time" @click="edit"
        >Edit</AppButton
      >
    </div>

    <div class="mt-1 flex flex-wrap items-center justify-between gap-2">
      <StatusBadge
        :tone="
          bracketSlot.match_id
            ? statusTone(bracketSlot.match_status)
            : 'neutral'
        "
        >{{
          bracketSlot.match_id
            ? statusLabel(bracketSlot.match_status || 'scheduled')
            : 'Awaiting teams'
        }}</StatusBadge
      >
      <AppButton
        v-if="winner && bracketSlot.round !== 'final'"
        :disabled="actionLoading"
        @click="$emit('advance', bracketSlot.id)"
        >Advance Winner</AppButton
      >
    </div>
  </div>
</template>

<script setup>
import { computed, ref } from 'vue';
import AppButton from '@/components/ui/AppButton.vue';
import AppInput from '@/components/ui/AppInput.vue';
import AppNotice from '@/components/ui/AppNotice.vue';
import StatusBadge from '@/components/ui/StatusBadge.vue';
import { getApiBaseUrl } from '@/config/api';
import { useAuthStore } from '@/stores/auth';
import { calendarDay, clock } from '@/utils/dates';
import {
  kickoffIso,
  localTime,
  statusLabel,
  statusTone,
} from '@/utils/matchEdit';

const props = defineProps({
  bracketSlot: { type: Object, required: true },
  actionLoading: { type: Boolean, default: false },
});
const emit = defineEmits(['advance', 'updated']);

const completed = computed(
  () => props.bracketSlot.match_status === 'completed'
);
// 'home', 'away', or null: not finished, no score, or a draw.
const winner = computed(() => {
  const { home_score: home, away_score: away } = props.bracketSlot;
  if (!completed.value || home == null || away == null || home === away)
    return null;
  return home > away ? 'home' : 'away';
});

const authStore = useAuthStore();
const editing = ref(false);
const date = ref('');
const time = ref('');
const saving = ref(false);
const error = ref('');

const edit = () => {
  date.value = props.bracketSlot.match_date || '';
  time.value = localTime(props.bracketSlot.scheduled_kickoff);
  error.value = '';
  editing.value = true;
};

const save = async () => {
  saving.value = true;
  error.value = '';
  const kickoff = kickoffIso(date.value, time.value);
  try {
    await authStore.apiRequest(
      `${getApiBaseUrl()}/api/matches/${props.bracketSlot.match_id}`,
      {
        method: 'PATCH',
        body: JSON.stringify({
          match_date: date.value,
          ...(kickoff && { scheduled_kickoff: kickoff }),
        }),
      }
    );
    editing.value = false;
    emit('updated');
  } catch (err) {
    error.value = err.message || 'Could not save the date.';
  } finally {
    saving.value = false;
  }
};
</script>
