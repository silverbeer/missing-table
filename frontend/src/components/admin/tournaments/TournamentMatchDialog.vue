<template>
  <AdminRecordDialog
    :title="match ? 'Edit Match' : 'Add Match'"
    max-width="max-w-[680px]"
    :save-label="match ? 'Update' : 'Add Match'"
    :saving="saving"
    :error="error"
    @save="save"
    @close="$emit('close')"
  >
    <div
      v-if="match"
      class="flex flex-wrap items-center justify-between gap-3 rounded-lg border border-line bg-surface-alt px-3"
    >
      <strong data-testid="tournament-match-sides"
        >{{ sides[0] }} vs {{ sides[1] }}</strong
      >
      <AppButton variant="quiet" @click="swap">Swap home and away</AppButton>
    </div>
    <!-- Both sides named directly: a tournament often has no "our team", an
         admin loading a bracket may track neither (SB-819). -->
    <div v-else class="grid gap-4 sm:grid-cols-2">
      <AppField
        v-for="side in ['home', 'away']"
        :key="side"
        :label="side === 'home' ? 'Home Team' : 'Away Team'"
        :for="`tournament-${side}-team`"
      >
        <TeamCombobox
          v-model="form[`${side}_team_id`]"
          v-model:create-name="form[`${side}_team_name`]"
          :input-id="`tournament-${side}-team`"
          :teams="teams"
          :age-group-id="form.age_group_id"
          include-other-age-groups
          allow-create
          required
        />
      </AppField>
    </div>

    <div v-if="!match" class="grid grid-cols-2 gap-4">
      <AppField label="Age Group" for="tournament-match-age">
        <AppSelect
          id="tournament-match-age"
          v-model="form.age_group_id"
          class="w-full"
          required
        >
          <option :value="null" disabled>— select —</option>
          <option v-for="ag in ageGroups" :key="ag.id" :value="ag.id">
            {{ ag.name }}
          </option>
        </AppSelect>
      </AppField>
      <AppField label="Season" for="tournament-match-season">
        <AppSelect
          id="tournament-match-season"
          v-model="form.season_id"
          class="w-full"
          required
        >
          <option :value="null" disabled>— select —</option>
          <option v-for="s in seasons" :key="s.id" :value="s.id">
            {{ s.name }}
          </option>
        </AppSelect>
      </AppField>
    </div>

    <div class="grid grid-cols-2 gap-4">
      <AppField label="Match Date" for="tournament-match-date">
        <AppInput
          id="tournament-match-date"
          v-model="form.match_date"
          type="date"
          required
        />
      </AppField>
      <AppField label="Kick-off Time" for="tournament-match-time" optional>
        <AppInput
          id="tournament-match-time"
          v-model="form.kickoff_time"
          type="time"
        />
      </AppField>
      <AppField label="Round" for="tournament-match-round">
        <AppSelect
          id="tournament-match-round"
          v-model="form.tournament_round"
          class="w-full"
        >
          <option value="">— none —</option>
          <option v-for="(label, key) in ROUNDS" :key="key" :value="key">
            {{ label }}
          </option>
        </AppSelect>
      </AppField>
      <AppField label="Group" for="tournament-match-group" optional>
        <AppInput
          id="tournament-match-group"
          v-model="form.tournament_group"
          placeholder="e.g. Group A"
        />
      </AppField>
    </div>

    <div class="grid grid-cols-2 gap-4 sm:grid-cols-3">
      <AppField label="Home Score" for="tournament-home-score">
        <AppInput
          id="tournament-home-score"
          v-model="form.home_score"
          type="number"
          min="0"
          placeholder="—"
        />
      </AppField>
      <AppField label="Away Score" for="tournament-away-score">
        <AppInput
          id="tournament-away-score"
          v-model="form.away_score"
          type="number"
          min="0"
          placeholder="—"
        />
      </AppField>
      <AppField label="Status" for="tournament-match-status">
        <AppSelect
          id="tournament-match-status"
          v-model="form.match_status"
          class="w-full"
        >
          <option v-for="(label, id) in MATCH_STATUSES" :key="id" :value="id">
            {{ label }}
          </option>
        </AppSelect>
      </AppField>
    </div>

    <fieldset
      v-if="isDraw(form)"
      class="rounded-lg border border-line p-3"
      data-testid="tournament-penalties"
    >
      <legend class="px-1 text-sm font-semibold">
        Penalty shootout
        <span class="font-normal text-fg-muted">(optional)</span>
      </legend>
      <div class="grid grid-cols-2 gap-4">
        <AppField label="Home Pens" for="tournament-home-pens">
          <AppInput
            id="tournament-home-pens"
            v-model="form.home_penalty_score"
            type="number"
            min="0"
            placeholder="—"
          />
        </AppField>
        <AppField label="Away Pens" for="tournament-away-pens">
          <AppInput
            id="tournament-away-pens"
            v-model="form.away_penalty_score"
            type="number"
            min="0"
            placeholder="—"
          />
        </AppField>
      </div>
    </fieldset>
  </AdminRecordDialog>
</template>

<script setup>
import { computed, ref } from 'vue';
import AppButton from '@/components/ui/AppButton.vue';
import AppField from '@/components/ui/AppField.vue';
import AppInput from '@/components/ui/AppInput.vue';
import AppSelect from '@/components/ui/AppSelect.vue';
import TeamCombobox from '@/components/ui/TeamCombobox.vue';
import { getApiBaseUrl } from '@/config/api';
import { useAuthStore } from '@/stores/auth';
import {
  isDraw,
  newTournamentMatch,
  swapSides,
  tournamentMatchForm,
  tournamentMatchUpdate,
} from '@/utils/adminTournaments';
import { MATCH_STATUSES, scoreProblem } from '@/utils/matchEdit';
import { ROUND_LABELS_LONG as ROUNDS } from '@/utils/tournamentRounds';
import AdminRecordDialog from '../AdminRecordDialog.vue';

/** Add a match to a tournament, or edit one (SB-2264). */
const props = defineProps({
  tournament: { type: Object, required: true },
  match: { type: Object, default: null },
  teams: { type: Array, required: true },
  seasons: { type: Array, required: true },
  ageGroups: { type: Array, required: true },
});
const emit = defineEmits(['saved', 'close']);

const authStore = useAuthStore();
const form = ref(tournamentMatchForm(props.match, props.tournament));
const saving = ref(false);
const error = ref('');

// Only here until it is saved: Cancel leaves the match as it was.
const swapped = ref(false);
const swap = () => {
  swapped.value = !swapped.value;
  form.value = swapSides(form.value);
};
const sides = computed(() => {
  const names = [props.match?.home_team?.name, props.match?.away_team?.name];
  return swapped.value ? names.reverse() : names;
});

const save = async () => {
  error.value =
    scoreProblem(form.value.home_score, form.value.away_score) || '';
  if (error.value) return;
  saving.value = true;
  const url = `${getApiBaseUrl()}/api/admin/tournaments/${props.tournament.id}/matches`;
  try {
    await authStore.apiRequest(props.match ? `${url}/${props.match.id}` : url, {
      method: props.match ? 'PUT' : 'POST',
      body: JSON.stringify(
        props.match
          ? tournamentMatchUpdate(form.value, swapped.value)
          : newTournamentMatch(form.value)
      ),
    });
    emit('saved');
  } catch (err) {
    error.value = err.message || 'Could not save the match.';
  } finally {
    saving.value = false;
  }
};
</script>
