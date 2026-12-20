<template>
  <AppDialog
    title="Record Goal"
    data-testid="goal-dialog"
    @close="$emit('close')"
  >
    <TeamPicker v-model="teamId" :teams="teams" />
    <template v-if="team">
      <MatchPlayerField
        id="goal-scorer"
        v-model:picked="scorerId"
        v-model:typed="typed"
        label="Goal Scorer"
        :squad="team.squad"
        :loading="loading"
      />
      <AppField v-if="canPickAssist" label="Assist" for="goal-assist" optional>
        <AppSelect id="goal-assist" v-model="assistId" class="w-full">
          <option :value="null">No assist</option>
          <option v-for="p in assistOptions" :key="p.id" :value="p.id">
            {{ playerLabel(p) }}
          </option>
        </AppSelect>
      </AppField>
    </template>
    <AppField label="Description" for="goal-message" optional>
      <AppInput
        id="goal-message"
        v-model="message"
        placeholder="e.g., Header from corner"
      />
    </AppField>

    <template #footer>
      <AppButton @click="$emit('close')">Cancel</AppButton>
      <AppButton
        variant="primary"
        :disabled="!scorer"
        data-testid="confirm-goal"
        @click="submit"
        >Record Goal</AppButton
      >
    </template>
  </AppDialog>
</template>

<script setup>
import { computed, ref, watch } from 'vue';
import AppButton from '@/components/ui/AppButton.vue';
import AppDialog from '@/components/ui/AppDialog.vue';
import AppField from '@/components/ui/AppField.vue';
import AppInput from '@/components/ui/AppInput.vue';
import AppSelect from '@/components/ui/AppSelect.vue';
import { chosenPlayer } from '@/utils/liveScoring';
import { assistCandidates } from '@/utils/onPitch';
import { playerLabel } from '@/utils/playerLabel';
import MatchPlayerField from './MatchPlayerField.vue';
import TeamPicker from './TeamPicker.vue';

const props = defineProps({
  // From useLiveSquads.
  teams: { type: Array, required: true },
  loading: { type: Boolean, default: false },
});
const emit = defineEmits(['close', 'submit']);

const teamId = ref(null);
const scorerId = ref(null);
const typed = ref('');
const assistId = ref(null);
const message = ref('');

const team = computed(() => props.teams.find(t => t.id === teamId.value));
const scorer = computed(
  () =>
    team.value && chosenPlayer(team.value.squad, scorerId.value, typed.value)
);

// Not the scorer: the API refuses that. With a lineup saved, only who is on the
// pitch can have assisted, as on Android (SB-2119).
const assistOptions = computed(() =>
  team.value
    ? assistCandidates(
        team.value.squad,
        p => p.id,
        team.value.pitch,
        scorerId.value
      )
    : []
);
// The API takes a squad player's assist only for a squad player's goal.
const canPickAssist = computed(
  () => !!scorer.value?.playerId && assistOptions.value.length > 0
);

watch(teamId, () => {
  scorerId.value = null;
  typed.value = '';
});
// The assister may be the one who scored, or no longer a choice at all.
watch([scorerId, assistOptions], () => {
  if (
    !canPickAssist.value ||
    !assistOptions.value.some(p => p.id === assistId.value)
  ) {
    assistId.value = null;
  }
});

const submit = () => {
  const { playerId, playerName } = scorer.value;
  const player = team.value.squad.find(p => p.id === playerId);
  emit('submit', {
    teamId: teamId.value,
    playerId,
    playerName: player
      ? player.display_name || playerLabel(player)
      : playerName,
    assistPlayerId: playerId ? assistId.value : null,
    message: message.value.trim() || null,
  });
};
</script>
