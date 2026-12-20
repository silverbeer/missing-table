<template>
  <AppDialog
    title="Record Card"
    data-testid="card-dialog"
    @close="$emit('close')"
  >
    <TeamPicker v-model="teamId" :teams="teams" />
    <div role="group" aria-label="Card Type" class="grid grid-cols-2 gap-2">
      <AppChip
        v-for="card in CARDS"
        :key="card.type"
        block
        :selected="cardType === card.type"
        :data-testid="card.type"
        @click="cardType = card.type"
      >
        <span class="text-center font-semibold">
          <CardIcon :kind="card.kind" /> {{ card.label }}
        </span>
      </AppChip>
    </div>
    <MatchPlayerField
      v-if="team"
      id="card-player"
      v-model:picked="playerId"
      v-model:typed="typed"
      label="Player"
      placeholder="Enter player name or number"
      :squad="team.squad"
      :loading="loading"
    />
    <AppNotice
      v-if="secondYellow"
      tone="warning"
      data-testid="second-yellow-warning"
    >
      Second yellow: {{ playerLabel(secondYellow) || 'this player' }} will be
      sent off (the red is recorded automatically).
    </AppNotice>
    <AppField label="Reason" for="card-message" optional>
      <AppInput
        id="card-message"
        v-model="message"
        placeholder="e.g., Dangerous tackle"
      />
    </AppField>

    <template #footer>
      <AppButton @click="$emit('close')">Cancel</AppButton>
      <AppButton
        variant="primary"
        :disabled="!player"
        data-testid="confirm-card"
        @click="submit"
        >Record Card</AppButton
      >
    </template>
  </AppDialog>
</template>

<script setup>
import { computed, ref, watch } from 'vue';
import CardIcon from '@/components/match/CardIcon.vue';
import AppButton from '@/components/ui/AppButton.vue';
import AppChip from '@/components/ui/AppChip.vue';
import AppDialog from '@/components/ui/AppDialog.vue';
import AppField from '@/components/ui/AppField.vue';
import AppInput from '@/components/ui/AppInput.vue';
import AppNotice from '@/components/ui/AppNotice.vue';
import { chosenPlayer } from '@/utils/liveScoring';
import { playerLabel } from '@/utils/playerLabel';
import { isSecondYellow } from '@/utils/sendingOff';
import MatchPlayerField from './MatchPlayerField.vue';
import TeamPicker from './TeamPicker.vue';

const CARDS = [
  { type: 'yellow_card', kind: 'yellow', label: 'Yellow' },
  { type: 'red_card', kind: 'red', label: 'Red' },
];

const props = defineProps({
  // From useLiveSquads.
  teams: { type: Array, required: true },
  events: { type: Array, default: () => [] },
  loading: { type: Boolean, default: false },
});
const emit = defineEmits(['close', 'submit']);

const teamId = ref(null);
const cardType = ref('yellow_card');
const playerId = ref(null);
const typed = ref('');
const message = ref('');

const team = computed(() => props.teams.find(t => t.id === teamId.value));
const player = computed(
  () =>
    team.value && chosenPlayer(team.value.squad, playerId.value, typed.value)
);
// A second yellow is a sending-off; the backend records the red (SB-2116).
const secondYellow = computed(() => {
  const id = player.value?.playerId;
  if (cardType.value !== 'yellow_card' || !isSecondYellow(props.events, id)) {
    return null;
  }
  return team.value.squad.find(p => p.id === id) || {};
});

watch(teamId, () => {
  playerId.value = null;
  typed.value = '';
});

const submit = () =>
  emit('submit', {
    teamId: teamId.value,
    ...player.value,
    cardType: cardType.value,
    message: message.value.trim() || null,
  });
</script>
