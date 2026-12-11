<template>
  <!--
    Fest conference table Story (SB-2019): one league's conferences at an age
    group, ranked against each other (SB-1971) by points per match, which the
    last column shows (SB-2112), the team's own conference lit. 9:16, 1080×1920, in the Fest cards' dusk palette (IgFestSchedule).
    Images are CSS backgrounds, not <img> (SB-2015).
  -->
  <div
    class="ig-share-card fc"
    data-testid="ig-share-card"
    data-template="fest-conference-story"
  >
    <div class="abs bands" aria-hidden="true">
      <div style="background: #24163f; flex: 25"></div>
      <div style="background: #3d1f57; flex: 9"></div>
      <div style="background: #6e2a6a; flex: 7"></div>
      <div style="background: #a8386a; flex: 5.5"></div>
      <div style="background: #dd5236; flex: 5"></div>
      <div style="background: #f08a2b; flex: 4.5"></div>
    </div>
    <div class="abs ground" aria-hidden="true"></div>

    <div class="abs content">
      <div class="top-row">
        <div
          class="lockup"
          role="img"
          aria-label="MLS NEXT Fest"
          :style="{ backgroundImage: `url(${festLockup})` }"
        ></div>
      </div>

      <div class="hero">
        <div class="eyebrow">Conference table</div>
        <div v-if="card.asOf" class="as-of" data-testid="fc-as-of">
          {{ card.asOf }}
        </div>
        <div class="anton title" data-testid="fc-title">{{ card.title }}</div>
        <div v-if="card.oursName" class="team ours-line" data-testid="fc-ours">
          {{ card.oursName }}
        </div>
      </div>

      <div class="table">
        <div class="row head">
          <span class="c-rank">#</span>
          <span class="c-name">Conference</span>
          <span class="c-n">MP</span>
          <span class="c-n">W</span>
          <span class="c-n">D</span>
          <span class="c-n">L</span>
          <span class="c-n">GD</span>
          <span class="c-n">PTS</span>
          <span class="c-pts">PPM</span>
        </div>
        <div
          v-for="row in card.rows"
          :key="row.id"
          class="row"
          :class="{ ours: row.ours }"
          data-testid="fc-row"
          :data-ours="row.ours ? 'true' : 'false'"
        >
          <span class="c-rank anton">{{ row.rank }}</span>
          <span class="c-name team">{{ row.name }}</span>
          <span class="c-n">{{ row.mp }}</span>
          <span class="c-n">{{ row.w }}</span>
          <span class="c-n">{{ row.d }}</span>
          <span class="c-n">{{ row.l }}</span>
          <span class="c-n">{{ row.gd }}</span>
          <span class="c-n">{{ row.pts }}</span>
          <span class="c-pts anton" data-testid="fc-ppg">{{ row.ppg }}</span>
        </div>
      </div>

      <div v-if="card.rankedBy" class="ranked-by" data-testid="fc-ranked-by">
        {{ card.rankedBy }}
      </div>
      <div v-if="card.coverageText" class="coverage" data-testid="fc-coverage">
        {{ card.coverageText }}
      </div>
    </div>

    <div class="abs gold-bar">
      <div>
        <div class="gold-eyebrow">TRACK EVERY FEST SCORE</div>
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

<script setup>
import festLockup from '@/assets/ig/mls-next-fest-reversed.png';
import mtLogo from '@/assets/ig/mt-logo-clear.png';

defineProps({
  // conferenceCard(...) from utils/festConferenceCard.
  card: { type: Object, required: true },
});
</script>

<style scoped>
.ig-share-card {
  position: relative;
  width: 1080px;
  height: 1920px;
  overflow: hidden;
  background: #1c1226;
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
}
.bands {
  left: 0;
  top: 0;
  width: 1080px;
  height: 520px;
  display: flex;
  flex-direction: column;
}
.ground {
  left: 0;
  right: 0;
  top: 520px;
  bottom: 0;
  background: #1c1226;
}
.content {
  left: 0;
  right: 0;
  top: 0;
  bottom: 150px;
  display: flex;
  flex-direction: column;
  box-sizing: border-box;
  padding: 64px 64px 40px;
}
.lockup {
  height: 112px;
  width: 257px;
  background-size: contain;
  background-position: left center;
  background-repeat: no-repeat;
  filter: drop-shadow(0 2px 6px rgba(0, 0, 0, 0.45));
}
.hero {
  display: flex;
  flex-direction: column;
  align-items: center;
  gap: 12px;
  margin: 70px 0 60px;
  text-align: center;
}
.eyebrow {
  font-weight: 800;
  font-size: 30px;
  letter-spacing: 8px;
  text-transform: uppercase;
  color: #f6b637;
}
.title {
  font-size: 104px;
  line-height: 1.05;
  color: #fff6e6;
  text-transform: uppercase;
  text-shadow: 0 6px 24px rgba(0, 0, 0, 0.45);
}
.ours-line {
  font-size: 44px;
  color: #fff6e6;
}
.table {
  display: flex;
  flex-direction: column;
  gap: 8px;
  background: rgba(28, 18, 38, 0.86);
  border-radius: 24px;
  padding: 20px 24px;
}
.row {
  display: flex;
  align-items: center;
  gap: 10px;
  height: 72px;
  padding: 0 16px;
  border-radius: 14px;
  font-size: 32px;
  font-variant-numeric: tabular-nums;
}
.row.head {
  height: 48px;
  font-size: 22px;
  font-weight: 800;
  letter-spacing: 3px;
  color: #f6b637;
}
.row.ours {
  background: #f6b637;
  color: #1c1226;
}
.c-rank {
  width: 52px;
  font-size: 36px;
}
.c-name {
  flex: 1;
  min-width: 0;
  white-space: nowrap;
  overflow: hidden;
  text-overflow: ellipsis;
  font-size: 38px;
}
.row.head .c-name {
  font-family: Inter, sans-serif;
  font-style: normal;
  font-size: 22px;
}
.c-n {
  width: 56px;
  text-align: center;
}
.c-pts {
  width: 104px;
  text-align: right;
  font-size: 40px;
}
.row.head .c-pts {
  font-family: Inter, sans-serif;
  font-size: 22px;
}
.as-of {
  font-weight: 800;
  font-size: 34px;
  letter-spacing: 4px;
  text-transform: uppercase;
  color: #fff6e6;
}
.ranked-by {
  margin-top: 24px;
  text-align: center;
  font-size: 26px;
  font-weight: 700;
  color: #f6b637;
}
.coverage {
  margin-top: 12px;
  text-align: center;
  font-size: 24px;
  color: #b9a7c9;
}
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
}
.gold-eyebrow {
  font-size: 20px;
  font-weight: 800;
  letter-spacing: 5px;
}
.gold-url {
  font-size: 64px;
  line-height: 1.1;
}
.mt-logo {
  height: 90px;
  width: 140px;
  background-size: contain;
  background-position: center;
  background-repeat: no-repeat;
}
</style>
