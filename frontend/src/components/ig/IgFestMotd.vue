<template>
  <!--
    Fest Match of the Day (SB-1930). A 1080×1920 (9:16) Instagram Story card
    for the match MT picked for one age group and stage on one Fest day, in
    the Fest Story's "Mesa Dusk" palette. Top: lockup and the day; then the
    slot, both clubs ringed in their own colours with name and conference,
    the kickoff in venue time and the field, and the pick's "why" — its blurb
    and up to three reasons. A pick with no blurb or reasons drops the panel
    and is still complete.
    Logos are CSS background-images, not <img>, because html2canvas
    mis-renders object-fit.
  -->
  <div
    ref="root"
    class="ig-share-card ig-fest-motd"
    data-testid="ig-share-card"
    data-template="fest-motd"
    :data-mode="mode"
  >
    <div
      class="abs band"
      style="top: 1500px; height: 120px; background: #6e2a6a"
    ></div>
    <div
      class="abs band"
      style="top: 1620px; height: 150px; background: #dd5236"
    ></div>
    <svg
      class="abs"
      width="1080"
      height="260"
      viewBox="0 0 1080 260"
      style="left: 0; top: 1510px"
      aria-hidden="true"
    >
      <path
        d="M0 120 L120 120 L150 60 L360 60 L395 130 L560 130 L600 90 L760 90 L790 40 L1000 40 L1040 110 L1080 110 L1080 260 L0 260 Z"
        fill="#6B2747"
      />
      <path
        d="M0 190 L210 190 L250 150 L470 150 L520 205 L1080 205 L1080 260 L0 260 Z"
        fill="#3A1A35"
      />
      <path
        d="M92 260 L92 130 Q92 110 110 110 Q128 110 128 130 L128 260 Z M92 200 L66 200 Q50 200 50 184 L50 150 Q50 136 62 136 Q74 136 74 150 L74 178 L92 178 Z M128 172 L150 172 L150 136 Q150 122 162 122 Q174 122 174 136 L174 178 Q174 194 156 194 L128 194 Z"
        fill="#1C1226"
      />
    </svg>

    <div class="abs top-row">
      <div
        class="lockup"
        role="img"
        aria-label="MLS NEXT Fest"
        :style="{ backgroundImage: `url(${festLockup})` }"
      ></div>
      <div v-if="dayLabel" class="anton day-pill" data-testid="ig-motd-day">
        {{ dayLabel }}
      </div>
    </div>

    <div class="abs content">
      <div class="head">
        <div class="anton heading" data-testid="ig-motd-heading">
          <span class="heading-mark" aria-hidden="true">◆</span>
          Match of the Day
        </div>
        <div v-if="slotLabel" class="eyebrow slot" data-testid="ig-motd-slot">
          {{ slotLabel }}
        </div>
      </div>

      <div class="teams">
        <div
          v-for="side in sides"
          :key="side.key"
          class="side"
          :data-testid="`ig-motd-side-${side.key}`"
        >
          <div
            class="crest-ring"
            :style="{ borderColor: side.color }"
            :data-testid="`ig-motd-ring-${side.key}`"
          >
            <div
              v-if="side.logoUrl"
              class="crest"
              :style="{ backgroundImage: `url(${side.logoUrl})` }"
            ></div>
            <div v-else class="crest crest-initials">{{ side.initials }}</div>
          </div>
          <div
            class="team team-name"
            :data-testid="`ig-${side.key}-name`"
            :style="{ fontSize: nameSize(side.name, 64) }"
          >
            {{ side.name }}
          </div>
          <div class="rule" :style="{ background: side.color }"></div>
          <div
            v-if="side.line"
            class="eyebrow side-conf"
            :data-testid="`ig-motd-conf-${side.key}`"
          >
            {{ side.line }}
          </div>
        </div>
        <div class="anton vs">VS</div>
      </div>

      <div class="kickoff">
        <div
          v-if="kickoff.time"
          class="anton kickoff-time"
          data-testid="ig-motd-time"
        >
          {{ kickoff.time }}
        </div>
        <div v-if="venueLine" class="venue-line" data-testid="ig-motd-venue">
          {{ venueLine }}
        </div>
      </div>

      <section v-if="hasWhy" class="why" data-testid="ig-motd-why">
        <p
          v-if="blurbText"
          class="why-blurb"
          data-testid="ig-motd-blurb"
          :style="{ fontSize: `${copySizes.blurb}px` }"
        >
          {{ blurbText }}
        </p>
        <ul v-if="reasonTexts.length" class="why-reasons">
          <li
            v-for="(text, i) in reasonTexts"
            :key="i"
            class="why-reason"
            data-testid="ig-motd-reason"
            :style="{ fontSize: `${copySizes.reason}px` }"
          >
            <span class="why-mark" aria-hidden="true">▸</span>
            <span>{{ text }}</span>
          </li>
        </ul>
      </section>
    </div>

    <div class="abs gold-bar">
      <div>
        <!-- SB-1933: this card sends viewers to the Ranking tab, not the
             scores, so it names it. -->
        <div class="gold-eyebrow" data-testid="ig-motd-footer-eyebrow">
          CROSS-CONFERENCE LEADERS · POWER RATING AFTER FEST
        </div>
        <div class="anton gold-url" data-testid="ig-motd-footer-url">
          MISSINGTABLE.COM/RANKING
        </div>
      </div>
      <div
        class="mt-logo"
        role="img"
        aria-label="Missing Table"
        :style="{ backgroundImage: `url(${mtLogo})` }"
      ></div>
    </div>
  </div>
