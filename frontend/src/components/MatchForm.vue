<template>
  <AppCard data-testid="match-form">
    <form class="space-y-5" @submit.prevent="submitMatch">
      <fieldset>
        <legend class="mb-1 text-sm font-semibold">Action Type</legend>
        <div class="flex flex-wrap gap-x-6">
          <AppCheck
            v-model="formType"
            type="radio"
            name="form-type"
            value="schedule"
            data-testid="form-type-schedule"
            >Schedule New Fixture</AppCheck
          >
          <AppCheck
            v-model="formType"
            type="radio"
            name="form-type"
            value="score"
            data-testid="form-type-score"
            >Score Match</AppCheck
          >
        </div>
      </fieldset>

      <div class="grid gap-4 sm:grid-cols-2 lg:grid-cols-3">
        <AppField label="Season" for="match-season">
          <AppSelect
            id="match-season"
            v-model="selectedSeason"
            class="w-full"
            data-testid="season-select"
          >
            <option v-for="s in activeSeasons" :key="s.id" :value="s.id">
              {{ s.name }}
            </option>
          </AppSelect>
        </AppField>
        <AppField label="Age Group" for="match-age">
          <AppSelect
            id="match-age"
            v-model="selectedAgeGroup"
            class="w-full"
            data-testid="age-group-select"
          >
            <option v-for="a in ageGroups" :key="a.id" :value="a.id">
              {{ a.name }}
            </option>
          </AppSelect>
        </AppField>
        <AppField label="Match Type" for="match-type">
          <AppSelect
            id="match-type"
            v-model="selectedMatchType"
            class="w-full"
            data-testid="match-type-select"
          >
            <option v-for="t in matchTypes" :key="t.id" :value="t.id">
              {{ t.name }}
            </option>
          </AppSelect>
        </AppField>

        <AppField
          v-if="needsDivision"
          label="Division"
          for="match-division"
          :hint="`Required for ${matchType.name} matches, so the table is right`"
          data-testid="division-section"
        >
          <AppSelect
            id="match-division"
            v-model="selectedDivision"
            class="w-full"
            required
            data-testid="division-select"
          >
            <option :value="null" disabled>Select Division</option>
            <option v-for="d in divisions" :key="d.id" :value="d.id">
              {{ d.name }}{{ d.leagues?.name ? ` (${d.leagues.name})` : '' }}
            </option>
          </AppSelect>
        </AppField>
        <AppField
          label="Match Status"
          for="match-status"
          hint="Only completed matches count towards the table"
          data-testid="status-section"
        >
          <AppSelect
            id="match-status"
            v-model="selectedStatus"
            class="w-full"
            required
            data-testid="status-select"
          >
            <option v-for="status in STATUSES" :key="status" :value="status">
              {{ MATCH_STATUSES[status] }}
            </option>
          </AppSelect>
        </AppField>
      </div>

      <div class="grid gap-4 sm:grid-cols-2 lg:grid-cols-4">
        <AppField label="Date" for="match_date">
          <AppInput
            id="match_date"
            v-model="matchData.date"
            type="date"
            required
            data-testid="date-input"
          />
        </AppField>
        <AppField label="Kick-off Time" for="kickoff_time" optional>
          <AppInput
            id="kickoff_time"
            v-model="matchData.kickoffTime"
            type="time"
            data-testid="kickoff-time-input"
          />
        </AppField>
        <div v-for="side in SIDES" :key="side.id">
          <AppField :label="`${side.name} Team`" :for="`match-${side.id}-team`">
            <TeamCombobox
              v-model="matchData[`${side.id}Team`]"
              :input-id="`match-${side.id}-team`"
              :teams="teams"
              :other-teams="otherTeams"
              :label="`${side.name} team`"
              required
              :data-testid="`${side.id}-team-select`"
            />
          </AppField>
          <PlaysAtSelect
            v-if="playingUp"
            v-model="matchData[`${side.id}AgeGroup`]"
            :age-groups="ageGroups || []"
            :age-group-id="selectedAgeGroup"
            :label="`${side.name} team plays at`"
            :data-testid="`${side.id}-age-group-select`"
          />
        </div>
      </div>

      <div
        v-if="formType === 'score'"
        class="flex justify-center gap-6"
        data-testid="score-section"
      >
        <div v-for="side in SIDES" :key="side.id" class="w-28">
          <AppField :label="`${side.name} Score`" :for="`${side.id}_score`">
            <AppInput
              :id="`${side.id}_score`"
              v-model="matchData[`${side.id}Score`]"
              type="number"
              min="0"
              required
              class="text-center font-bold"
              :data-testid="`${side.id}-score-input`"
            />
          </AppField>
        </div>
      </div>

      <AppNotice
        v-if="message"
        :tone="error ? 'danger' : 'success'"
        data-testid="message"
        >{{ message }}</AppNotice
      >
      <div class="flex justify-end">
        <AppButton
          variant="primary"
          type="submit"
          :disabled="saving"
          data-testid="submit-button"
          >{{
            formType === 'schedule' ? 'Schedule Fixture' : 'Submit Score'
          }}</AppButton
        >
      </div>
    </form>
  </AppCard>
