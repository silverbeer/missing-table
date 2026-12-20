<template>
  <div class="space-y-4 border-b border-line bg-card px-4 py-6 text-center">
    <div class="flex items-center justify-center gap-3">
      <div class="flex flex-1 items-center justify-end gap-2">
        <ClubLogo
          :logo-url="matchState.home_team_logo"
          :name="matchState.home_team_name"
          class="shrink-0"
        />
        <span class="text-sm font-semibold sm:text-lg">{{
          matchState.home_team_name
        }}</span>
      </div>
      <span class="text-xs text-fg-muted">vs</span>
      <div class="flex flex-1 items-center gap-2 text-left">
        <span class="text-sm font-semibold sm:text-lg">{{
          matchState.away_team_name
        }}</span>
        <ClubLogo
          :logo-url="matchState.away_team_logo"
          :name="matchState.away_team_name"
          class="shrink-0"
        />
      </div>
    </div>

    <div
      class="flex items-center justify-center gap-4 text-[56px] font-bold leading-none tabular-nums sm:text-7xl"
      data-testid="live-score"
    >
      <span>{{ matchState.home_score ?? 0 }}</span>
      <span class="text-3xl text-fg-muted">-</span>
      <span>{{ matchState.away_score ?? 0 }}</span>
    </div>

    <!-- Goals, then cards: home on the left, away on the right -->
    <template v-for="list in lists" :key="list.id">
      <div
        v-if="list.home.length || list.away.length"
        class="flex justify-center text-xs leading-normal text-fg-muted sm:text-[13px]"
        :data-testid="`live-${list.id}`"
      >
        <ul
          v-for="side in ['home', 'away']"
          :key="side"
          :class="[
            'flex-1 px-3',
            side === 'home' ? 'border-r border-line text-right' : 'text-left',
          ]"
        >
          <li v-for="event in list[side]" :key="event.id">
            {{ event.player_name }}
            <CardIcon v-if="event.kind" :kind="event.kind" />
            {{ minuteOf(event) }}
          </li>
        </ul>
      </div>
    </template>

    <div>
      <div
        :class="[
          'font-mono text-3xl font-bold sm:text-[40px]',
          isInStoppage && 'text-warning',
        ]"
        data-testid="live-clock"
      >
        {{ elapsedTime }}
      </div>
      <p
        :class="[
          'mt-1 text-sm',
          PERIOD_COLOURS[matchPeriod] || 'text-fg-muted',
        ]"
      >
        {{ matchPeriod }}
      </p>
      <!-- Only past the regulation half, when the clock reads "45+M:SS"
           (SB-67). -->
      <StatusBadge
        v-if="isInStoppage"
        tone="warning"
        class="mt-1.5"
        data-testid="stoppage-badge"
        >STOPPAGE TIME</StatusBadge
      >
    </div>

    <p
      v-if="matchState.age_group_name || matchState.division_name"
      class="text-xs text-fg-muted"
    >
      {{
        [matchState.age_group_name, matchState.division_name]
          .filter(Boolean)
          .join(' | ')
      }}
    </p>
  </div>
</template>

<script setup>
import { computed } from 'vue';
import CardIcon from '@/components/match/CardIcon.vue';
import ClubLogo from '@/components/shared/ClubLogo.vue';
import StatusBadge from '@/components/ui/StatusBadge.vue';
import { cardRows } from '@/utils/cardRows';

/** Who is playing, the score, who scored or was booked, and the clock. */
const props = defineProps({
  matchState: { type: Object, required: true },
  // In stoppage time already "45+M:SS" (SB-67).
  elapsedTime: { type: String, required: true },
  matchPeriod: { type: String, required: true },
  isInStoppage: { type: Boolean, default: false },
  events: { type: Array, default: () => [] },
});

const PERIOD_COLOURS = {
  '1st Half': 'text-success',
  '2nd Half': 'text-success',
  Halftime: 'text-warning',
};

const goalsFor = teamId =>
  props.events
    .filter(e => e.event_type === 'goal' && e.team_id === teamId)
    .sort((a, b) => (a.match_minute || 0) - (b.match_minute || 0));

const lists = computed(() => {
  const { home_team_id: home, away_team_id: away } = props.matchState;
  return [
    { id: 'goals', home: goalsFor(home), away: goalsFor(away) },
    // A second yellow and its red are one sending-off (SB-2135).
    {
      id: 'cards',
      home: cardRows(props.events, home),
      away: cardRows(props.events, away),
    },
  ];
});

// "22'", "90+5'", or nothing.
const minuteOf = event =>
  event.match_minute
    ? `${event.match_minute}${event.extra_time ? `+${event.extra_time}` : ''}'`
    : '';
</script>
