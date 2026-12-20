<template>
  <FeaturedStrip
    v-model:open="expanded"
    class="motd"
    name="motd"
    data-testid="motd-banner"
    :data-has-reasons="hasReasons(pick.reasons) ? 'true' : 'false'"
    :data-state="state"
  >
    <template #title
      ><span :class="WIDE">Match of the Day</span
      ><span :class="NARROW">MOTD</span></template
    >
    <!--
      One line at any width. Narrow screens give up the age group (the filter
      above already says it) and the day first, then the teaser truncates; the
      title, stage and chevron always stay.
    -->
    <template #summary>
      <span
        v-if="dayLabel"
        :class="['-ml-1.5 shrink-0 text-xs text-fg-muted', WIDE]"
        data-testid="motd-day"
        >· {{ dayLabel }}</span
      >
      <AgeTag v-if="ageGroupName" :class="WIDE" data-testid="motd-age">{{
        ageGroupName
      }}</AgeTag>
      <!-- The stage is what tells one strip from the next, so it gives way
           only after the teaser has. -->
      <span
        v-if="stageLabel"
        class="min-w-0 truncate text-[13px] font-semibold text-fg"
        data-testid="motd-stage"
        >{{ stageLabel }}</span
      >
      <span :class="[TEASER, WIDE]" data-testid="motd-teaser">{{
        TEASERS[state].long
      }}</span><span
        :class="[TEASER, NARROW, state === 'upcoming' && 'max-[401px]:hidden']"
        data-testid="motd-teaser-short"
        >{{ TEASERS[state].short }}</span
      >
    </template>

    <div class="min-w-0 wrap-anywhere pb-3.5 pl-5 pr-3.5 max-[401px]:px-4">
      <button
        type="button"
        class="group w-full text-left"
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
        <p v-if="blurb" class="mt-0.5 text-sm text-fg" data-testid="motd-blurb">
          {{ blurb }}
        </p>
      </button>

      <!-- Fetched on first open; while it loads, or if it fails, the panel is
           simply not there. -->
      <MotdTape
        v-if="tape"
        :tape="tape"
        :headline="motdTapeHeadline(tape) || ''"
        :home-name="homeName"
        :away-name="awayName"
      />

      <div v-if="reasons.length" class="mt-2.5" data-testid="motd-reasons">
        <h4
          class="mb-1 text-xs font-semibold uppercase tracking-wide text-warning"
        >
          Why this match
        </h4>
        <!-- Phones show the first reason; the rest are one tap away. -->
        <ul class="space-y-0.5">
          <li
            v-for="(reason, i) in reasons"
            :key="i"
            :class="[
              'flex gap-2 text-sm text-fg',
              i > 0 && !allReasons && 'max-sm:hidden',
            ]"
            data-testid="motd-reason"
          >
            <span
              class="shrink-0 text-accent-600 dark:text-accent-400"
              aria-hidden="true"
              >▸</span
            >
            <span>{{ reason }}</span>
          </li>
        </ul>
        <AppButton
          v-if="reasons.length > 1 && !allReasons"
          variant="quiet"
          class="sm:hidden"
          data-testid="motd-more-reasons"
          @click="allReasons = true"
          >{{ reasons.length - 1 }} more ▾</AppButton
        >
      </div>

      <!-- SB-1930: the Fest Match of the Day card. Opens the match with the
           share modal already up, as the MOTW strip's share does.
           SB-1933: the cross-conference leaders for this age group, on the
           Ranking tab. A plain link: signed out, /ranking asks for a login
           and comes back to it. -->
      <div
        v-if="rankingHref || (canShare && isFest)"
        class="mt-2.5 flex flex-wrap items-center justify-end gap-x-2 gap-y-1"
      >
        <AppButton
          v-if="rankingHref"
          variant="quiet"
          :href="rankingHref"
          data-testid="motd-ranking-link"
          @click="openRanking"
          >See the cross-conference leaders →</AppButton
        >
        <AppButton
          v-if="canShare && isFest"
          variant="quiet"
          data-testid="motd-share"
          @click="$emit('share', match)"
          >Share to Instagram</AppButton
        >
      </div>
    </div>
  </FeaturedStrip>
</template>

