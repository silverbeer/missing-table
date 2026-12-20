<template>
  <!-- The hero. Theme tokens, so it reads the same in light and dark
   mode (SB-1906). -->
  <div class="rounded-xl border border-line overflow-hidden">
    <div
      class="scoreboard bg-brand-50 dark:bg-surface-alt px-3 py-5 sm:px-8 sm:py-8"
    >
      <div
        class="grid grid-cols-[minmax(0,1fr)_auto_minmax(0,1fr)] items-center gap-3 sm:gap-8"
      >
        <HeroTeam :match="match" side="home" />

        <!-- Centre: status, then the score once there is one, otherwise
         when the match kicks off (SB-892). -->
        <div class="flex flex-col items-center text-center min-w-[96px]">
          <div
            v-if="match.match_status === 'live'"
            class="inline-flex items-center gap-2 px-3 py-1 rounded-full bg-danger-solid text-white font-bold uppercase tracking-wider text-xs animate-pulse"
            data-testid="status-badge"
          >
            <span
              class="w-1.5 h-1.5 rounded-full bg-current animate-ping"
            ></span>
            LIVE
          </div>
          <div v-else class="flex flex-wrap justify-center gap-1.5">
            <div
              class="inline-flex items-center px-3 py-1 rounded-full text-[11px] font-bold uppercase tracking-wider"
              :class="statusBadgeClass"
              data-testid="status-badge"
            >
              {{ match.match_status || 'scheduled' }}
            </div>
            <!-- SB-1801: no name or role, just the fact. -->
            <div
              v-if="
                match.match_status === 'completed' &&
                match.scoring_mode === 'live'
              "
              class="inline-flex items-center gap-1 px-2 py-1 rounded-full text-[10px] font-semibold uppercase tracking-wider text-fg-muted bg-card border border-line"
              data-testid="scored-live-badge"
            >
              <span class="w-1.5 h-1.5 rounded-full bg-danger-solid"></span>
              Scored live
            </div>
          </div>

          <div
            v-if="scored"
            class="flex items-center gap-2 sm:gap-4 mt-3"
            data-testid="score-display"
          >
            <span
              class="text-5xl sm:text-7xl font-extrabold text-fg tabular-nums leading-none"
              data-testid="home-score"
            >
              {{ match.home_score }}
            </span>
            <span class="text-2xl sm:text-4xl font-light text-fg-muted">-</span>
            <span
              class="text-5xl sm:text-7xl font-extrabold text-fg tabular-nums leading-none"
              data-testid="away-score"
            >
              {{ match.away_score }}
            </span>
          </div>
          <!-- An MLS NEXT Flex fixture cannot end level: a draw is decided
           on penalties (SB-1020). -->
          <div
            v-if="hasShootout(match)"
            class="mt-1 text-sm sm:text-base font-semibold text-fg-muted tabular-nums"
            data-testid="penalty-display"
          >
            {{ match.home_penalty_score }}&thinsp;–&thinsp;{{
              match.away_penalty_score
            }}&nbsp;pk
          </div>
          <div
            v-if="scored"
            class="mt-2 text-xs sm:text-sm font-semibold text-fg-muted"
          >
            {{ longMatchDate(match.match_date) }}
          </div>
          <div v-else class="mt-3" data-testid="kickoff-display">
            <div
              v-if="kickoff?.clock"
              class="text-3xl sm:text-6xl font-extrabold text-fg tabular-nums leading-none tracking-tight whitespace-nowrap"
            >
              {{ kickoff?.clock }}
            </div>
            <div
              v-else
              class="text-2xl sm:text-3xl font-light text-fg-muted leading-none"
            >
              vs
            </div>
            <div
              v-if="kickoffDayLabel"
              class="mt-2 text-xs sm:text-sm font-semibold text-fg"
            >
              {{ kickoffDayLabel
              }}<span
                v-if="kickoff?.zone"
                class="text-fg-muted font-medium"
                data-testid="kickoff-zone"
              >
                · {{ kickoff.zone }}</span
              >
            </div>
            <div
              v-if="kickoff?.yourTime"
              class="mt-0.5 text-xs text-fg-muted"
              data-testid="kickoff-your-time"
            >
              {{ kickoff.yourTime }} your time
            </div>
          </div>
        </div>

        <HeroTeam :match="match" side="away" />
      </div>

      <!-- Countdown to kickoff -->
      <div
        v-if="countdown"
        class="flex justify-center mt-5"
        data-testid="countdown"
      >
        <div
          class="inline-flex items-baseline gap-2 px-4 py-2 rounded-lg bg-card border border-line tabular-nums"
        >
          <span class="text-xs sm:text-sm text-fg-muted">Kicks off in</span>
          <span class="text-sm sm:text-base font-bold text-fg">
            <template v-if="countdown.days > 0"
              >{{ countdown.days }}
              {{ countdown.days === 1 ? 'day' : 'days' }}
            </template>
            {{ String(countdown.hours).padStart(2, '0') }} hrs
            {{ String(countdown.minutes).padStart(2, '0') }} min
          </span>
        </div>
      </div>

      <HeroColumns
        v-if="goals.home.length || goals.away.length"
        v-slot="{ row }"
        :rows="goals"
        class="mt-5 pt-4"
        >{{ row.player_name }} {{ formatMinute(row) }}</HeroColumns
      >
      <HeroColumns
        v-if="cards.home.length || cards.away.length"
        v-slot="{ row }"
        :rows="cards"
        class="mt-3 pt-3"
      >
        {{ row.player_name }}
        <CardIcon :kind="row.kind" />
        {{ formatMinute(row) }}
      </HeroColumns>

      <!-- Penalty shootout, kick by kick (SB-2133): only with a PK score and
         recorded kicks; an unrecorded kicker is "—". -->
      <div v-if="kicks" data-testid="match-shootout">
        <HeroColumns
          v-slot="{ row, side }"
          :rows="kicks"
          title="Penalties"
          row-testid="match-shootout"
          class="mt-3 pt-3"
        >
          <PenaltyKick :kick="row" :side="side" />
        </HeroColumns>
      </div>
    </div>

    <!-- Match details: one wrapping line under the hero, not a box with
     the same weight as the kickoff (SB-1906). -->
    <dl
      class="flex flex-wrap justify-center gap-x-5 gap-y-1.5 px-4 py-3 bg-card border-t border-line text-xs sm:text-sm"
      data-testid="match-meta"
    >
      <div
        v-for="item in metaItems"
        :key="item.label"
        class="flex gap-1.5 min-w-0"
        :data-testid="`match-meta-${item.key}`"
      >
        <dt class="text-fg-muted">{{ item.label }}</dt>
        <dd class="m-0 font-semibold text-fg wrap-break-word">
          {{ item.value }}
        </dd>
      </div>
    </dl>
  </div>