</template>

<script>
import { computed, ref, toRefs } from 'vue';
import { isUsableAccent, useIgShareData } from '@/composables/useIgShareData';
import {
  festKickoff,
  festNameSize,
  festVenueLine,
  sideStats,
} from '@/utils/festCard';
import {
  motdBlurb,
  motdCopySizes,
  motdDayLabel,
  motdReasons,
  motdSlotLabel,
  motdTeamLine,
} from '@/utils/festMotd';
import festLockup from '@/assets/ig/mls-next-fest-reversed.png';
import mtLogo from '@/assets/ig/mt-logo-clear.png';

// The Fest gold: a club with no usable colour on file borrows it rather
// than advertising the gap.
const FEST_GOLD = '#F6B637';

export default {
  name: 'IgFestMotd',
  props: {
    match: { type: Object, required: true },
    photoSrc: { type: String, default: null },
    photoIsCrossOrigin: { type: Boolean, default: false },
    events: { type: Array, default: () => [] },
    mode: {
      type: String,
      required: true,
      validator: v => ['preview', 'result'].includes(v),
    },
    // The pick: one entry of GET /api/tournaments/{id}/motd. Null draws the
    // fixture with no slot line and no "why".
    motd: { type: Object, default: null },
    // GET /api/matches/{id}/matchup, for each side's conference. Null while
    // loading or when it failed: the card is complete without it.
    matchup: { type: Object, default: null },
  },
  setup(props) {
    const root = ref(null);
    const { match, mode, events } = toRefs(props);
    const data = useIgShareData(match, mode, events);

    const slotLabel = computed(() => motdSlotLabel(props.motd, props.match));
    const dayLabel = computed(() => motdDayLabel(props.motd, props.match));
    const kickoff = computed(() => festKickoff(props.match));
    const venueLine = computed(() => festVenueLine(props.match));

    const blurbText = computed(() => motdBlurb(props.motd));
    const reasonTexts = computed(() => motdReasons(props.motd));
    const hasWhy = computed(
      () => !!blurbText.value || reasonTexts.value.length > 0
    );
    const copySizes = computed(() =>
      motdCopySizes(blurbText.value, reasonTexts.value)
    );

    // The same test as the share modal's accent picker: rejects the seeded
    // grey and anything too dark to read on the dusk ground.
    const clubColor = club =>
      isUsableAccent(club?.primary_color) ? club.primary_color : FEST_GOLD;

    const sides = computed(() => {
      const m = props.match || {};
      const side = (key, name, logoUrl, initials, club, matchupSide) => ({
        key,
        name,
        logoUrl,
        initials,
        color: clubColor(club),
        line: motdTeamLine(sideStats(props.matchup ? matchupSide : null)),
      });
      return [
        side(
          'home',
          data.homeTeamName.value,
          data.homeLogoUrl.value,
          data.homeInitials.value,
          m.home_team_club,
          props.matchup?.home
        ),
        side(
          'away',
          data.awayTeamName.value,
          data.awayLogoUrl.value,
          data.awayInitials.value,
          m.away_team_club,
          props.matchup?.away
        ),
      ];
    });

    return {
      root,
      slotLabel,
      dayLabel,
      kickoff,
      venueLine,
      blurbText,
      reasonTexts,
      hasWhy,
      copySizes,
      sides,
      nameSize: festNameSize,
      festLockup,
      mtLogo,
    };
  },
};
</script>

<style scoped>
.ig-share-card {
  position: relative;
  width: 1080px;
  height: 1920px;
  overflow: hidden;
  background: #24163f;
  font-family: Inter, sans-serif;
  color: #e9d6b5;
  isolation: isolate;
}

.abs {
  position: absolute;
}

.anton {
  font-family: Anton, sans-serif;
  font-weight: 400;
}

.team {
  font-family: 'Barlow Condensed', sans-serif;
  font-style: italic;
  font-weight: 900;
  text-transform: uppercase;
  letter-spacing: 0.5px;
}

.eyebrow {
  font-weight: 800;
  letter-spacing: 6px;
  text-transform: uppercase;
}

.band {
  left: 0;
  width: 1080px;
}

/* ── top row ─────────────────────────────────────────────── */
.top-row {
  left: 64px;
  right: 64px;
  top: 64px;
  display: flex;
  justify-content: space-between;
  align-items: center;
}

.lockup {
  /* 768×335 asset */
  height: 112px;
  width: 257px;
  background-size: contain;
  background-position: left center;
  background-repeat: no-repeat;
  filter: drop-shadow(0 2px 6px rgba(0, 0, 0, 0.45));
}

