<template>
  <AdminRecordDialog
    v-if="show && match"
    title="Edit Match"
    max-width="max-w-[640px]"
    save-label="Update Match"
    :saving="saving"
    :error="error"
    data-testid="edit-modal"
    @save="save"
    @close="$emit('close')"
  >
    <!-- Which match this is. One team row covers U13 to U19, so the same clubs
         can meet twice on a day. A score was once typed into the wrong one of
         those (SB-911). -->
    <p class="text-sm text-fg-muted" data-testid="edit-modal-subtitle">
      <strong class="text-fg">{{ homeName }} vs {{ awayName }}</strong>
      <template v-if="match.age_group_name">
        · <strong class="text-fg">{{ match.age_group_name }}</strong></template
      >
      <template v-if="match.match_date"> · {{ match.match_date }}</template>
      <template v-if="match.match_type_name">
        · {{ match.match_type_name }}</template
      >
    </p>
    <MatchAudit
      v-if="match.match_id || match.created_at || match.updated_at"
      :match="match"
      :is-admin="!!isAdmin"
    />

    <div class="grid gap-4 sm:grid-cols-3">
      <AppField label="Date" for="edit-date">
        <AppInput
          id="edit-date"
          v-model="form.match_date"
          type="date"
          required
          data-testid="date-input"
        />
      </AppField>
      <AppField label="Kick-off Time" for="edit-time" optional>
        <AppInput
          id="edit-time"
          v-model="form.kickoff_time"
          type="time"
          data-testid="kickoff-time-input"
        />
      </AppField>
      <AppField label="Match Type" for="edit-type">
        <AppSelect
          id="edit-type"
          v-model="form.match_type_id"
          class="w-full"
          required
          data-testid="match-type-select"
        >
          <option v-for="t in matchTypes" :key="t.id" :value="t.id">
            {{ t.name }}
          </option>
        </AppSelect>
      </AppField>
    </div>

    <div class="grid gap-4 sm:grid-cols-2">
      <div v-for="side in SIDES" :key="side.id">
        <AppField :label="`${side.name} Team`" :for="`edit-${side.id}-team`">
          <TeamCombobox
            v-model="form[`${side.id}_team_id`]"
            :input-id="`edit-${side.id}-team`"
            :teams="offered"
            :other-teams="others"
            :label="`${side.name} team`"
            required
            :data-testid="`${side.id}-team-select`"
          />
        </AppField>
        <PlaysAtSelect
          v-if="showPlaysAt"
          v-model="form[`${side.id}_age_group_id`]"
          :age-groups="ageGroups"
          :age-group-id="form.age_group_id"
          :label="`${side.name} team plays at`"
          :data-testid="`edit-${side.id}-age-group-select`"
        />
      </div>
    </div>

    <!-- The boxes name the team in each picker now, not the one the match
         opened with: they have to follow a swap (SB-912). -->
    <div class="grid grid-cols-2 items-end gap-4">
      <div>
        <label
          for="edit-home-score"
          class="mb-1 block text-sm font-semibold"
          data-testid="home-score-label"
          >{{ homeName }}
          <span class="font-normal text-fg-muted">(home)</span></label
        >
        <AppInput
          id="edit-home-score"
          v-model="form.home_score"
          type="number"
          min="0"
          placeholder="Not played"
        />
      </div>
      <div>
        <label
          for="edit-away-score"
          class="mb-1 block text-sm font-semibold"
          data-testid="away-score-label"
          >{{ awayName }}
          <span class="font-normal text-fg-muted">(away)</span></label
        >
        <AppInput
          id="edit-away-score"
          v-model="form.away_score"
          type="number"
          min="0"
          placeholder="Not played"
        />
      </div>
    </div>

    <div class="grid grid-cols-2 gap-4">
      <AppField label="Season" for="edit-season">
        <AppSelect
          id="edit-season"
          v-model="form.season_id"
          class="w-full"
          required
        >
          <option v-for="s in seasons" :key="s.id" :value="s.id">
            {{ s.name }}
          </option>
        </AppSelect>
      </AppField>
      <AppField label="Age Group" for="edit-age">
        <AppSelect
          id="edit-age"
          v-model="form.age_group_id"
          class="w-full"
          required
        >
          <option v-for="a in ageGroups" :key="a.id" :value="a.id">
            {{ a.name }}
          </option>
        </AppSelect>
      </AppField>
    </div>

    <AppField
      label="Match Status"
      for="edit-status"
      hint='Set to "Live" when the match is in progress'
    >
      <AppSelect
        id="edit-status"
        v-model="form.match_status"
        class="w-full"
        required
        data-testid="status-select"
      >
        <option v-for="(label, id) in MATCH_STATUSES" :key="id" :value="id">
          {{ label }}
        </option>
      </AppSelect>
    </AppField>
  </AdminRecordDialog>
