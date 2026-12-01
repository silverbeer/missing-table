<template>
  <section
    class="mb-4 rounded-lg border border-amber-300 dark:border-amber-700 border-l-4 border-l-amber-400 bg-amber-50 dark:bg-amber-950/40 px-3 sm:px-4 py-3"
    data-testid="motd-banner"
    :data-has-reasons="hasReasons ? 'true' : 'false'"
  >
    <!--
      Tournament Match of the Day (SB-1560).

      One pick per tournament, day, age group (SB-1750) and stage (SB-1927),
      shown only on the day it is for; the page passes the picks for the age
      group and Stage chip being viewed, one banner each, labelled with the
      stage ("AD Cup") so two banners in one age group are told apart. Unlike
      the Match of the Week strip, this one opens by default: a tournament page
      is the thing the visitor came for, and the pick is the day's headline.

      Three states, by design (CLAUDE.md): no pick renders nothing at all — no
      placeholder, no skeleton; a pick without reasons is the fixture and its
      headline; reasons add the "Why" list.
    -->
    <div class="flex items-center gap-2 mb-1.5">
      <span
        class="text-xs font-bold uppercase tracking-wider text-amber-700 dark:text-amber-300"
      >
        <span aria-hidden="true">◆</span> Match of the Day
      </span>
      <span v-if="dayLabel" class="text-xs text-fg-muted" data-testid="motd-day"
        >· {{ dayLabel }}</span
      >
      <span
        v-if="ageGroupName || stageLabel"
        class="ml-auto text-xs font-medium text-fg-muted text-right"
        ><span v-if="ageGroupName" data-testid="motd-age">{{
          ageGroupName
        }}</span
        ><span v-if="ageGroupName && stageLabel" aria-hidden="true"> · </span
        ><span v-if="stageLabel" data-testid="motd-stage">{{
          stageLabel
        }}</span></span
      >
    </div>

    <button
      type="button"
      class="w-full text-left group"
      data-testid="motd-fixture"
      @click="$emit('select-match', match)"
    >
      <div
        class="flex flex-wrap items-baseline gap-x-2 text-base sm:text-lg font-bold text-fg group-hover:text-brand-700 dark:group-hover:text-brand-200"
      >
        <span>{{ homeName }}</span>
        <span
          v-if="hasScore"
          class="font-mono tabular-nums"
          data-testid="motd-score"
          >{{ match.home_score }}–{{ match.away_score }}</span
        >
        <span v-else class="text-sm font-medium text-fg-muted">vs</span>
        <span>{{ awayName }}</span>
      </div>
      <p
        v-if="pick.blurb"
        class="mt-0.5 text-sm text-fg"
        data-testid="motd-blurb"
      >
        {{ pick.blurb }}
      </p>
    </button>

    <div v-if="hasReasons" class="mt-2.5" data-testid="motd-reasons">
      <h4
        class="text-xs font-semibold uppercase tracking-wide text-amber-800 dark:text-amber-200 mb-1"
      >
        Why this is the Match of the Day
      </h4>
      <ul class="space-y-0.5">
        <li
          v-for="(reason, i) in pick.reasons"
          :key="i"
          class="flex gap-2 text-sm text-fg"
          data-testid="motd-reason"
        >
          <span
            class="text-amber-600 dark:text-amber-400 shrink-0"
            aria-hidden="true"
            >▸</span
          >
          <span>{{ reason.text }}</span>
        </li>
      </ul>
    </div>

    <!-- SB-1930: the Fest Match of the Day card. Opens the match with the
         share modal already up, as the MOTW strip's share does.
         SB-1933: the cross-conference leaders for this age group, on the
         Ranking tab. A plain link: signed out, /ranking asks for a login
         and comes back to it. -->
    <div
      v-if="rankingHref || (canShare && isFest)"
      class="mt-2.5 flex flex-wrap items-center justify-end gap-x-4 gap-y-1"
    >
      <a
        v-if="rankingHref"
        :href="rankingHref"
        class="text-xs font-semibold text-amber-800 dark:text-amber-200 hover:underline"
        data-testid="motd-ranking-link"
        >See the cross-conference leaders →</a
      >
      <button
        v-if="canShare && isFest"
        type="button"
        class="text-xs font-semibold text-amber-800 dark:text-amber-200 hover:underline"
        data-testid="motd-share"
        @click="$emit('share', match)"
      >
        Share to Instagram
      </button>
    </div>
  </section>
</template>

<script setup>
import { computed } from 'vue';
import { isFestTournament } from '@/utils/festCard';
import { rankingPath } from '@/utils/rankingRoute';

const props = defineProps({
  // `{ match_date, stage, stage_label, blurb, reasons, match }` from
  // GET /api/tournaments/{id}/motd.
  pick: { type: Object, required: true },
  // The tournament's own copy of the match, when the page has it: fresher
  // scores than the pick's snapshot, since realtime keeps the list current.
  liveMatch: { type: Object, default: null },
  dayLabel: { type: String, default: '' },
  // Generating a share card is open to anyone signed in (SB-659): hidden,
  // not shown-and-failing, for a logged-out visitor.
  canShare: { type: Boolean, default: false },
});

defineEmits(['select-match', 'share']);

const match = computed(() => props.liveMatch || props.pick.match || {});

const homeName = computed(
  () => match.value.home_team?.name || match.value.home_team_name || 'TBD'
);
const awayName = computed(
  () => match.value.away_team?.name || match.value.away_team_name || 'TBD'
);
// The competition the pick is for (SB-1927); none for a tournament without
// stages, where there is only one pick per age group a day.
const stageLabel = computed(
  () => props.pick.stage_label || match.value.stage_label || ''
);

const ageGroupName = computed(
  () => match.value.age_group?.name || match.value.age_group_name || ''
);

// Absent is not zero: an unplayed match shows "vs", never 0–0.
const hasScore = computed(
  () => match.value.home_score != null && match.value.away_score != null
);

// The card is a Fest card. The pick's own match carries the tournament
// name; the tournament payload's copy may not.
const isFest = computed(
  () => isFestTournament(props.pick.match) || isFestTournament(match.value)
);

// The leaders link's league (SB-1933): the teams' own league when the match
// says, else Homegrown — the league the leaderboards are built for.
const league = computed(() => {
  const home = match.value.home_team_league_name || null;
  const away = match.value.away_team_league_name || null;
  if (home && away) return home === away ? home : 'Homegrown';
  return home || away || 'Homegrown';
});

// No age group, no board to point at: the link is left out.
const rankingHref = computed(() =>
  ageGroupName.value
    ? rankingPath({ ageGroup: ageGroupName.value, league: league.value })
    : ''
);

// null (never written) and [] (written, empty) both render no "Why" section;
// the distinction lives in the data for the adoption funnel, not on screen.
const hasReasons = computed(
  () => Array.isArray(props.pick.reasons) && props.pick.reasons.length > 0
);
</script>
