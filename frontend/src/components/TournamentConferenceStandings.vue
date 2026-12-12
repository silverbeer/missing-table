<template>
  <!-- Conference vs conference (SB-1971): each row is a conference, treated
       like a team, from matches between two different conferences of one
       league. Computed on the server, so it works for a paged tournament. -->
  <div data-testid="conference-standings">
    <div class="mb-4 flex flex-col gap-3">
      <div
        role="group"
        aria-label="League"
        class="flex sm:inline-flex w-full sm:w-auto self-start rounded-full border border-line bg-surface-alt/60 p-0.5"
      >
        <button
          v-for="opt in LEAGUE_OPTIONS"
          :key="opt.value"
          type="button"
          :aria-pressed="opt.value === league ? 'true' : 'false'"
          :data-league="opt.value"
          data-testid="conference-league-option"
          :class="[
            'flex-auto min-w-0 h-10 sm:h-9 px-2.5 sm:px-3.5 rounded-full whitespace-nowrap text-sm font-semibold transition-colors',
            'focus:outline-none focus-visible:ring-2 focus-visible:ring-brand-500',
            opt.value === league
              ? 'bg-brand-600 text-white shadow-sm'
              : 'text-fg-muted hover:text-fg',
          ]"
          @click="league = opt.value"
        >
          <span class="sm:hidden">{{ opt.short }}</span>
          <span class="hidden sm:inline">{{ opt.label }}</span>
        </button>
      </div>

      <div
        v-if="ageGroups.length > 0"
        role="group"
        aria-label="Age group"
        class="flex gap-1 overflow-x-auto"
      >
        <button
          v-for="ag in ageOptions"
          :key="ag.id ?? 'all'"
          type="button"
          :aria-pressed="ag.id === ageGroupId ? 'true' : 'false'"
          data-testid="conference-age-option"
          :class="[
            'shrink-0 h-9 px-3 rounded-full text-sm font-semibold border focus:outline-none focus-visible:ring-2 focus-visible:ring-brand-500',
            ag.id === ageGroupId
              ? 'bg-brand-600 border-brand-600 text-white dark:bg-brand-500 dark:border-brand-500'
              : 'bg-card border-line text-fg hover:border-brand-400',
          ]"
          @click="ageGroupId = ag.id"
        >
          {{ ag.name }}
        </button>
      </div>
    </div>

    <div
      v-if="loading && !data"
      class="h-64 rounded-lg border border-line bg-surface-alt/60 animate-pulse"
      aria-busy="true"
      aria-label="Loading conference standings"
    ></div>

    <div
      v-else-if="error"
      class="text-center py-10 text-fg-muted"
      data-testid="conference-standings-error"
    >
      Could not load conference standings.
      <button
        type="button"
        class="ml-1 underline text-brand-600 dark:text-brand-400"
        @click="load"
      >
        Try again
      </button>
    </div>

    <!-- No conference of this league has a team here: say so, in words. -->
    <div
      v-else-if="data && data.conferences.length === 0"
      class="text-center py-10 text-fg-muted"
      data-testid="conference-standings-empty"
    >
      No {{ data.label }} conferences play {{ ageLabel }} at this tournament.
    </div>

    <template v-else-if="data">
      <div
        :class="[
          'overflow-x-auto bg-card rounded-lg border border-line mb-3 transition-opacity',
          loading ? 'opacity-60' : '',
        ]"
      >
        <table class="min-w-full text-xs sm:text-sm">
          <thead class="bg-surface-alt text-fg-muted">
            <tr>
              <th class="px-1.5 sm:px-2 py-2 w-7 text-center font-semibold">
                #
              </th>
              <th class="px-2 sm:px-3 py-2 text-left font-semibold">
                Conference
              </th>
              <th
                v-for="col in statCols"
                :key="col.key"
                :title="col.title"
                :class="[
                  'px-1.5 sm:px-2 py-2 text-center font-semibold w-9 sm:w-12',
                  col.mobileHidden ? 'hidden sm:table-cell' : '',
                ]"
              >
                {{ col.label }}
              </th>
            </tr>
          </thead>
          <tbody>
            <tr
              v-for="(row, idx) in data.conferences"
              :key="row.id"
              :data-conference-id="row.id"
              :data-mine="row.id === data.team_conference_id ? 'true' : null"
              data-testid="conference-row"
              :class="[
                'border-t border-line',
                row.id === data.team_conference_id
                  ? 'bg-brand-50 dark:bg-brand-900/30'
                  : 'hover:bg-surface-alt',
              ]"
            >
              <td
                class="px-1.5 sm:px-2 py-2 text-center text-fg-muted tabular-nums"
              >
                {{ row.mp ? idx + 1 : '' }}
              </td>
              <td
                :class="[
                  'px-2 sm:px-3 py-2 text-fg',
                  row.id === data.team_conference_id ? 'font-semibold' : '',
                ]"
              >
                <div
                  class="truncate max-w-[40vw] sm:max-w-[280px]"
                  :title="row.name"
                >
                  {{ displayName(row.name) }}
                  <span
                    v-if="row.id === data.team_conference_id"
                    class="ml-1 text-[10px] font-semibold uppercase tracking-wide text-brand-700 dark:text-brand-300"
                    >Yours</span
                  >
                </div>
              </td>
              <td
                v-for="col in statCols"
                :key="col.key"
                :class="[
                  'px-1.5 sm:px-2 py-2 text-center tabular-nums',
                  col.mobileHidden ? 'hidden sm:table-cell' : '',
                  col.key === 'ppg' ? 'font-bold text-fg' : 'text-fg-muted',
                ]"
              >
                {{ formatStat(row, col.key) }}
              </td>
            </tr>
          </tbody>
        </table>
      </div>

      <!-- Why the points are not 3 / 1 (SB-2122), as LeagueTable says it
           for Flex (SB-1027). -->
      <p
        v-if="data.shootout_points"
        class="text-xs text-fg-muted leading-relaxed mb-1"
        data-testid="conference-standings-shootout-note"
      >
        A match level after regulation goes to penalties: shootout winner 2 pts,
        loser 1. Counted as a draw in D; PKW / PKL say which way it went.
      </p>

      <!-- The denominator (CLAUDE.md rule 3): what the table counts and
           what it leaves out. -->
      <p
        class="text-xs text-fg-muted leading-relaxed"
        data-testid="conference-standings-coverage"
      >
        {{ coverageText }}
      </p>

      <!-- The table as it stands, to the Story, one conference lit
           (SB-2103). Admins only; the component hides itself otherwise. -->
      <ConferenceTablePost
        v-if="postable.length > 0"
        :tournament-id="tournamentId"
        :age-group-id="ageGroupId"
        :conferences="postable"
        :initial-conference-id="initialConferenceId ?? data.team_conference_id"
        :days="data.result_days || []"
      />
    </template>
  </div>