</template>

<script setup>
import { computed, onMounted, ref, watch } from 'vue';
import PlaysAtSelect from '@/components/matches/PlaysAtSelect.vue';
import AppButton from '@/components/ui/AppButton.vue';
import AppCard from '@/components/ui/AppCard.vue';
import AppCheck from '@/components/ui/AppCheck.vue';
import AppField from '@/components/ui/AppField.vue';
import AppInput from '@/components/ui/AppInput.vue';
import AppNotice from '@/components/ui/AppNotice.vue';
import AppSelect from '@/components/ui/AppSelect.vue';
import TeamCombobox from '@/components/ui/TeamCombobox.vue';
import { useReferenceList } from '@/composables/useReferenceList';
import { getApiBaseUrl } from '@/config/api';
import { useAuthStore } from '@/stores/auth';
import { MATCH_STATUSES, kickoffIso, scoreProblem } from '@/utils/matchEdit';
import { allowsPlayingUp, groupTeamsForMatch } from '@/utils/playingUp';

const SIDES = [
  { id: 'home', name: 'Home' },
  { id: 'away', name: 'Away' },
];
const STATUSES = ['scheduled', 'completed', 'postponed', 'cancelled'];

const { apiRequest } = useAuthStore();
const api = path => `${getApiBaseUrl()}/api/${path}`;

const formType = ref('schedule');
const blank = () => ({
  date: '',
  kickoffTime: '',
  homeTeam: '',
  awayTeam: '',
  // '' = same age group as the match (SB-1444)
  homeAgeGroup: '',
  awayAgeGroup: '',
  homeScore: null,
  awayScore: null,
});
const matchData = ref(blank());

const { list: activeSeasons, load: loadSeasons } =
  useReferenceList('active-seasons');
const { list: ageGroups, load: loadAgeGroups } = useReferenceList('age-groups');
const { list: matchTypes, load: loadMatchTypes } =
  useReferenceList('match-types');
const { list: divisions, load: loadDivisions } = useReferenceList('divisions');

const selectedSeason = ref(null);
const selectedAgeGroup = ref(null);
const selectedMatchType = ref(null);
const selectedDivision = ref(null);
const selectedStatus = ref('scheduled');

const matchType = computed(() =>
  matchTypes.value?.find(t => t.id === selectedMatchType.value)
);
// The API refuses these without one: their table is per division.
const needsDivision = computed(
  () => !!matchType.value?.counts_for_qualification
);
const playingUp = computed(() => allowsPlayingUp(matchType.value?.name));

// A score on a fixture that stays "scheduled" never reaches the table.
watch(formType, type => {
  if (type === 'score' && selectedStatus.value === 'scheduled')
    selectedStatus.value = 'completed';
  if (type === 'schedule' && selectedStatus.value === 'completed')
    selectedStatus.value = 'scheduled';
});

const teams = ref([]);
// Teams outside the age group, only where playing up happens (SB-1443).
const otherTeams = ref([]);
const message = ref('');
const error = ref(false);
const say = (text, failed) => {
  message.value = text;
  error.value = failed;
};

// An answer for an earlier choice must not land last.
let asked = 0;
const loadTeams = async () => {
  const mine = ++asked;
  const params = new URLSearchParams({
    match_type_id: selectedMatchType.value,
    age_group_id: selectedAgeGroup.value,
  });
  if (needsDivision.value && selectedDivision.value)
    params.set('division_id', selectedDivision.value);
  try {
    const [registered, all] = await Promise.all([
      apiRequest(api(`teams?${params}`)),
      // for_match_edit returns every team for any role; without it a club
      // manager's list is narrowed to their own club.
      playingUp.value
        ? apiRequest(api('teams?for_match_edit=true')).catch(() => [])
        : [],
    ]);
    if (mine !== asked) return;
    const grouped = groupTeamsForMatch({
      registered,
      all,
      playingUp: playingUp.value,
    });
    teams.value = grouped.registered;
    otherTeams.value = grouped.others;
  } catch (err) {
    console.error('Could not load teams:', err);
    if (mine === asked)
      say('Could not load the teams. Please refresh the page.', true);
  }
};