</template>

<script setup>
import { computed, ref, watch } from 'vue';
import AdminRecordDialog from '@/components/admin/AdminRecordDialog.vue';
import MatchAudit from '@/components/matches/MatchAudit.vue';
import PlaysAtSelect from '@/components/matches/PlaysAtSelect.vue';
import AppField from '@/components/ui/AppField.vue';
import AppInput from '@/components/ui/AppInput.vue';
import AppSelect from '@/components/ui/AppSelect.vue';
import TeamCombobox from '@/components/ui/TeamCombobox.vue';
import { getApiBaseUrl } from '@/config/api';
import { useAuthStore } from '@/stores/auth';
import {
  MATCH_STATUSES,
  matchForm,
  matchPatch,
  scoreProblem,
} from '@/utils/matchEdit';
import { allowsPlayingUp } from '@/utils/playingUp';

/** The one match editor: Fixtures and the admin list both open it (SB-2264). */
const props = defineProps({
  show: { type: Boolean, default: false },
  match: { type: Object, default: null },
  // Offered when the list for this match cannot be loaded.
  teams: { type: Array, default: () => [] },
  // Offered after the usual ones, for putting a wrong team right.
  otherTeams: { type: Array, default: () => [] },
  seasons: { type: Array, default: () => [] },
  matchTypes: { type: Array, default: () => [] },
  ageGroups: { type: Array, default: () => [] },
});
const emit = defineEmits(['close', 'updated']);

const SIDES = [
  { id: 'home', name: 'Home' },
  { id: 'away', name: 'Away' },
];

const authStore = useAuthStore();
const { isAdmin } = authStore;
const form = ref({});
const offered = ref([]);
const saving = ref(false);
const error = ref('');

// The match's own teams are always offered: a picker that cannot show the team
// it holds blocks the save without a word (SB-1011).
const withOwnTeams = (list, match) => {
  const rows = [...list];
  for (const side of ['home', 'away']) {
    const id = match[`${side}_team_id`];
    if (id && !rows.some(t => t.id === id))
      rows.push({ id, name: match[`${side}_team_name`] || `Team ${id}` });
  }
  return rows.sort((a, b) => (a.name || '').localeCompare(b.name || ''));
};
const others = computed(() =>
  props.otherTeams.filter(t => !offered.value.some(o => o.id === t.id))
);

const loadTeams = async match => {
  const params = new URLSearchParams({ for_match_edit: 'true' });
  for (const field of ['match_type_id', 'age_group_id', 'division_id']) {
    if (match[field]) params.set(field, match[field]);
  }
  let list = null;
  try {
    list = await authStore.apiRequest(`${getApiBaseUrl()}/api/teams?${params}`);
  } catch (err) {
    console.error('Could not load the teams for this match:', err);
  }
  // Another match may have been opened meanwhile.
  if (match === props.match)
    offered.value = withOwnTeams(
      Array.isArray(list) ? list : props.teams,
      match
    );
};

watch(
  [() => props.match, () => props.show],
  ([match]) => {
    if (!match) return;
    form.value = matchForm(match);
    error.value = '';
    offered.value = withOwnTeams([], match);
    loadTeams(match);
  },
  { immediate: true }
);

const nameOf = side =>
  offered.value
    .concat(others.value)
    .find(t => t.id === form.value[`${side}_team_id`])?.name ||
  props.match?.[`${side}_team_name`] ||
  '';
const homeName = computed(() => nameOf('home'));
const awayName = computed(() => nameOf('away'));

// Where teams play up, or where a side already does, so it can be undone. Not
// for a match that does not say: an empty picker would clear what is stored.
const showPlaysAt = computed(() => {
  if (props.match?.home_age_group_id === undefined) return false;
  const type = props.matchTypes.find(t => t.id === form.value.match_type_id);
  return (
    allowsPlayingUp(type?.name) ||
    !!props.match.home_age_group_id ||
    !!props.match.away_age_group_id
  );
});

const save = async () => {
  error.value =
    scoreProblem(form.value.home_score, form.value.away_score) || '';
  if (error.value) return;
  saving.value = true;
  try {
    const updated = await authStore.apiRequest(
      `${getApiBaseUrl()}/api/matches/${props.match.id}`,
      {
        method: 'PATCH',
        body: JSON.stringify(
          matchPatch(form.value, { playsAt: showPlaysAt.value })
        ),
      }
    );
    emit('updated', updated);
    emit('close');
  } catch (err) {
    const signedOut = /401|Invalid or expired token|Session expired/.test(
      err.message
    );
    error.value = signedOut
      ? 'Your session has expired. Please refresh the page or log out and log back in to continue.'
      : err.message || 'Could not update the match.';
  } finally {
    saving.value = false;
  }
};
</script>
