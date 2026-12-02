<template>
  <span
    v-if="label"
    :class="[
      'text-xs font-medium whitespace-nowrap',
      tone,
      { 'animate-pulse': isLive },
    ]"
    data-testid="match-status-label"
    :data-status="status"
    :data-missing-result="missingResult ? 'true' : 'false'"
    >{{ label
    }}<span
      v-if="wasLiveScored"
      class="font-normal text-fg-muted"
      data-testid="scored-live"
      title="Someone followed this match in Missing Table as it happened"
    >
      · Scored live</span
    ></span
  >
</template>

<script setup>
import { computed } from 'vue';
import { useMinuteClock } from '../../composables/useMinuteClock';
import { unresolvedPhase } from '../../utils/tournamentStatus';

/**
 * What state a match is in — and nothing else (SB-886).
 *
 * The old inline block rendered "Preview" as the `v-else` arm here, styled as a
 * link. It sat in the status column, so an unplayed match appeared to have a
 * status of "Preview"; and it was redundant, because the whole row already
 * navigates to the match. Status now means status.
 *
 * SB-889: "Scheduled" is a claim about the future, so it is wrong on a fixture
 * whose date has passed. Given a `matchDate`, a past-dated `scheduled` / `tbd`
 * match reads "Not reported" instead.
 */
const props = defineProps({
  status: { type: String, default: null },
  // How the score is being recorded: 'live' once live scoring started, else
  // 'manual'. A match can be under way in both senses, and only the first
  // deserves a pulsing "Live" — the pulse promises a clock and an event feed
  // that a manually-updated match does not have (SB-910).
  scoringMode: { type: String, default: 'manual' },
  // Optional. Without it the component cannot tell a future fixture from a
  // stale one, so it keeps the plain status — back-compat for any caller with
  // no date to hand.
  matchDate: { type: String, default: null },
  // SB-1958: with the kickoff time and the score, a scheduled/tbd match reads
  // "In Progress" once it kicks off, "Awaiting score" two hours on, and
  // "Final" as soon as a score is posted — never the scraper's raw "TBD".
  kickoff: { type: String, default: null },
  homeScore: { type: Number, default: null },
  awayScore: { type: Number, default: null },
});

const now = useMinuteClock();

const STATUSES = {
  completed: { label: 'Final', tone: 'text-green-600 dark:text-green-400' },
  forfeit: { label: 'Forfeit', tone: 'text-fg-muted' },
  // `live` is the value the database stores; `in_progress` is an alias kept
  // for any payload still using it. Before SB-910 only the alias was listed,
  // so a match that was actually under way rendered no status label at all.
  live: { label: 'Live', tone: 'text-red-600 dark:text-red-400' },
  in_progress: { label: 'Live', tone: 'text-red-600 dark:text-red-400' },
  cancelled: { label: 'Cancelled', tone: 'text-red-500 dark:text-red-400' },
  postponed: { label: 'Postponed', tone: 'text-fg-muted' },
  scheduled: { label: 'Scheduled', tone: 'text-fg-muted' },
  tbd: { label: 'TBD', tone: 'text-fg-muted' },
};

const phase = computed(() =>
  unresolvedPhase(
    {
      match_status: props.status,
      match_date: props.matchDate,
      scheduled_kickoff: props.kickoff,
      home_score: props.homeScore,
      away_score: props.awayScore,
    },
    now.value
  )
);

const missingResult = computed(() => phase.value === 'not_reported');

const PHASES = {
  final: STATUSES.completed,
  scheduled: STATUSES.scheduled,
  in_progress: {
    label: 'In Progress',
    tone: 'text-amber-600 dark:text-amber-400',
  },
  awaiting: { label: 'Awaiting score', tone: 'text-fg-muted' },
};

const isUnderWay = computed(
  () => props.status === 'live' || props.status === 'in_progress'
);

// Under way but nobody live-scoring: it is in progress, and saying "Live" would
// promise a feed that does not exist.
const isLiveScored = computed(
  () => isUnderWay.value && props.scoringMode === 'live'
);

const entry = computed(() => {
  if (phase.value && PHASES[phase.value]) return PHASES[phase.value];
  if (isUnderWay.value && !isLiveScored.value) {
    return { label: 'In Progress', tone: 'text-amber-600 dark:text-amber-400' };
  }
  return STATUSES[props.status] ?? null;
});

// An unrecognised status renders nothing rather than guessing. Absent state is
// absent — it is not "Scheduled".
const label = computed(() => {
  if (!entry.value) return null;
  return missingResult.value ? 'Not reported' : entry.value.label;
});

// Deliberately the same muted tone as "Scheduled" rather than a warning
// colour. For most of the archive this is an expected state, not a fault, and
// painting 81 rows amber would read as an outage.
const tone = computed(() => {
  if (!entry.value) return 'text-fg-muted';
  return missingResult.value ? 'text-fg-muted italic' : entry.value.tone;
});

const isLive = isLiveScored;

// SB-1801: a finished match that was live scored says so. Fans seeing the
// feature work is its best advert. No name, no role: in prod most live
// scoring is done by admins, so "by a team manager" would be untrue.
const wasLiveScored = computed(
  () =>
    props.status === 'completed' &&
    props.scoringMode === 'live' &&
    !missingResult.value
);
</script>
