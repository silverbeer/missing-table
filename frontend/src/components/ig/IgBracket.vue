<template>
  <!--
    Bracket card (SB-2088): one knockout bracket of a tournament, its rounds
    stacked Round of 16 → Final, two matches a row in bracket order. Fest
    dusk colours, like the Team Schedule card. `format` picks the 4:5 post
    (1080×1350) or the 9:16 Story (1080×1920).
    Crests are CSS background-images, not <img> (html2canvas, see IgFestPost).
  -->
  <div
    ref="root"
    class="ig-share-card bk"
    :class="`bk--${format}`"
    data-testid="ig-share-card"
    data-template="bracket"
    :data-format="format"
    :data-phase="card.phase"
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

    <div class="head">
      <div class="top-row">
        <div
          v-if="isFest"
          class="lockup"
          role="img"
          aria-label="MLS NEXT Fest"
          :style="{ backgroundImage: `url(${festLockup})` }"
        ></div>
        <div v-else class="anton wordmark" data-testid="bk-tournament">
          {{ card.tournamentName }}
        </div>
        <div v-if="card.ageGroup" class="anton age-pill">
          {{ card.ageGroup }}
        </div>
      </div>
      <div v-if="card.eyebrow" class="eyebrow" data-testid="bk-eyebrow">
        {{ card.eyebrow }}
      </div>
      <div class="anton title" data-testid="bk-title">{{ card.title }}</div>
      <div
        v-if="card.champion && format === 'story'"
        class="champion"
        data-testid="bk-champion"
      >
        <span class="champion-label">CHAMPIONS</span>
        {{ card.champion }}
      </div>
    </div>

    <div class="rounds">
      <div
        v-for="round in card.rounds"
        :key="round.key"
        class="round"
        data-testid="bk-round"
        :data-round="round.key"
      >
        <div class="round-head">
          <div class="round-label">
            {{ round.label
            }}<template v-if="round.date"> · {{ round.date }}</template>
          </div>
          <div class="rule"></div>
        </div>
        <div class="grid">
          <template v-for="(cell, i) in round.cells" :key="i">
            <div
              v-if="cell"
              class="cell"
              :class="{ 'cell--final': round.key === 'final' }"
              data-testid="bk-cell"
              :data-status="cell.status"
            >
              <div
                v-for="(side, s) in [cell.home, cell.away]"
                :key="s"
                class="side"
                :class="{
                  'side--won': side.winner,
                  'side--lost': cell.status === 'final' && !side.winner,
                }"
              >
                <div
                  v-if="side.logoUrl"
                  class="crest"
                  :style="{ backgroundImage: `url(${side.logoUrl})` }"
                ></div>
                <div v-else class="anton crest crest-initials">
                  {{ initials(side.name) }}
                </div>
                <div class="team name" :style="{ fontSize: nameSize(side) }">
                  {{ side.name }}
                </div>
                <div
                  v-if="side.score"
                  class="anton score"
                  data-testid="bk-score"
                >
                  {{ side.score }}
                </div>
                <!-- A round played over several days: the date sits where
                     the score will go, so the box keeps its height. -->
                <div
                  v-else-if="s === 0 && !round.date && cell.date"
                  class="cell-date"
                  data-testid="bk-cell-date"
                >
                  {{ cell.date }}
                </div>
              </div>
            </div>
            <div
              v-else
              class="cell cell--tbd anton"
              :class="{ 'cell--final': round.key === 'final' }"
              data-testid="bk-tbd"
            >
              TBD
            </div>
          </template>
        </div>
      </div>
    </div>

    <div class="gold-bar">
      <div>
        <div v-if="format === 'story'" class="gold-eyebrow">
          FOLLOW THE BRACKET LIVE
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
import festLockup from '@/assets/ig/mls-next-fest-reversed.png';
import mtLogo from '@/assets/ig/mt-logo-clear.png';

const SKIP = /^(fc|sc|cf|ac|the)$/i;