/* A solid gold badge, as the Fest Story's age group (SB-1916). */
.day-pill {
  font-size: 48px;
  line-height: 1.25;
  padding: 4px 26px;
  border-radius: 14px;
  background: #f6b637;
  color: #1c1226;
  white-space: nowrap;
}

/* ── content column: the "why" panel is optional, so the blocks are spaced
   by flex rather than pinned, and the card reads whole without it. ──── */
.content {
  left: 64px;
  right: 64px;
  top: 220px;
  height: 1270px;
  display: flex;
  flex-direction: column;
  justify-content: space-evenly;
  gap: 28px;
}

/* One line: at 112px Anton broke as "MATCH OF THE / DAY". 88px fits the
   952px content width with the mark. */
.heading {
  font-size: 88px;
  line-height: 1;
  color: #f6b637;
  text-transform: uppercase;
  white-space: nowrap;
}

.heading-mark {
  font-size: 60px;
  vertical-align: middle;
}

.slot {
  font-size: 34px;
  letter-spacing: 5px;
  color: #e9c9f0;
  margin-top: 18px;
}

.teams {
  position: relative;
  display: grid;
  grid-template-columns: repeat(2, minmax(0, 1fr));
  gap: 120px;
}

.side {
  display: flex;
  flex-direction: column;
  align-items: center;
  min-width: 0;
}

/* The club colour is the ring; the crest sits on the dusk, as on the other
   Fest cards. A border, not a box-shadow spread, which html2canvas fills. */
.crest-ring {
  width: 236px;
  height: 236px;
  border-radius: 50%;
  border: 10px solid #f6b637;
  background: #2e1b3d;
  display: flex;
  align-items: center;
  justify-content: center;
  box-sizing: border-box;
  flex-shrink: 0;
}

.crest {
  width: 170px;
  height: 170px;
  background-size: contain;
  background-position: center;
  background-repeat: no-repeat;
  filter: drop-shadow(0 6px 14px rgba(0, 0, 0, 0.45));
}

.crest-initials {
  display: flex;
  align-items: center;
  justify-content: center;
  border-radius: 50%;
  background: #e9d6b5;
  color: #1c1226;
  font-family: Anton, sans-serif;
  font-size: 64px;
}

/* Team names: shrink by length (inline font-size), wrap, two lines max. */
.team-name {
  margin-top: 22px;
  line-height: 1.05;
  max-height: 2.1em;
  overflow: hidden;
  overflow-wrap: anywhere;
  max-width: 100%;
  text-align: center;
}

.rule {
  width: 120px;
  height: 8px;
  border-radius: 4px;
  margin-top: 14px;
}

.side-conf {
  font-size: 22px;
  letter-spacing: 4px;
  color: #f6b637;
  margin-top: 14px;
  text-align: center;
}

.vs {
  position: absolute;
  left: 50%;
  top: 118px;
  transform: translate(-50%, -50%);
  font-size: 72px;
  color: #f6b637;
}

.kickoff {
  text-align: center;
}

.kickoff-time {
  font-size: 120px;
  line-height: 1;
}

.venue-line {
  font-size: 30px;
  font-weight: 800;
  margin-top: 14px;
}

/* ── the "why" ───────────────────────────────────────────── */
.why {
  background: #2e1b3d;
  border-left: 8px solid #f6b637;
  border-radius: 20px;
  padding: 30px 36px;
  display: flex;
  flex-direction: column;
  gap: 20px;
}

.why-blurb {
  margin: 0;
  font-weight: 800;
  line-height: 1.2;
  color: #fff6e6;
}

.why-reasons {
  list-style: none;
  margin: 0;
  padding: 0;
  display: flex;
  flex-direction: column;
  gap: 12px;
}

.why-reason {
  display: flex;
  gap: 14px;
  line-height: 1.25;
  font-weight: 600;
}

.why-mark {
  color: #f6b637;
  flex-shrink: 0;
}

/* ── gold bar ────────────────────────────────────────────── */
.gold-bar {
  left: 0;
  right: 0;
  bottom: 0;
  height: 150px;
  background: #f6b637;
  color: #1c1226;
  display: flex;
  align-items: center;
  justify-content: space-between;
  padding: 0 64px;
  box-sizing: border-box;
  gap: 24px;
}

/* The other Fest cards set 22px / 72px. This footer is longer (SB-1933).
   Measured in a browser: Anton at 60px renders the URL ~880px wide, which
   squeezed the logo. 50px (~735px) fits the 769px left of the 159px logo. */
.gold-eyebrow {
  font-size: 18px;
  font-weight: 800;
  letter-spacing: 3px;
  white-space: nowrap;
}

.gold-url {
  font-size: 50px;
  line-height: 1;
  white-space: nowrap;
}

.mt-logo {
  /* 512×323 asset */
  height: 100px;
  width: 159px;
  flex-shrink: 0;
  background-size: contain;
  background-position: center;
  background-repeat: no-repeat;
}
</style>