watch(needsDivision, needed => {
  selectedDivision.value = needed
    ? ((
        divisions.value?.find(d => d.name === 'Northeast') ||
        divisions.value?.[0]
      )?.id ?? null)
    : null;
});
watch([selectedMatchType, selectedAgeGroup, selectedDivision], () => {
  if (!selectedMatchType.value || !selectedAgeGroup.value) return;
  Object.assign(matchData.value, {
    homeTeam: '',
    awayTeam: '',
    homeAgeGroup: '',
    awayAgeGroup: '',
  });
  loadTeams();
});

const problem = () => {
  const { homeTeam, awayTeam, homeScore, awayScore } = matchData.value;
  if (
    !selectedSeason.value ||
    !selectedAgeGroup.value ||
    !selectedMatchType.value
  )
    return 'Missing required data. Please try refreshing the page.';
  if (needsDivision.value && !selectedDivision.value)
    return `Division is required for ${matchType.value.name} matches`;
  if (homeTeam === awayTeam) return 'Home and Away teams cannot be the same';
  return formType.value === 'score'
    ? scoreProblem(homeScore, awayScore, { required: true })
    : null;
};

// One team row covers U13 to U19, so the age group is part of the question.
const findMatch = () =>
  apiRequest(
    api(
      `check-match?${new URLSearchParams({
        date: matchData.value.date,
        homeTeam: matchData.value.homeTeam,
        awayTeam: matchData.value.awayTeam,
        age_group_id: selectedAgeGroup.value,
      })}`
    )
  );

const submitMatch = async () => {
  const wrong = problem();
  say(wrong || '', !!wrong);
  if (wrong) return;

  const { date, kickoffTime, homeTeam, awayTeam, ...typed } = matchData.value;
  const scoring = formType.value === 'score';
  const kickoff = kickoffIso(date, kickoffTime);
  const result = {
    home_score: scoring ? typed.homeScore : null,
    away_score: scoring ? typed.awayScore : null,
  };
  saving.value = true;
  try {
    const found = await findMatch();
    if (found.exists && !scoring) {
      say('This match is already scheduled for this date', true);
      return;
    }
    if (found.exists) {
      // Only what was typed here; the rest of the match stays as it is.
      await apiRequest(api(`matches/${found.match_id}`), {
        method: 'PATCH',
        body: JSON.stringify({
          ...result,
          match_status: selectedStatus.value,
          ...(kickoff && { scheduled_kickoff: kickoff }),
        }),
      });
    } else {
      await apiRequest(api('matches'), {
        method: 'POST',
        body: JSON.stringify({
          match_date: date,
          home_team_id: Number(homeTeam),
          away_team_id: Number(awayTeam),
          ...result,
          season_id: selectedSeason.value,
          age_group_id: selectedAgeGroup.value,
          match_type_id: selectedMatchType.value,
          status: selectedStatus.value,
          scheduled_kickoff: kickoff,
          ...(needsDivision.value && { division_id: selectedDivision.value }),
          // Only a side that played up is sent; the API stores the rest as
          // "same age group" (SB-1444).
          ...(playingUp.value &&
            typed.homeAgeGroup && { home_age_group_id: typed.homeAgeGroup }),
          ...(playingUp.value &&
            typed.awayAgeGroup && { away_age_group_id: typed.awayAgeGroup }),
        }),
      });
    }
    say(
      !scoring
        ? 'Match scheduled successfully'
        : found.exists
          ? 'Score updated successfully'
          : 'Score submitted successfully',
      false
    );
    matchData.value = blank();
    formType.value = 'schedule';
  } catch (err) {
    say(err.message || 'Could not save the match.', true);
  } finally {
    saving.value = false;
  }
};
const saving = ref(false);

onMounted(async () => {
  await Promise.all([
    loadSeasons(),
    loadAgeGroups(),
    loadMatchTypes(),
    loadDivisions(),
  ]);
  const first = (list, wanted) => (list?.find(wanted) || list?.[0])?.id ?? null;
  selectedSeason.value = first(activeSeasons.value, s => s.is_current);
  selectedAgeGroup.value = first(ageGroups.value, a => a.name === 'U14');
  selectedMatchType.value = first(matchTypes.value, t => t.name === 'League');
});
</script>
