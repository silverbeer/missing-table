<template>
  <!--
    Club Day (SB-1953): every match one club plays on one day of a tournament,
    across all its age groups and stages, in kickoff order. Stage headers only
    when the day has more than one stage. "Share day" draws the Instagram card.
  -->
  <section data-testid="club-day">
    <div
      class="sticky top-0 z-30 -mx-2 sm:-mx-4 px-2 sm:px-4 pt-1 pb-2 mb-3 bg-card border-b border-line space-y-1.5"
    >
      <div class="flex flex-wrap items-center gap-2 min-w-0 pt-1">
        <button
          type="button"
          class="max-sm:basis-full flex-1 sm:flex-initial min-w-0 inline-flex items-center gap-2 h-11 pl-1.5 pr-3 rounded-full bg-brand-600 text-white text-sm font-semibold focus:outline-none focus-visible:ring-2 focus-visible:ring-brand-500"
          :aria-label="`Showing ${shown.name}, all teams. Clear to go back`"
          data-testid="club-day-chip"
          @click="$emit('close')"
        >
          <ClubLogo
            v-if="shown.logo_url"
            :logo-url="shown.logo_url"
            :name="shown.name"
            size="xs"
            class="bg-white rounded-full"
          />
          <span class="truncate"
            ><span class="font-normal opacity-80">Showing</span>
            {{ shown.name }} · all teams</span
          >
          <span
            aria-hidden="true"
            class="ml-auto text-lg leading-none opacity-80"
            >×</span
          >
        </button>
        <button
          v-if="rows.length"
          type="button"
          class="shrink-0 h-11 px-4 rounded-full border border-line bg-card text-sm font-semibold text-fg hover:border-brand-400"
          data-testid="club-day-share"
          @click="shareOpen = true"
        >
          Share day
        </button>
        <!-- The same day, straight to Instagram Stories (SB-2019). -->
        <InstagramDayPost
          v-if="rows.length"
          :tournament-id="tournamentId"
          :club-id="club.id"
          :date="day"
        />
      </div>
      <TournamentDayStrip
        v-if="days.length"
        :days="days"
        :selected="day"
        :today="today"
        @update:day="$emit('update:day', $event)"
      />
    </div>

    <p v-if="loading" class="text-sm text-fg-muted py-6 text-center">
      Loading…
    </p>
    <p
      v-else-if="error"
      class="text-sm text-fg-muted py-6 text-center"
      data-testid="club-day-error"
    >
      Couldn't load {{ shown.name }}'s matches. Try again.
    </p>
    <p
      v-else-if="!rows.length"
      class="text-sm text-fg-muted py-6 text-center"
      data-testid="club-day-empty"
    >
      No matches for {{ shown.name }} on {{ dayText }}.
    </p>
    <div v-else class="space-y-4">
      <div v-for="section in sections" :key="section.key">
        <h3
          v-if="section.label"
          class="text-xs font-semibold uppercase tracking-wide text-fg-muted mb-1.5"
          data-testid="club-day-stage"
        >
          {{ section.label }}
        </h3>
        <ul class="divide-y divide-line rounded-lg border border-line bg-card">
          <li v-for="row in section.rows" :key="row.id">
            <button
              type="button"
              class="w-full text-left flex items-center gap-3 px-3 py-2.5 hover:bg-surface-alt"
              data-testid="club-day-row"
              :data-status="row.status"
              @click="$emit('select-match', matchById(row.id))"
            >
              <span
                class="shrink-0 w-12 text-center text-xs font-bold rounded bg-surface-alt text-fg py-1"
                >{{ row.ageGroup || '—' }}</span
              >
              <span class="flex-1 min-w-0">
                <span class="block truncate text-sm font-semibold text-fg">
                  {{ row.team }}
                  <span class="font-normal text-fg-muted">{{
                    row.vs === '@' ? 'at' : 'vs'
                  }}</span>
                  {{ row.opponent.name }}
                </span>
                <span
                  v-if="row.stageLine && (!section.label || row.league)"
                  class="block truncate text-xs text-fg-muted"
                  data-testid="club-day-row-stage"
                  >{{ row.stageLine }}</span
                >
              </span>
              <span
                class="shrink-0 text-sm font-semibold tabular-nums whitespace-nowrap"
                :class="statusClass(row)"
                data-testid="club-day-status"
                >{{ statusText(row) }}</span
              >
            </button>
          </li>
        </ul>
      </div>
    </div>

    <IgClubDayModal
      :open="shareOpen"
      :schedule="schedule"
      :file-name="`club-day-${club.id}-${day}.png`"
      @close="shareOpen = false"
    />
  </section>