export default {
  name: 'IgBracket',
  props: {
    // bracketCard(...) from utils/bracketLayout.
    card: { type: Object, required: true },
    format: {
      type: String,
      default: 'story',
      validator: v => ['post', 'story'].includes(v),
    },
  },
  setup(props) {
    const root = ref(null);
    const isFest = computed(() =>
      /mls next fest/i.test(String(props.card.tournamentName || ''))
    );
    const base = computed(() => (props.format === 'story' ? 32 : 25));
    // Long names shrink rather than lose their end; a row without a score
    // has more room.
    const nameSize = side => {
      const len = String(side.name || '').length;
      const f = len <= 16 ? 1 : len <= 24 ? 0.86 : 0.74;
      return `${Math.round(base.value * f)}px`;
    };
    const initials = name =>
      String(name || '')
        .split(/\s+/)
        .filter(w => w && !SKIP.test(w))
        .slice(0, 2)
        .map(w => w[0])
        .join('')
        .toUpperCase();
    return { root, isFest, nameSize, initials, festLockup, mtLogo };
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
  display: flex;
  flex-direction: column;
}
.bk--post {
  height: 1350px;
}
.bk--story {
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

.bands {
  left: 0;
  top: 0;
  width: 1080px;
  height: 240px;
  display: flex;
  flex-direction: column;
}
.bk--story .bands {
  height: 360px;
}
.sun {
  right: -70px;
  top: 30px;
  width: 200px;
  height: 200px;
  border-radius: 50%;
  background: #f6b637;
  opacity: 0.9;
}
.bk--story .sun {
  top: 50px;
  width: 300px;
  height: 300px;
}

/* ── header ───────────────────────────────────────────────── */
.head {
  position: relative;
  padding: 48px 48px 0;
  display: flex;
  flex-direction: column;
  gap: 6px;
}
.bk--story .head {
  padding: 56px 56px 0;
}
.top-row {
  display: flex;
  justify-content: space-between;
  align-items: center;
  margin-bottom: 14px;
}
.bk--story .top-row {
  margin-bottom: 24px;
}
.lockup {
  height: 84px;
  width: 193px;
  background-size: contain;
  background-position: left center;
  background-repeat: no-repeat;
  filter: drop-shadow(0 2px 6px rgba(0, 0, 0, 0.45));
}
.bk--story .lockup {
  height: 104px;
  width: 239px;
}
.wordmark {
  font-size: 42px;
  line-height: 1.1;
  color: #fff6e6;
  max-width: 760px;
}
.age-pill {
  font-size: 42px;
  line-height: 1.25;
  padding: 4px 26px;
  border-radius: 14px;
  background: #f6b637;
  color: #1c1226;
}
.bk--story .age-pill {
  font-size: 52px;
}
.eyebrow {
  font-weight: 800;
  font-size: 24px;
  letter-spacing: 7px;
  text-transform: uppercase;
  color: #f6b637;
}
.bk--story .eyebrow {
  font-size: 30px;
}
.title {
  font-size: 76px;
  line-height: 1;
  text-transform: uppercase;
  color: #fff6e6;
  text-shadow: 0 6px 24px rgba(0, 0, 0, 0.45);
}
.bk--story .title {
  font-size: 112px;
}
.champion {
  align-self: flex-start;
  margin-top: 10px;
  padding: 6px 18px;
  border-radius: 12px;
  background: rgba(20, 12, 30, 0.82);
  font-family: 'Barlow Condensed', sans-serif;
  font-style: italic;
  font-weight: 900;
  font-size: 30px;
  text-transform: uppercase;
  color: #fff6e6;
}
.champion-label {
  font-family: Inter, sans-serif;
  font-style: normal;
  font-weight: 800;
  font-size: 20px;
  letter-spacing: 5px;
  color: #f6b637;
  margin-right: 10px;
}

/* ── rounds ───────────────────────────────────────────────── */
.rounds {
  position: relative;
  flex: 1;
  min-height: 0;
  padding: 16px 48px 0;
  display: flex;
  flex-direction: column;
  gap: 12px;
}
.bk--story .rounds {
  padding: 28px 56px 0;
  gap: 18px;
}
.round {
  display: flex;
  flex-direction: column;
  gap: 8px;
}
.bk--story .round {
  gap: 14px;
}
.round-head {
  display: flex;
  align-items: center;
  gap: 16px;
}
.round-label {
  font-weight: 800;
  font-size: 20px;
  letter-spacing: 5px;
  text-transform: uppercase;
  color: #f6b637;
  white-space: nowrap;
}
.bk--story .round-label {
  font-size: 24px;
}
.rule {
  flex: 1;
  height: 2px;
  background: #3d2a4f;
}
.grid {
  display: grid;
  grid-template-columns: repeat(2, minmax(0, 1fr));
  gap: 8px 16px;
}
.bk--story .grid {
  gap: 14px 20px;
}
.cell {
  box-sizing: border-box;
  padding: 7px 16px;
  border-radius: 16px;
  background: #2e1b3d;
  border: 3px solid #3d2a4f;
  display: flex;
  flex-direction: column;
  gap: 2px;
  min-width: 0;
}
.bk--story .cell {
  padding: 9px 18px;
  gap: 6px;
}
.cell--final {
  grid-column: 1 / -1;
  justify-self: center;
  width: 50%;
  border-color: #f6b637;
}
.cell--tbd {
  background: transparent;
  border: 3px dashed #4a3560;
  align-items: center;
  justify-content: center;
  min-height: 86px;
  font-size: 29px;
  letter-spacing: 2px;
  color: #7d6a8c;
}
.bk--story .cell--tbd {
  min-height: 122px;
  font-size: 38px;
}
.side {
  height: 32px;
  display: flex;
  align-items: center;
  gap: 12px;
  color: #fff6e6;
}
.bk--story .side {
  height: 46px;
}
.side--lost {
  color: #9c8aa8;
}
.crest {
  flex: none;
  width: 28px;
  height: 28px;
  background-size: contain;
  background-position: center;
  background-repeat: no-repeat;
}
.bk--story .crest {
  width: 38px;
  height: 38px;
}
.crest-initials {
  border-radius: 50%;
  background: #e9d6b5;
  color: #1c1226;
  font-size: 12px;
  display: flex;
  align-items: center;
  justify-content: center;
}
.bk--story .crest-initials {
  font-size: 16px;
}
.name {
  flex: 1;
  min-width: 0;
  line-height: 1.1;
  white-space: nowrap;
  overflow: hidden;
  text-overflow: ellipsis;
}
.score {
  flex: none;
  min-width: 34px;
  text-align: right;
  font-size: 29px;
  line-height: 1;
}
.bk--story .score {
  font-size: 38px;
}
.side--won .score {
  color: #f6b637;
}
.cell-date {
  flex: none;
  font-weight: 700;
  font-size: 16px;
  letter-spacing: 3px;
  text-transform: uppercase;
  color: #c9b6d6;
}

/* ── footer ───────────────────────────────────────────────── */
.gold-bar {
  position: relative;
  flex: none;
  height: 110px;
  background: #f6b637;
  color: #1c1226;
  display: flex;
  align-items: center;
  justify-content: space-between;
  padding: 0 48px;
  box-sizing: border-box;
}
.bk--story .gold-bar {
  height: 150px;
  padding: 0 56px;
}
.gold-eyebrow {
  font-size: 20px;
  font-weight: 800;
  letter-spacing: 5px;
}
.gold-url {
  font-size: 54px;
  line-height: 1.1;
}
.bk--story .gold-url {
  font-size: 64px;
}
.mt-logo {
  height: 76px;
  width: 120px;
  background-size: contain;
  background-position: center;
  background-repeat: no-repeat;
}
.bk--story .mt-logo {
  height: 90px;
  width: 140px;
}
</style>
