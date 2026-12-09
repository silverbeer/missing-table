<template>
  <!--
    A conference's Fest day Story (SB-2102): one age group, stage and
    conference on one day, every match in kickoff order. Schedule (preview)
    before play, results (result) after. 9:16, 1080×1920, in the Fest cards'
    dusk palette; the conference's own teams lit. Images are CSS
    backgrounds, not <img> (SB-2015). A match with no score shows its
    kickoff, never 0-0.
  -->
  <div
    class="ig-share-card fc"
    data-testid="ig-share-card"
    data-template="fest-conference-day-story"
    :data-mode="card.mode"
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
        <div class="eyebrow" data-testid="fcd-eyebrow">
          {{ card.eyebrow
          }}<template v-if="card.day"> · {{ card.day }}</template>
        </div>
        <div class="anton title" data-testid="fcd-conference">
          {{ card.conference }}
        </div>
        <div v-if="card.title" class="team sub" data-testid="fcd-title">
          {{ card.title }}
        </div>
      </div>

      <div class="list">
        <div
          v-for="row in card.rows"
          :key="row.id"
          class="match"
          data-testid="fcd-row"
          :data-status="row.status"
        >
          <span class="time">{{
            row.status === 'live' ? 'LIVE' : row.time
          }}</span>
          <span class="side home" :class="{ ours: row.home.ours }">
            <span class="name team">{{ row.home.name }}</span>
            <span
              class="crest"
              :style="
                row.home.logoUrl
                  ? { backgroundImage: `url(${row.home.logoUrl})` }
                  : null
              "
              >{{ row.home.logoUrl ? '' : row.home.initials }}</span
            >
          </span>
          <span class="mid" data-testid="fcd-score">
            <template v-if="row.score">
              <span class="anton score">{{ row.score }}</span>
              <span v-if="row.pens" class="pens">{{ row.pens }}</span>
            </template>
            <span v-else class="vs">VS</span>
          </span>
          <span class="side away" :class="{ ours: row.away.ours }">
            <span
              class="crest"
              :style="
                row.away.logoUrl
                  ? { backgroundImage: `url(${row.away.logoUrl})` }
                  : null
              "
              >{{ row.away.logoUrl ? '' : row.away.initials }}</span
            >
            <span class="name team">{{ row.away.name }}</span>
          </span>
        </div>
        <div v-if="card.more" class="more" data-testid="fcd-more">
          +{{ card.more }} more at missingtable.com
        </div>
      </div>

      <div v-if="card.coverageText" class="coverage" data-testid="fcd-coverage">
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
  // conferenceDayCard(...) from utils/festConferenceDay.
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
.title {
  font-size: 96px;
}
.sub {
  font-size: 46px;
  color: #fff6e6;
}
.hero {
  margin: 50px 0 40px;
}
.list {
  display: flex;
  flex-direction: column;
  gap: 8px;
  background: rgba(28, 18, 38, 0.86);
  border-radius: 24px;
  padding: 18px 20px;
}
.match {
  display: flex;
  align-items: center;
  gap: 10px;
  height: 92px;
  font-variant-numeric: tabular-nums;
}
.time {
  width: 128px;
  flex: none;
  font-size: 26px;
  font-weight: 800;
  color: #f6b637;
}
.side {
  flex: 1;
  min-width: 0;
  display: flex;
  align-items: center;
  gap: 12px;
  padding: 6px 10px;
  border-radius: 14px;
}
.side.home {
  justify-content: flex-end;
  text-align: right;
}
.side.ours {
  background: #f6b637;
  color: #1c1226;
}
.name {
  min-width: 0;
  white-space: nowrap;
  overflow: hidden;
  text-overflow: ellipsis;
  font-size: 32px;
}
.crest {
  flex: none;
  width: 52px;
  height: 52px;
  border-radius: 50%;
  background-color: rgba(255, 246, 230, 0.12);
  background-size: contain;
  background-position: center;
  background-repeat: no-repeat;
  display: flex;
  align-items: center;
  justify-content: center;
  font-size: 18px;
  font-weight: 800;
}
.mid {
  width: 132px;
  flex: none;
  display: flex;
  flex-direction: column;
  align-items: center;
}
.score {
  font-size: 44px;
  color: #fff6e6;
}
.pens {
  font-size: 18px;
  color: #b9a7c9;
}
.vs {
  font-size: 26px;
  font-weight: 800;
  letter-spacing: 3px;
  color: #b9a7c9;
}
.more {
  text-align: center;
  font-size: 26px;
  font-weight: 700;
  color: #b9a7c9;
  padding-top: 6px;
}
.coverage {
  margin-top: 24px;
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