</template>

<script setup>
import { computed, ref, watch } from 'vue';
import ClubLogo from './shared/ClubLogo.vue';
import TournamentDayStrip from './TournamentDayStrip.vue';
import IgClubDayModal from './IgClubDayModal.vue';
import InstagramDayPost from './InstagramDayPost.vue';
import { getApiBaseUrl } from '@/config/api';
import { useAuthStore } from '@/stores/auth';
import {
  clubDayLabel,
  clubDayRows,
  clubDaySchedule,
  clubDaySections,
} from '@/utils/clubDay';

const props = defineProps({
  tournamentId: { type: Number, required: true },
  // The venue, which sets the kickoff time zone.
  location: { type: String, default: null },
  // { id, name, logo_url }
  club: { type: Object, required: true },
  day: { type: String, required: true },
  // The tournament's days, [{ date, count }], for the strip.
  days: { type: Array, default: () => [] },
  today: { type: String, default: null },
});
defineEmits(['close', 'update:day', 'select-match']);

const matches = ref([]);
const loading = ref(false);
const error = ref(false);
const shareOpen = ref(false);
let request = 0;

const load = async () => {
  const mine = ++request;
  loading.value = true;
  error.value = false;
  try {
    const q = new URLSearchParams({
      club_id: String(props.club.id),
      on_date: props.day,
      limit: '500',
    });
    const data = await useAuthStore().apiRequest(
      `${getApiBaseUrl()}/api/tournaments/${props.tournamentId}/matches?${q}`
    );
    if (mine !== request) return;
    matches.value = data?.matches || [];
  } catch {
    if (mine !== request) return;
    matches.value = [];
    error.value = true;
  } finally {
    if (mine === request) loading.value = false;
  }
};
watch(() => [props.tournamentId, props.club.id, props.day], load, {
  immediate: true,
});

// A `?club=` link carries only the id: the name and crest come from the
// first match's side of this club.
const shown = computed(() => {
  if (props.club.name) return props.club;
  for (const m of matches.value) {
    for (const side of ['home', 'away']) {
      const c = m[`${side}_team_club`];
      if (c?.id === props.club.id) {
        return { id: c.id, name: c.name || 'Club', logo_url: c.logo_url };
      }
    }
  }
  return { ...props.club, name: props.club.name || 'This club' };
});

const rows = computed(() =>
  clubDayRows(matches.value, props.club.id, props.location)
);
const sections = computed(() => clubDaySections(rows.value));
const schedule = computed(() =>
  clubDaySchedule(rows.value, shown.value, props.day)
);
const dayText = computed(() => clubDayLabel(props.day));
const matchById = id => matches.value.find(m => m.id === id) || null;

const statusText = row => {
  if (row.status === 'final') {
    return `${row.result.letter} ${row.result.score}`.trim();
  }
  if (row.status === 'live') return `LIVE ${row.result.score}`;
  return row.time || 'TBD';
};
const statusClass = row => {
  if (row.status === 'live') return 'text-red-600';
  if (row.status !== 'final') return 'text-fg-muted';
  return (
    {
      W: 'text-green-700 dark:text-green-400',
      L: 'text-red-600 dark:text-red-400',
    }[row.result.letter] || 'text-fg'
  );
};
</script>
