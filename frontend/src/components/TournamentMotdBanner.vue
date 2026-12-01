<template>
  <section
    class="motd"
    :class="{ 'motd--open': expanded }"
    data-testid="motd-banner"
    :data-has-reasons="hasReasons ? 'true' : 'false'"
    :data-state="state"
  >
    <!--
      Tournament Match of the Day (SB-1560).

      One pick per tournament, day, age group (SB-1750) and stage (SB-1927),
      shown only on the day it is for; the page passes the picks for the age
      group and Stage chip being viewed, one banner each, labelled with the
      stage ("AD Cup") so two banners in one age group are told apart.

      Since SB-1935 it is a strip like the Match of the Week (SB-1010): one
      line, closed until asked, so a stack of one banner per stage costs a few
      rows of a phone screen rather than the whole first screen. Each banner
      opens on its own.

      Three states, by design (CLAUDE.md): no pick renders nothing at all — no
      placeholder, no skeleton; a pick without reasons is the fixture and its
      headline; reasons add the "Why" list.
    -->
    <div class="motd-rail" aria-hidden="true"></div>

    <!--
      One line at any width. Narrow screens give up the age group (the filter
      above already says it) and the day first, then the teaser truncates; the
      eyebrow, stage and chevron always stay.
    -->
    <button
      type="button"
      class="motd-toggle"
      data-testid="motd-disclosure"
      :aria-expanded="expanded"
      :aria-controls="panelId"
      @click="expanded = !expanded"
    >
      <span class="motd-eyebrow">
        <span class="motd-diamond" aria-hidden="true">◆</span>
        <span class="motd-eyebrow-long">Match of the Day</span
        ><span class="motd-eyebrow-short">MOTD</span>
      </span>
      <span v-if="dayLabel" class="motd-day" data-testid="motd-day"
        >· {{ dayLabel }}</span
      >
      <span v-if="ageGroupName" class="motd-age" data-testid="motd-age">{{
        ageGroupName
      }}</span>
      <span v-if="stageLabel" class="motd-stage" data-testid="motd-stage">{{
        stageLabel
      }}</span>
      <span class="motd-teaser" data-testid="motd-teaser">{{ teaser }}</span
      ><span class="motd-teaser-short">{{ shortTeaser }}</span>
      <span
        class="motd-chevron"
        :class="{ 'motd-chevron--open': expanded }"
        aria-hidden="true"
      >
        ▾
      </span>
    </button>

    <div
      v-if="expanded"
      :id="panelId"
      class="motd-body"
      data-testid="motd-panel"
    >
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
    </div>
  </section>
</template>

<script setup>
import { computed, ref, useId } from 'vue';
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

// Closed until asked (SB-1935), each banner on its own; the id ties the
// toggle to its own panel when several stages' banners share the page.
const expanded = ref(false);
const panelId = `motd-panel-${useId()}`;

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

// The page's own reading of a status (TournamentMatchCenter counts
// in_progress as live too).
const state = computed(() => {
  const status = match.value.match_status;
  if (['live', 'in_progress'].includes(status)) return 'live';
  if (['completed', 'forfeit'].includes(status)) return 'final';
  return 'upcoming';
});

// Closed-state copy, after the Match of the Week's: says there is a pick,
// and for which competition, without giving the fixture away. The short
// form stands in on narrow screens, where the stage is already beside it.
const teaser = computed(() => {
  if (state.value === 'live') return 'Being played right now — see it';
  if (state.value === 'final') return 'Played — see the result';
  return stageLabel.value ? `See the ${stageLabel.value} MOTD` : 'See the MOTD';
});
const shortTeaser = computed(() => {
  if (state.value === 'live') return 'Live — see it';
  if (state.value === 'final') return 'See result';
  return 'See pick';
});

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

<style scoped>
/* The Match of the Week strip's look (MotwHero, SB-1010), copied rather than
   shared: a card-coloured row with an amber rail, amber-bordered when open. */
.motd {
  position: relative;
  overflow: hidden;
  border-radius: 10px;
  border: 1px solid rgb(var(--color-line));
  background: rgb(var(--color-card));
  margin-bottom: 16px;
}

/* One banner per stage stacks as a tight list, not a column of cards. */
.motd:has(+ .motd) {
  margin-bottom: 6px;
}

.motd--open {
  border-color: #f59e0b;
}

.motd-rail {
  position: absolute;
  inset: 0 auto 0 0;
  width: 6px;
  background: #f59e0b;
}

.motd-toggle {
  display: flex;
  align-items: center;
  gap: 12px;
  width: 100%;
  min-height: 44px;
  padding: 10px 14px 10px 20px;
  background: transparent;
  border: 0;
  cursor: pointer;
  text-align: left;
  white-space: nowrap;
}

.motd-eyebrow {
  display: flex;
  align-items: center;
  gap: 8px;
  flex-shrink: 0;
  font-size: 12px;
  font-weight: 700;
  letter-spacing: 0.14em;
  text-transform: uppercase;
  color: #b45309;
  white-space: nowrap;
}

:global(.dark) .motd-eyebrow {
  color: #f59e0b;
}

.motd-diamond {
  font-size: 10px;
}

.motd-eyebrow-short,
.motd-teaser-short {
  display: none;
}

.motd-day {
  flex-shrink: 0;
  margin-left: -6px;
  font-size: 12px;
  color: rgb(var(--color-fg-muted));
}

.motd-age {
  flex-shrink: 0;
  font-size: 12px;
  font-weight: 800;
  letter-spacing: 0.06em;
  padding: 3px 9px;
  border-radius: 5px;
  background: #b45309;
  color: #ffffff;
}

:global(.dark) .motd-age {
  background: #f59e0b;
  color: #1f1300;
}

/* The stage is what tells one strip from the next, so it gives way only
   after the teaser has. */
.motd-stage {
  flex: 0 1 auto;
  min-width: 0;
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
  font-size: 13px;
  font-weight: 600;
  color: rgb(var(--color-fg));
}

.motd-teaser,
.motd-teaser-short {
  flex: 1 1 0;
  min-width: 0;
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
  font-size: 13px;
  color: rgb(var(--color-fg-muted));
}

.motd-toggle:hover .motd-teaser,
.motd-toggle:hover .motd-teaser-short {
  color: rgb(var(--color-fg));
}

.motd-chevron {
  flex-shrink: 0;
  margin-left: auto;
  font-size: 12px;
  color: rgb(var(--color-fg-muted));
  transition: transform 0.15s ease;
}

.motd-chevron--open {
  transform: rotate(180deg);
}

.motd-body {
  position: relative;
  min-width: 0;
  padding: 0 14px 14px 20px;
  overflow-wrap: anywhere;
}

/* Phones: the age group (the filter above already says it) and the day go
   first, the eyebrow and teaser take their short forms. */
@media (max-width: 400px) {
  .motd-toggle {
    gap: 8px;
    padding-right: 12px;
    padding-left: 16px;
  }

  .motd-eyebrow {
    letter-spacing: 0.08em;
  }

  .motd-age,
  .motd-day,
  .motd-eyebrow-long,
  .motd-teaser {
    display: none;
  }

  .motd-eyebrow-short {
    display: inline;
  }

  .motd-teaser-short {
    display: block;
  }

  .motd-body {
    padding-left: 16px;
    padding-right: 12px;
  }
}
</style>
