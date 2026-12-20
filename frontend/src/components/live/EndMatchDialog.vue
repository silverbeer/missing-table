<template>
  <AppDialog
    :title="pens ? 'Level at full-time' : 'End Match?'"
    max-width="max-w-[420px]"
    data-testid="end-match-modal"
    @close="$emit('close')"
  >
    <p>
      Final score:
      <strong>
        {{ matchState.home_team_name }} {{ matchState.home_score ?? 0 }} -
        {{ matchState.away_score ?? 0 }} {{ matchState.away_team_name }}
      </strong>
      <template v-if="matchPeriod === 'Penalties'">
        <br />
        Penalties:
        <strong data-testid="end-match-pens">
          {{ matchState.home_penalty_score ?? 0 }} -
          {{ matchState.away_penalty_score ?? 0 }}
        </strong>
      </template>
    </p>
    <p class="text-sm text-fg-muted">
      <template v-if="pens"
        >Going to penalties? Record each kick, then end the match. Or end it now
        as a draw.</template
      >
      <template v-else
        >The match will be marked complete. If you ended it by mistake you can
        reopen it afterwards.</template
      >
    </p>
    <div
      v-if="pens"
      class="flex items-center justify-between gap-3 rounded-lg bg-surface-alt p-3"
      data-testid="best-of"
    >
      <AppButton
        aria-label="Fewer kicks"
        :disabled="bestOf <= 1"
        data-testid="best-of-down"
        @click="bestOf--"
        >&minus;</AppButton
      >
      <span class="text-center">
        <strong class="block" data-testid="best-of-value"
          >Best of {{ bestOf }}</strong
        >
        <span class="text-xs text-fg-muted"
          >Kicks each before sudden death</span
        >
      </span>
      <AppButton
        aria-label="More kicks"
        :disabled="bestOf >= 10"
        data-testid="best-of-up"
        @click="bestOf++"
        >+</AppButton
      >
    </div>
    <div class="grid gap-2">
      <AppButton
        v-if="pens"
        variant="primary"
        data-testid="go-to-pens"
        @click="$emit('pens')"
        >Go to Pens</AppButton
      >
      <AppButton
        variant="danger"
        data-testid="confirm-end-match"
        @click="$emit('end')"
        >{{ pens ? 'End as a draw' : 'End Match' }}</AppButton
      >
      <AppButton @click="$emit('close')">Cancel</AppButton>
    </div>
  </AppDialog>
</template>

<script setup>
import { computed } from 'vue';
import AppButton from '@/components/ui/AppButton.vue';
import AppDialog from '@/components/ui/AppDialog.vue';
import { offersPens } from '@/utils/liveScoring';

const props = defineProps({
  matchState: { type: Object, required: true },
  matchPeriod: { type: String, required: true },
});
defineEmits(['close', 'end', 'pens']);
// Kicks a side before sudden death. The age groups differ (Fest: 3 at U15, 5 at
// U16), so the scorer sets it, and it is kept if this is closed and reopened.
const bestOf = defineModel('bestOf', { type: Number, required: true });

const pens = computed(() => offersPens(props.matchState, props.matchPeriod));
</script>