</template>

<script setup>
import { computed, onUnmounted, ref, watch } from 'vue';
import CardIcon from './CardIcon.vue';
import HeroColumns from './HeroColumns.vue';
import HeroTeam from './HeroTeam.vue';
import PenaltyKick from './PenaltyKick.vue';
import { cardRows } from '@/utils/cardRows';
import { formatMinute } from '@/utils/eventMinute';
import {
  countdownTo,
  hasResult,
  hasShootout,
  heroKickoff,
  kickoffDay,
  longMatchDate,
  matchMeta,
} from '@/utils/matchHero';
import { shootoutRows } from '@/utils/shootout';

/**
 * The top of a match page (SB-1906): both teams, the score or the kick-off,
 * who scored and was booked, and one line of details. Theme tokens throughout,
 * because Copy Scoreboard takes a picture of it.
 */
const props = defineProps({
  match: { type: Object, required: true },
  events: { type: Array, default: () => [] },
});

const scored = computed(() => hasResult(props.match));
const kickoff = computed(() => heroKickoff(props.match));
const kickoffDayLabel = computed(() => kickoffDay(props.match.match_date));
const metaItems = computed(() => matchMeta(props.match));

const STATUS_TONES = {
  completed: 'bg-success/15 text-success',
  scheduled:
    'bg-brand-100 text-brand-700 dark:bg-brand-900/60 dark:text-brand-200',
  postponed: 'bg-warning/15 text-warning',
  cancelled: 'bg-danger/15 text-danger',
  forfeit: 'bg-warning/15 text-warning',
};
const statusBadgeClass = computed(
  () => STATUS_TONES[props.match.match_status] || STATUS_TONES.scheduled
);

const bySide = rows => ({
  home: rows(props.match.home_team_id),
  away: rows(props.match.away_team_id),
});
const goals = computed(() =>
  bySide(teamId =>
    props.events
      .filter(e => e.event_type === 'goal' && e.team_id === teamId)
      .sort((a, b) => (a.match_minute || 0) - (b.match_minute || 0))
  )
);
const cards = computed(() => bySide(teamId => cardRows(props.events, teamId)));

const kicks = computed(() => {
  if (!hasShootout(props.match)) return null;
  const inOrder = props.events
    .filter(e => e?.event_type === 'penalty_kick')
    .sort(
      (a, b) =>
        String(a.created_at || '').localeCompare(String(b.created_at || '')) ||
        (a.id ?? 0) - (b.id ?? 0)
    );
  const rows = shootoutRows(
    inOrder,
    props.match.home_team_id,
    props.match.away_team_id
  );
  return rows.home.length || rows.away.length ? rows : null;
});

// Minutes are the smallest unit shown, so half a minute is often enough.
const now = ref(Date.now());
const countdown = computed(() => countdownTo(props.match, now.value));
let timer = null;
const stop = () => {
  clearInterval(timer);
  timer = null;
};
watch(
  () => props.match,
  () => {
    stop();
    now.value = Date.now();
    if (!countdown.value) return;
    timer = setInterval(() => {
      now.value = Date.now();
      if (!countdown.value) stop();
    }, 30000);
  },
  { immediate: true }
);
onUnmounted(stop);
</script>

<style scoped>
@keyframes pulse-glow {
  0%,
  100% {
    box-shadow: 0 0 20px rgb(var(--color-danger) / 0.3);
  }
  50% {
    box-shadow: 0 0 40px rgb(var(--color-danger) / 0.5);
  }
}

.scoreboard:has(.animate-pulse) {
  animation: pulse-glow 2s ease-in-out infinite;
}
</style>