</template>

<script setup>
import { computed, ref, watch } from 'vue';
import { useAuthStore } from '@/stores/auth';
import { getApiBaseUrl } from '../config/api';
import ConferenceTablePost from './ConferenceTablePost.vue';
import {
  LEAGUE_OPTIONS,
  coverageSentence,
  initialConferenceLeague,
  shortConferenceName,
} from '../utils/conferenceStandings';

const props = defineProps({
  tournamentId: { type: Number, required: true },
  // [{ id, name }] — the tournament's age groups.
  ageGroups: { type: Array, default: () => [] },
  initialAgeGroupId: { type: Number, default: null },
  // The match list's league ('Homegrown' | 'Academy' | null).
  initialLeague: { type: String, default: null },
  myTeamId: { type: Number, default: null },
  // The match list's chosen conference: lit first in an Instagram post.
  initialConferenceId: { type: Number, default: null },
});

const STAT_COLS = [
  { key: 'mp', label: 'MP', title: 'Matches played' },
  { key: 'w', label: 'W' },
  { key: 'd', label: 'D' },
  { key: 'l', label: 'L' },
  // Shown only where the tournament scores shootouts (SB-2122).
  {
    key: 'sw',
    label: 'PKW',
    title: 'Draws won on penalties (2 pts)',
    pk: true,
  },
  {
    key: 'sl',
    label: 'PKL',
    title: 'Draws lost on penalties (1 pt)',
    pk: true,
  },
  { key: 'gf', label: 'GF', mobileHidden: true },
  { key: 'ga', label: 'GA', mobileHidden: true },
  { key: 'gd', label: 'GD' },
  { key: 'pts', label: 'PTS', mobileHidden: true },
  { key: 'ppg', label: 'PPM', title: 'Points per match' },
];

const authStore = useAuthStore();

const statCols = computed(() =>
  STAT_COLS.filter(col => !col.pk || data.value?.shootout_points)
);

const league = ref(initialConferenceLeague(props.initialLeague));
const ageGroupId = ref(props.initialAgeGroupId);
const data = ref(null);
const loading = ref(false);
const error = ref(false);

const ageOptions = computed(() => [
  { id: null, name: 'All ages' },
  ...props.ageGroups.map(ag => ({ id: ag.id, name: ag.name })),
]);

const ageLabel = computed(() => {
  const ag = props.ageGroups.find(a => a.id === ageGroupId.value);
  return ag ? `at ${ag.name}` : 'in any age group';
});

const coverageText = computed(() =>
  data.value ? coverageSentence(data.value.coverage, data.value.label) : ''
);

const displayName = name => shortConferenceName(name, league.value);

// Conferences with a match to show; the Pro Player Pathway has no Story card.
const postable = computed(() =>
  league.value === 'ppp'
    ? []
    : (data.value?.conferences || [])
        .filter(c => c.mp > 0)
        .map(c => ({ id: c.id, name: displayName(c.name) }))
);

const formatStat = (row, key) => {
  const value = row[key];
  // No matches is no rate: an em dash, never 0.00.
  if (key === 'ppg') return value == null ? '—' : value.toFixed(2);
  if (key === 'gd' && value > 0) return `+${value}`;
  return value;
};

// Only the newest request may land: a quick toggle must not be overwritten
// by the answer to the one before it.
let requestSeq = 0;

const load = async () => {
  const seq = ++requestSeq;
  loading.value = true;
  error.value = false;
  const params = new URLSearchParams({ league: league.value });
  if (ageGroupId.value != null) params.set('age_group_id', ageGroupId.value);
  if (props.myTeamId != null) params.set('team_id', props.myTeamId);
  try {
    const result = await authStore.apiRequest(
      `${getApiBaseUrl()}/api/tournaments/${props.tournamentId}/conference-standings?${params}`,
      { method: 'GET' }
    );
    if (seq !== requestSeq) return;
    data.value = result;
  } catch {
    if (seq !== requestSeq) return;
    error.value = true;
  } finally {
    if (seq === requestSeq) loading.value = false;
  }
};

watch([league, ageGroupId, () => props.tournamentId], load, {
  immediate: true,
});
</script>
