<template>
  <!--
    Club Day "Fixtures" card (SB-2034): the light alternative to the dusk
    Team Schedule card (IgFestSchedule) for a club's day. A printed fixture
    list on paper: kickoff down the left, the club's team and its opponent
    across. Titled FIXTURES for the day's schedule, RESULTS once every match
    is in. Same `schedule` prop as IgFestSchedule, from clubDaySchedule().
    1080×1350 (Instagram 4:5). Crests are CSS background-images, not <img>,
    because html2canvas mis-renders object-fit (see IgFestPost).
  -->
  <div
    ref="root"
    class="ig-share-card fx"
    :class="[`fx--${density}`, `fx--${phase}`]"
    data-testid="ig-share-card"
    data-template="club-day-fixtures"
    :data-phase="phase"
  >
    <div class="band">
      <div
        class="lockup"
        role="img"
        aria-label="MLS NEXT Fest"
        :style="{ backgroundImage: `url(${festLockup})` }"
      ></div>
      <div v-if="schedule.ageGroup" class="anton band-date">
        {{ schedule.ageGroup }}
      </div>
    </div>

    <div class="hero">
      <div v-if="schedule.teamLogoUrl" class="crest" :style="crestStyle"></div>
      <div v-else class="crest crest-initials">
        {{ schedule.teamInitials }}
      </div>
      <div class="hero-text">
        <div
          class="team club-name"
          data-testid="fx-team-name"
          :style="{ fontSize: nameSize(schedule.teamName, 64) }"
        >
          {{ schedule.teamName }}
        </div>
        <div class="anton title" data-testid="fx-title">{{ title }}</div>
        <div class="kicker" data-testid="fx-kicker">{{ kicker }}</div>
      </div>
    </div>

    <div class="rule"></div>

    <div class="rows" data-testid="fx-rows">
      <div
        v-for="row in schedule.rows"
        :key="row.id"
        class="row"
        :class="{ 'row--next': row.isNext, [`row--${row.status}`]: true }"
        data-testid="fx-row"
        :data-status="row.status"
      >
        <div class="when" :class="whenClass(row)" data-testid="fx-when">
          <template v-if="row.status === 'final'">
            <div class="anton when-main">{{ row.result.score }}</div>
            <div class="when-sub">{{ resultWord(row) }}</div>
          </template>
          <template v-else-if="row.status === 'live'">
            <div class="anton when-main">{{ row.result.score }}</div>
            <div class="when-sub">LIVE</div>
          </template>
          <template v-else>
            <div class="anton when-main">{{ clock(row.time).main }}</div>
            <div class="when-sub">{{ clock(row.time).suffix }}</div>
          </template>
        </div>
        <div class="age">{{ row.ageGroup || row.date }}</div>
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
            <span class="v">v</span> {{ row.opponent.name }}
          </div>
          <div class="sub" data-testid="fx-sub">{{ subLine(row) }}</div>
        </div>
        <div v-if="row.isNext" class="next-tag">NEXT</div>
      </div>
      <div v-if="schedule.more > 0" class="more" data-testid="fx-more">
        +{{ schedule.more }}
        {{ schedule.more === 1 ? 'more match' : 'more matches' }} on
        missingtable.com
      </div>
    </div>

    <div class="foot">
      <div class="anton foot-url">MISSINGTABLE.COM</div>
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
import festLockup from '@/assets/ig/mls-next-fest-reversed.png';
import mtLogo from '@/assets/ig/mt-logo-clear.png';

/** "10:00AM" → { main: '10:00', suffix: 'AM' }; anything else as is. */
export function splitClock(time) {
  const m = /^(\d{1,2}:\d{2})\s*([AP]M)$/i.exec(String(time || '').trim());
  if (m) return { main: m[1], suffix: m[2].toUpperCase() };
  return { main: time || 'TBD', suffix: '' };
}

/** FIXTURES while any match is still to play; RESULTS once all are in. */
export function fixturesTitle(phase) {
  return phase === 'recap' ? 'RESULTS' : 'FIXTURES';
}

