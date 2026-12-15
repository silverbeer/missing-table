<template>
  <!--
    Fest Team Schedule (SB-1917): one team's Fest matches on one card. A
    preview before any result, a running record while the Fest is on, a
    recap once every match is final. `format` picks the 4:5 feed post
    (1080×1350) or the 9:16 Story (1080×1920).
    Crests are CSS background-images, not <img>, because html2canvas
    mis-renders object-fit (see IgFestPost).
  -->
  <div
    ref="root"
    class="ig-share-card fs"
    :class="[`fs--${format}`, `fs--${density}`, `fs--${phase}`]"
    data-testid="ig-share-card"
    data-template="fest-schedule"
    :data-phase="phase"
    :data-format="format"
  >
    <div class="abs bands" aria-hidden="true">
      <div style="background: #24163f; flex: 25"></div>
      <div style="background: #3d1f57; flex: 9"></div>
      <div style="background: #6e2a6a; flex: 7"></div>
      <div style="background: #a8386a; flex: 5.5"></div>
      <div style="background: #dd5236; flex: 5"></div>
      <div style="background: #f08a2b; flex: 4.5"></div>
    </div>
    <div class="abs sun" aria-hidden="true"></div>
    <svg
      v-if="format === 'story'"
      class="abs mesa"
      width="1080"
      height="200"
      viewBox="0 0 1080 200"
      aria-hidden="true"
    >
      <path
        d="M0 60 L120 60 L150 20 L360 20 L395 70 L560 70 L600 40 L760 40 L790 10 L1000 10 L1040 50 L1080 50 L1080 200 L0 200 Z"
        fill="#6B2747"
      />
      <path
        d="M0 110 L210 110 L250 80 L470 80 L520 120 L1080 120 L1080 200 L0 200 Z"
        fill="#3A1A35"
      />
      <path d="M0 160 L1080 150 L1080 200 L0 200 Z" fill="#1C1226" />
    </svg>
    <div class="abs ground" aria-hidden="true"></div>

    <div class="abs content">
      <div class="top-row">
        <div
          class="lockup"
          role="img"
          aria-label="MLS NEXT Fest"
          :style="{ backgroundImage: `url(${festLockup})` }"
        ></div>
        <div v-if="schedule.ageGroup" class="anton age-pill">
          {{ schedule.ageGroup }}
        </div>
      </div>

      <div class="hero">
        <div class="eyebrow" data-testid="fs-eyebrow">{{ eyebrow }}</div>
        <div
          v-if="format === 'story' && phase !== 'preview'"
          class="anton big-record"
          data-testid="fs-big-record"
        >
          {{ recordText }}
        </div>
        <div
          v-if="schedule.teamLogoUrl"
          class="crest"
          :style="crestStyle"
        ></div>
        <div v-else class="crest crest-initials">
          {{ schedule.teamInitials }}
        </div>
        <div
          class="team team-name"
          data-testid="fs-team-name"
          :style="{ fontSize: nameSize(schedule.teamName, nameBase) }"
        >
          {{ schedule.teamName }}
        </div>
      </div>

      <div v-if="phase !== 'preview'" class="record" data-testid="fs-record">
        <div v-if="format === 'post'" class="stat">
          <div class="anton stat-value">{{ recordText }}</div>
          <div class="stat-label" data-testid="fs-record-label">
            {{ recordLabel }}
          </div>
        </div>
        <div class="stat">
          <div class="anton stat-value">{{ record.gf }}</div>
          <div class="stat-label">GOALS FOR</div>
        </div>
        <div class="stat">
          <div class="anton stat-value">{{ record.ga }}</div>
          <div class="stat-label">AGAINST</div>
        </div>
        <div v-if="finishText" class="stat" data-testid="fs-finish">
          <div class="anton stat-value">{{ finishOrdinal }}</div>
          <div class="stat-label">{{ finishText }}</div>
        </div>
      </div>

      <div
        v-if="phase === 'recap' && scorersText"
        class="scorers"
        data-testid="fs-scorers"
      >
        <span class="scorers-label">TOP SCORERS</span>
        {{ scorersText }}
      </div>

      <div class="rows" data-testid="fs-rows">
        <div
          v-for="row in schedule.rows"
          :key="row.id"
          class="row"
          :class="{ 'row--next': row.isNext }"
          data-testid="fs-row"
          :data-status="row.status"
        >
          <div class="when">
            <div v-if="row.day" class="dow">{{ row.day }}</div>
            <div class="anton date">{{ row.date }}</div>
          </div>
          <div
            v-if="row.opponent.logoUrl"
            class="opp-crest"
            :style="{ backgroundImage: `url(${row.opponent.logoUrl})` }"
          ></div>
          <div v-else class="opp-crest opp-initials">
            {{ row.opponent.initials }}
          </div>
          <div class="who">
            <div class="team opp-name">
              <span class="vs">{{ row.vs }}</span> {{ row.opponent.name }}
            </div>
            <div class="sub">{{ subLine(row) }}</div>
          </div>
          <div class="anton chip" :class="chipClass(row)" data-testid="fs-chip">
            {{ chipText(row) }}
            <!-- A shootout worth points (SB-2122) is part of the result, so
                 it sits on the chip, under the score: on one line it would
                 squeeze the opponent's name. -->
            <div v-if="chipPk(row)" class="chip-pk" data-testid="fs-chip-pk">
              {{ chipPk(row) }}
            </div>
          </div>
        </div>
        <!-- Club Day (SB-1953): a day with more matches than the card holds
             says how many it left out rather than splitting the card. -->
        <div v-if="schedule.more > 0" class="more" data-testid="fs-more">
          +{{ schedule.more }} more
          {{ schedule.more === 1 ? 'match' : 'matches' }}
          on missingtable.com
        </div>
      </div>
    </div>

    <div class="abs gold-bar">
      <div>
        <div v-if="format === 'story'" class="gold-eyebrow">
          TRACK EVERY FEST SCORE
        </div>
        <div class="anton gold-url">MISSINGTABLE.COM</div>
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
import { computed, ref } from 'vue';
import { festNameSize } from '@/utils/festCard';
import { ordinal, recordFormat } from '@/utils/festSchedule';
import { groupLabel } from '@/utils/festCard';
import festLockup from '@/assets/ig/mls-next-fest-reversed.png';
import mtLogo from '@/assets/ig/mt-logo-clear.png';