<script setup>
import { computed, getCurrentInstance, ref, watch } from 'vue';
import AgeTag from '@/components/featured/AgeTag.vue';
import FeaturedStrip from '@/components/featured/FeaturedStrip.vue';
import MotdTape from '@/components/featured/MotdTape.vue';
import AppButton from '@/components/ui/AppButton.vue';
import { getApiBaseUrl } from '@/config/api';
import { useAuthStore } from '@/stores/auth';
import { featuredState } from '@/utils/featuredMatch';
import { hasReasons } from '@/utils/featuredReasons';
import { isFestTournament } from '@/utils/festCard';
import {
  motdBannerReasons,
  motdTape,
  motdTapeHeadline,
  tidyMotdCopy,
} from '@/utils/festMotd';
import { rankingPath } from '@/utils/rankingRoute';

/**
 * Tournament Match of the Day (SB-1560).
 *
 * One pick per tournament, day, age group (SB-1750) and stage (SB-1927), shown
 * only on the day it is for; the page passes the picks for the age group and
 * Stage chip being viewed, one banner each, labelled with the stage ("AD Cup")
 * so two banners in one age group are told apart.
 *
 * Three states, by design (CLAUDE.md): no pick renders nothing at all; a pick
 * without reasons is the fixture and its headline; reasons add the "Why" list.
 */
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

// Narrow screens, up to 400px, take the short forms.
const WIDE = 'max-[401px]:hidden';
const NARROW = 'min-[401px]:hidden';
const TEASER =
  'min-w-0 flex-1 truncate text-[13px] text-fg-muted group-hover:text-fg';

// Closed, the strip says there is a pick without giving the fixture away. The
// stage sits right beside the teaser, so it is not said twice (SB-1943).
const TEASERS = {
  live: { long: 'Being played right now — see it', short: 'Live — see it' },
  final: { long: 'Played — see the result', short: 'See result' },
  upcoming: { long: 'See the pick', short: 'See pick' },
};

// Closed until asked (SB-1935), each banner on its own.
const expanded = ref(false);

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

const state = computed(() => featuredState(match.value.match_status));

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

// A router link (SB-2173): a plain click navigates in the app rather than
// reloading it. A modified click (new tab, new window) is the browser's.
// Without a router (a test, a page outside the app) the href does its job.
const instance = getCurrentInstance();
const openRanking = event => {
  const router = instance?.proxy?.$router;
  if (
    !router ||
    event.defaultPrevented ||
    event.button !== 0 ||
    event.metaKey ||
    event.ctrlKey ||
    event.shiftKey ||
    event.altKey
  ) {
    return;
  }
  event.preventDefault();
  router.push(rankingHref.value);
};

// SB-1943: the stats panel. Loaded the first time the banner opens, once per
// match; a failure leaves it null and the banner reads as before.
const matchup = ref(null);
let matchupFor = null;
const loadMatchup = async () => {
  const id = match.value.id;
  if (!id || matchupFor === id) return;
  matchupFor = id;
  try {
    const data = await useAuthStore().apiRequest(
      `${getApiBaseUrl()}/api/matches/${id}/matchup`
    );
    if (matchupFor === id) matchup.value = data || null;
  } catch {
    if (matchupFor === id) matchup.value = null;
  }
};
watch(
  [expanded, () => match.value.id],
  ([open]) => {
    if (open) loadMatchup();
  },
  { immediate: true }
);

const tape = computed(() =>
  motdTape(matchup.value, props.pick.stage || match.value.stage_key)
);

// The copy without what the header and panel already say: no stage tails or
// "<Stage> MOTD:" prefix, no slot-only reason, no table-place or last-N line
// beside a drawn panel.
const blurb = computed(() =>
  props.pick.blurb ? tidyMotdCopy(props.pick.blurb, stageLabel.value) : ''
);
const reasons = computed(() =>
  motdBannerReasons(props.pick.reasons, {
    ageGroup: ageGroupName.value,
    stageLabel: stageLabel.value,
    tapeShown: !!tape.value,
  })
);
const allReasons = ref(false);
</script>

<style scoped>
/* One banner per stage stacks as a tight list, not a column of cards. */
.motd:has(+ .motd) {
  margin-bottom: 6px;
}
</style>