export default {
  name: 'IgClubDayFixtures',
  props: {
    /** clubDaySchedule(...) from utils/clubDay. */
    schedule: { type: Object, required: true },
    // Passed by the share modal to every design; this card is post-only.
    format: { type: String, default: 'post' },
  },
  setup(props) {
    const root = ref(null);
    const phase = computed(() => props.schedule.phase || 'preview');
    const density = computed(() => props.schedule.density || 'roomy');
    const title = computed(() => fixturesTitle(phase.value));

    const total = computed(
      () => (props.schedule.rows?.length || 0) + (props.schedule.more || 0)
    );
    const kicker = computed(() => {
      const n = total.value;
      const count = `${n} ${n === 1 ? 'match' : 'matches'}`;
      if (phase.value === 'preview') return count;
      const r = props.schedule.record || {};
      const wdl = `W${r.w ?? 0} D${r.d ?? 0} L${r.l ?? 0}`;
      if (phase.value === 'recap') return `${count} · ${wdl}`;
      return `${r.played ?? 0} of ${n} played · ${wdl}`;
    });

    const crestStyle = computed(() => ({
      backgroundImage: `url(${props.schedule.teamLogoUrl})`,
    }));

    const subLine = row => {
      const parts = [];
      if (row.label) parts.push(row.label);
      else if (row.stage) parts.push(row.stage);
      if (row.status === 'final' && row.result?.pens)
        parts.push(row.result.pens);
      if (row.status !== 'final' && row.field) parts.push(row.field);
      return parts.join(' · ');
    };

    const resultWord = row =>
      ({ W: 'WIN', D: 'DRAW', L: 'LOSS' })[row.result?.letter] || 'FULL TIME';

    const whenClass = row => {
      if (row.status === 'live') return 'when--live';
      if (row.status === 'final' && row.result?.letter)
        return `when--${row.result.letter}`;
      if (row.status === 'final') return 'when--ft';
      return 'when--time';
    };

    return {
      root,
      phase,
      density,
      title,
      kicker,
      crestStyle,
      subLine,
      resultWord,
      whenClass,
      clock: splitClock,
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
  height: 1350px;
  overflow: hidden;
  background: #f7f3ea;
  font-family: Inter, sans-serif;
  color: #0f1b33;
  display: flex;
  flex-direction: column;
  isolation: isolate;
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

/* ── top band ─────────────────────────────────────────────── */
.band {
  flex-shrink: 0;
  height: 118px;
  background: #1d47b8;
  display: flex;
  align-items: center;
  justify-content: space-between;
  padding: 0 56px;
  box-sizing: border-box;
}
.lockup {
  height: 78px;
  width: 180px;
  background-size: contain;
  background-position: left center;
  background-repeat: no-repeat;
}
.band-date {
  font-size: 50px;
  line-height: 1.2;
  letter-spacing: 1px;
  color: #ffffff;
}

/* ── hero: crest, club, title ─────────────────────────────── */
.hero {
  flex-shrink: 0;
  display: flex;
  align-items: center;
  gap: 40px;
  padding: 44px 56px 30px;
}
.fx--tight .hero {
  padding: 30px 56px 22px;
}
.crest {
  width: 200px;
  height: 200px;
  flex-shrink: 0;
  background-size: contain;
  background-position: center;
  background-repeat: no-repeat;
}
.fx--compact .crest {
  width: 170px;
  height: 170px;
}
.fx--tight .crest {
  width: 140px;
  height: 140px;
}
.crest-initials {
  display: flex;
  align-items: center;
  justify-content: center;
  border-radius: 50%;
  background: #1d47b8;
  color: #ffffff;
  font-family: Anton, sans-serif;
  font-size: 72px;
}
.hero-text {
  min-width: 0;
  display: flex;
  flex-direction: column;
}
.club-name {
  line-height: 1.05;
  color: #0f1b33;
  overflow-wrap: anywhere;
}
.title {
  font-size: 150px;
  line-height: 1.02;
  letter-spacing: 2px;
  color: #1d47b8;
}
.fx--tight .title {
  font-size: 120px;
}
.kicker {
  margin-top: 6px;
  font-size: 26px;
  font-weight: 800;
  letter-spacing: 5px;
  text-transform: uppercase;
  color: #5b6478;
}

.rule {
  flex-shrink: 0;
  height: 6px;
  margin: 0 36px;
  background: #0f1b33;
}

/* ── the matches ──────────────────────────────────────────── */
.rows {
  flex-grow: 1;
  display: flex;
  flex-direction: column;
  justify-content: center;
  padding: 8px 36px 16px;
}
.row {
  display: flex;
  align-items: center;
  gap: 24px;
  padding: 22px 20px;
}
.row + .row {
  border-top: 2px solid #ddd5c4;
}
.fx--roomy .row {
  padding: 34px 20px;
  gap: 28px;
}
.fx--compact .row {
  padding: 16px 20px;
}
.fx--tight .row {
  padding: 10px 20px;
  gap: 18px;
}
.row--next {
  border-radius: 14px;
  background: #fde8cc;
}
.row--next,
.row--next + .row {
  border-top-color: transparent;
}

.when {
  width: 168px;
  flex-shrink: 0;
  display: flex;
  flex-direction: column;
  align-items: flex-start;
}
.when-main {
  font-size: 58px;
  line-height: 1.1;
  font-variant-numeric: tabular-nums;
  color: #0f1b33;
}
.fx--roomy .when-main {
  font-size: 70px;
}
.fx--compact .when-main {
  font-size: 50px;
}
.fx--tight .when-main {
  font-size: 40px;
}
.when-sub {
  font-size: 18px;
  font-weight: 800;
  letter-spacing: 4px;
  color: #5b6478;
}
.when--W .when-main,
.when--W .when-sub {
  color: #1f7a3a;
}
.when--L .when-main,
.when--L .when-sub {
  color: #c0392b;
}
.when--live .when-main,
.when--live .when-sub {
  color: #d62828;
}

.age {
  flex-shrink: 0;
  min-width: 92px;
  box-sizing: border-box;
  text-align: center;
  font-family: Anton, sans-serif;
  font-size: 30px;
  line-height: 1.3;
  padding: 2px 12px;
  border: 3px solid #1d47b8;
  border-radius: 10px;
  color: #1d47b8;
}
.fx--tight .age {
  font-size: 24px;
  min-width: 78px;
}

.opp-crest {
  width: 70px;
  height: 70px;
  flex-shrink: 0;
  background-size: contain;
  background-position: center;
  background-repeat: no-repeat;
}
.fx--tight .opp-crest {
  width: 52px;
  height: 52px;
}
.opp-initials {
  border-radius: 50%;
  background: #e4dccb;
  color: #0f1b33;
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
  font-size: 40px;
  line-height: 1.1;
  color: #0f1b33;
  overflow-wrap: anywhere;
}
.fx--roomy .opp-name {
  font-size: 46px;
}
.fx--roomy .opp-crest {
  width: 84px;
  height: 84px;
}
.fx--roomy .sub {
  font-size: 23px;
}
.fx--compact .opp-name {
  font-size: 36px;
}
.fx--tight .opp-name {
  font-size: 30px;
}
.v {
  color: #1d47b8;
  text-transform: lowercase;
}
.sub {
  font-size: 21px;
  font-weight: 600;
  line-height: 1.3;
  color: #5b6478;
}
.fx--tight .sub {
  font-size: 18px;
}
.next-tag {
  flex-shrink: 0;
  font-family: Anton, sans-serif;
  font-size: 26px;
  line-height: 1.3;
  padding: 2px 14px;
  border-radius: 8px;
  background: #f08a2b;
  color: #ffffff;
  letter-spacing: 2px;
}
.more {
  padding: 14px 20px 0;
  font-size: 24px;
  font-weight: 800;
  letter-spacing: 1px;
  color: #1d47b8;
}

/* ── footer ───────────────────────────────────────────────── */
.foot {
  flex-shrink: 0;
  height: 110px;
  margin: 0 36px;
  padding: 0 20px;
  border-top: 6px solid #0f1b33;
  display: flex;
  align-items: center;
  justify-content: space-between;
}
.foot-url {
  font-size: 52px;
  line-height: 1.1;
  color: #0f1b33;
}
.mt-logo {
  height: 72px;
  width: 116px;
  background-size: contain;
  background-position: center;
  background-repeat: no-repeat;
}
</style>