export default {
  name: 'IgFestSchedule',
  props: {
    /**
     * Built by the share modal from utils/festSchedule:
     * { teamName, teamLogoUrl, teamInitials, ageGroup, phase, eyebrow,
     *   rows, record, finish: {position, size} | null, group,
     *   scorers: [{name, goals}] | null, density }
     */
    schedule: { type: Object, required: true },
    format: {
      type: String,
      default: 'post',
      validator: v => ['post', 'story'].includes(v),
    },
    // The dispatcher passes every card the same props; these are unused.
    match: { type: Object, default: null },
    mode: { type: String, default: 'preview' },
    events: { type: Array, default: () => [] },
  },
  setup(props) {
    const root = ref(null);
    const phase = computed(() => props.schedule.phase || 'preview');
    const density = computed(() => props.schedule.density || 'roomy');
    const record = computed(
      () => props.schedule.record || { w: 0, d: 0, l: 0, gf: 0, ga: 0 }
    );
    // W-L where the tournament scores shootouts and there is no draw (SB-2122).
    const recordShape = computed(() =>
      recordFormat(record.value, props.schedule.rows)
    );
    const recordText = computed(() => recordShape.value.text);
    const recordLabel = computed(() => recordShape.value.label);
    const eyebrow = computed(() => props.schedule.eyebrow || 'Fest schedule');

    // Group finish only on the recap: a table mid-Fest is not a finish.
    const finish = computed(() =>
      phase.value === 'recap' ? props.schedule.finish : null
    );
    const finishOrdinal = computed(() =>
      finish.value ? ordinal(finish.value.position) : null
    );
    const finishText = computed(() => {
      if (!finish.value) return null;
      const g = groupLabel(props.schedule.group);
      return g ? `IN ${g.toUpperCase()}` : `OF ${finish.value.size}`;
    });

    const scorersText = computed(() => {
      const s = props.schedule.scorers;
      if (!s?.length) return null;
      return s.map(p => `${p.name} ${p.goals}`).join(' · ');
    });

    const nameBase = computed(() => (props.format === 'story' ? 76 : 64));
    const crestStyle = computed(() => ({
      backgroundImage: `url(${props.schedule.teamLogoUrl})`,
    }));

    const subLine = row => {
      const parts = [];
      // Club Day rows (SB-1968) name the club's team and league instead.
      if (row.label) parts.push(row.label);
      else if (row.stage) parts.push(row.stage);
      // A result needs no "Final": the chip already shows it (SB-1968).
      if (row.status === 'final') {
        // A scored shootout is on the chip instead (SB-2122).
        if (row.result?.pens && !chipPk(row)) parts.push(row.result.pens);
      } else if (row.status === 'live') {
        parts.push('Live now');
      } else if (row.isNext && row.time) {
        // The NEXT chip replaces the kickoff, so the line carries it.
        parts.push(row.time);
      }
      // An upcoming row's kickoff is on its chip; the line adds the field.
      if (row.status !== 'final' && row.field) parts.push(row.field);
      return parts.join(' · ');
    };

    // "5–4 pens" under a final's score where the shootout is worth points.
    function chipPk(row) {
      return row.status === 'final' && row.result?.shootoutPoints
        ? row.result.pens
        : null;
    }

    const chipText = row => {
      if (row.status === 'final')
        return `${row.result.letter} ${row.result.score}`.trim();
      if (row.status === 'live') return `LIVE ${row.result.score}`;
      if (row.isNext) return 'NEXT';
      return row.time || 'TBD';
    };
    const chipClass = row => {
      if (row.status === 'final') return `chip--${row.result.letter}`;
      if (row.status === 'live') return 'chip--live';
      if (row.isNext) return 'chip--next';
      return 'chip--time';
    };

    return {
      root,
      phase,
      density,
      record,
      recordText,
      recordLabel,
      eyebrow,
      finishOrdinal,
      finishText,
      scorersText,
      nameBase,
      crestStyle,
      subLine,
      chipText,
      chipPk,
      chipClass,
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
  overflow: hidden;
  background: #1c1226;
  font-family: Inter, sans-serif;
  color: #e9d6b5;
  isolation: isolate;
}
.fs--post {
  height: 1350px;
}
.fs--story {
  height: 1920px;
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
}

/* ── background: dusk bands, the sun, the ground ───────────── */
.bands {
  left: 0;
  top: 0;
  width: 1080px;
  height: 560px;
  display: flex;
  flex-direction: column;
}
.fs--story .bands {
  height: 900px;
}
.sun {
  left: 330px;
  top: 190px;
  width: 420px;
  height: 420px;
  border-radius: 50%;
  background: #f6b637;
  opacity: 0.92;
}
.fs--story .sun {
  left: 290px;
  top: 420px;
  width: 500px;
  height: 500px;
  opacity: 1;
}
.mesa {
  left: 0;
  top: 820px;
}
.ground {
  left: 0;
  right: 0;
  top: 520px;
  bottom: 0;
  background: #1c1226;
}
.fs--story .ground {
  top: 1010px;
}

/* ── content column ───────────────────────────────────────── */
.content {
  left: 0;
  right: 0;
  top: 0;
  bottom: 110px;
  display: flex;
  flex-direction: column;
  box-sizing: border-box;
}
.fs--story .content {
  bottom: 150px;
}

.top-row {
  display: flex;
  justify-content: space-between;
  align-items: center;
  padding: 44px 56px 0;
}
.fs--story .top-row {
  padding: 64px 64px 0;
}
.lockup {
  height: 92px;
  width: 211px;
  background-size: contain;
  background-position: left center;
  background-repeat: no-repeat;
  filter: drop-shadow(0 2px 6px rgba(0, 0, 0, 0.45));
}
.fs--story .lockup {
  height: 112px;
  width: 257px;
}
.age-pill {
  font-size: 46px;
  line-height: 1.25;
  padding: 4px 26px;
  border-radius: 14px;
  background: #f6b637;
  color: #1c1226;
}
.fs--story .age-pill {
  font-size: 52px;
}

.hero {
  display: flex;
  flex-direction: column;
  align-items: center;
  gap: 16px;
  margin-top: 4px;
}
.fs--story .hero {
  margin-top: 36px;
  gap: 20px;
}
.eyebrow {
  font-weight: 800;
  font-size: 26px;
  letter-spacing: 7px;
  text-transform: uppercase;
  color: #f6b637;
}
.fs--story .eyebrow {
  font-size: 30px;
  letter-spacing: 8px;
}
.big-record {
  font-size: 230px;
  line-height: 1.05;
  color: #fff6e6;
  text-shadow: 0 6px 24px rgba(0, 0, 0, 0.45);
  margin-bottom: 40px;
}
.crest {
  width: 190px;
  height: 190px;
  background-size: contain;
  background-position: center;
  background-repeat: no-repeat;
  filter: drop-shadow(0 8px 18px rgba(0, 0, 0, 0.55));
}
.fs--story .crest {
  width: 230px;
  height: 230px;
}
.fs--compact .crest {
  width: 150px;
  height: 150px;
}
.fs--tight .crest {
  width: 120px;
  height: 120px;
}
.crest-initials {
  display: flex;
  align-items: center;
  justify-content: center;
  border-radius: 50%;
  background: #e9d6b5;
  color: #1c1226;
  font-family: Anton, sans-serif;
  font-size: 72px;
}
.team-name {
  max-width: 940px;
  box-sizing: border-box;
  padding: 6px 26px;
  border-radius: 14px;
  background: rgba(20, 12, 30, 0.82);
  line-height: 1.2;
  text-align: center;
  color: #fff6e6;
}

/* ── record strip ─────────────────────────────────────────── */
.record {
  display: flex;
  justify-content: center;
  gap: 14px;
  margin-top: 24px;
}
.stat {
  display: flex;
  flex-direction: column;
  align-items: center;
  min-width: 150px;
  padding: 10px 20px 12px;
  border-radius: 16px;
  background: #2e1b3d;
}
.stat-value {
  font-size: 50px;
  line-height: 1.2;
  color: #fff6e6;
}
.stat-label {
  font-size: 15px;
  font-weight: 800;
  letter-spacing: 3px;
  color: #c9b8d6;
  white-space: nowrap;
}
.fs--tight .stat-value {
  font-size: 40px;
}

.scorers {
  margin: 16px 56px 0;
  text-align: center;
  font-size: 24px;
  font-weight: 700;
  line-height: 1.3;
  color: #fff6e6;
}
.scorers-label {
  font-weight: 800;
  font-size: 18px;
  letter-spacing: 4px;
  color: #f6b637;
  margin-right: 10px;
}

/* ── the matches ──────────────────────────────────────────── */
.rows {
  flex-grow: 1;
  display: flex;
  flex-direction: column;
  justify-content: center;
  gap: 14px;
  padding: 22px 48px;
}
.fs--story .rows {
  gap: 18px;
  padding: 36px 56px;
}
.fs--compact .rows {
  gap: 10px;
}
.fs--tight .rows {
  gap: 8px;
  padding-top: 14px;
  padding-bottom: 14px;
}
.row {
  display: flex;
  align-items: center;
  gap: 22px;
  padding: 12px 22px;
  border-radius: 18px;
  background: rgba(233, 214, 181, 0.07);
  border: 3px solid transparent;
}
.fs--story .row {
  padding: 16px 24px;
}
.fs--tight .row {
  padding: 6px 18px;
  gap: 16px;
}
.row--next {
  background: rgba(246, 182, 55, 0.16);
  border-color: #f6b637;
}
.more {
  text-align: center;
  font-size: 26px;
  font-weight: 700;
  letter-spacing: 1px;
  color: #f6b637;
}
.when {
  display: flex;
  flex-direction: column;
  align-items: center;
  width: 110px;
  flex-shrink: 0;
}
.dow {
  font-size: 20px;
  font-weight: 800;
  letter-spacing: 4px;
  color: #f6b637;
}
.date {
  font-size: 38px;
  line-height: 1.2;
  color: #fff6e6;
}
.fs--tight .date {
  font-size: 30px;
}
.opp-crest {
  width: 72px;
  height: 72px;
  flex-shrink: 0;
  background-size: contain;
  background-position: center;
  background-repeat: no-repeat;
}
.fs--story .opp-crest {
  width: 84px;
  height: 84px;
}
.fs--tight .opp-crest {
  width: 54px;
  height: 54px;
}
.opp-initials {
  border-radius: 50%;
  background: #e9d6b5;
  color: #1c1226;
  display: flex;
  align-items: center;
  justify-content: center;
  font-family: Anton, sans-serif;
  font-size: 24px;
}
.who {
  flex-grow: 1;
  min-width: 0;
  display: flex;
  flex-direction: column;
  gap: 2px;
}
.opp-name {
  font-size: 38px;
  line-height: 1.15;
  color: #fff6e6;
  overflow-wrap: anywhere;
}
.fs--story .opp-name {
  font-size: 44px;
}
.fs--tight .opp-name {
  font-size: 30px;
}
.vs {
  color: #f6b637;
}
.sub {
  font-size: 20px;
  font-weight: 700;
  line-height: 1.3;
  color: #c9b8d6;
}
.fs--tight .sub {
  font-size: 17px;
}
.chip {
  flex-shrink: 0;
  min-width: 150px;
  box-sizing: border-box;
  text-align: center;
  font-size: 38px;
  line-height: 1.25;
  border-radius: 14px;
  padding: 6px 16px;
  white-space: nowrap;
}
.fs--story .chip {
  font-size: 44px;
  min-width: 170px;
}
.fs--tight .chip {
  font-size: 30px;
  min-width: 130px;
}
.chip-pk {
  font-family: Inter, sans-serif;
  font-size: 20px;
  font-weight: 800;
  line-height: 1.1;
  letter-spacing: 1px;
}
.fs--tight .chip-pk {
  font-size: 16px;
}
.chip--W {
  background: #2b8a3e;
  color: #ffffff;
}
.chip--D {
  background: #5c4a6e;
  color: #ffffff;
}
.chip--L {
  background: #c92a2a;
  color: #ffffff;
}
.chip--live {
  background: #fff6e6;
  color: #c92a2a;
}
.chip--next {
  background: #f6b637;
  color: #1c1226;
}
.chip--time {
  border: 3px solid #6e2a6a;
  color: #fff6e6;
  font-size: 32px;
}

/* ── gold bar ─────────────────────────────────────────────── */
.gold-bar {
  left: 0;
  right: 0;
  bottom: 0;
  height: 110px;
  background: #f6b637;
  color: #1c1226;
  display: flex;
  align-items: center;
  justify-content: space-between;
  padding: 0 56px;
  box-sizing: border-box;
}
.fs--story .gold-bar {
  height: 150px;
  padding: 0 64px;
}
.gold-eyebrow {
  font-size: 20px;
  font-weight: 800;
  letter-spacing: 5px;
}
.gold-url {
  font-size: 58px;
  line-height: 1.1;
}
.fs--story .gold-url {
  font-size: 64px;
}
.mt-logo {
  height: 76px;
  width: 120px;
  background-size: contain;
  background-position: center;
  background-repeat: no-repeat;
}
.fs--story .mt-logo {
  height: 90px;
  width: 140px;
}
</style>
