<template>
  <!-- One day of a large tournament (SB-1865): the day's matches under
       kick-off time-slot headers, in venue time. -->
  <div
    v-if="matches.length > 0"
    class="flex items-baseline justify-between gap-3 mb-2 px-0.5"
    data-testid="tournament-day-heading"
  >
    <h3 class="text-sm font-bold text-fg">
      {{ dayLong }}
      <span v-if="relativeDay(day)" class="text-accent-600 dark:text-accent-400"
        >· {{ relativeDay(day) }}</span
      >
    </h3>
    <span class="flex items-center gap-2 shrink-0">
      <span
        v-if="zoneLabel"
        class="text-xs text-fg-muted"
        data-testid="tournament-zone-note"
        >Times {{ zoneLabel }}</span
      >
      <!-- A conference's day, to the Story (SB-2102): once age
           group, stage and conference are all chosen. -->
      <ConferenceDayPost
        v-if="ageGroupId && stage && conferenceId != null"
        :tournament-id="tournamentId"
        :age-group-id="Number(ageGroupId)"
        :stage="stage"
        :conference-id="Number(conferenceId)"
        :date="day"
      />
    </span>
  </div>
  <MatchBand
    v-for="slot in timeSlots"
    :key="slot.key"
    class="mb-4"
    :matches="slot.matches"
    :row-props="slotRow(slot)"
    :aria-label="
      slot.label ? `Kick-off ${slot.label}` : 'Kick-off time to be decided'
    "
    data-testid="tournament-time-slot"
    @select="$emit('select', $event)"
    @save="$emit('save', $event)"
  >
    <template #label>
      <span
        class="text-xs font-bold uppercase tracking-wider text-fg tabular-nums"
        data-testid="tournament-time-slot-label"
        >{{ slot.label || 'Time TBD' }}</span
      >
    </template>
    <!-- Every match here shares one tag: said once, here. -->
    <template v-if="slot.sharedGroup" #tag>
      <TournamentChip
        variant="group"
        class="max-w-[45%] shrink-0 truncate"
        data-testid="tournament-time-slot-group"
        >{{ slot.sharedGroup }}</TournamentChip
      >
    </template>
  </MatchBand>
</template>

<script setup>
import { computed } from 'vue';
import ConferenceDayPost from '../ConferenceDayPost.vue';
import TournamentChip from '../ui/TournamentChip.vue';
import MatchBand from './MatchBand.vue';
import { formatDayLong, groupByTimeSlot } from '../../utils/tournamentDays';
import { KNOCKOUT_ROUNDS } from '../../utils/tournamentRounds';
import { relativeDayLabel as relativeDay } from '../../utils/tournamentStatus';

// SB-2271, from TournamentMatchCenter. `rowProps(chips)` is the parent's row
// factory: what every row gets, plus the chips this list does not say itself.
const props = defineProps({
  matches: { type: Array, required: true },
  tournamentId: { type: Number, required: true },
  day: { type: String, default: null },
  zone: { type: String, default: null },
  zoneLabel: { type: String, default: '' },
  ageGroupId: { type: [Number, String], default: null },
  stage: { type: String, default: null },
  conferenceId: { type: [Number, String], default: null },
  rowProps: { type: Function, required: true },
});
defineEmits(['select', 'save']);

const dayLong = computed(() => formatDayLong(props.day));

// A tag every match in a slot shares rides on the slot header instead
// of repeating on each card; a slot with mixed tags keeps them per card.
const timeSlots = computed(() =>
  groupByTimeSlot(props.matches, props.zone).map(slot => {
    const tags = new Set(slot.matches.map(m => m.tournament_group));
    const [only] = tags;
    return {
      ...slot,
      sharedGroup: tags.size === 1 && only ? only : null,
    };
  })
);

const slotRow = slot =>
  props.rowProps(match => ({
    showKickoff: false,
    timeZone: props.zone,
    showAgeChip: false,
    showRoundChip: KNOCKOUT_ROUNDS.has(match.tournament_round),
    showGroupChip: !slot.sharedGroup,
  }));
</script>
