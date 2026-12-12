<template>
  <!--
    Team's Path (SB-1918): one team's road through a knockout tournament —
    its group, then each bracket round to the final, with a banner saying
    where the run stands. Same navy, white and red as the Tournament Round
    card. `format` picks the 4:5 post (1080×1350) or the 9:16 Story.
    Crests are CSS background-images, not <img> (html2canvas, see IgFestPost).
  -->
  <div
    ref="root"
    class="ig-share-card tp"
    :class="[`tp--${format}`, `tp--${path.outcome}`]"
    data-testid="ig-share-card"
    data-template="team-path"
    :data-outcome="path.outcome"
    :data-format="format"
  >
    <div class="abs top-shade" aria-hidden="true"></div>
    <div class="abs edge" aria-hidden="true"></div>

    <div class="abs content">
      <div class="header">
        <div class="header-text">
          <div v-if="path.tournamentName" class="tournament">
            {{ path.tournamentName }}
          </div>
          <div v-if="path.bracket" class="bracket" data-testid="tp-bracket">
            {{ path.bracket }}
          </div>
        </div>
        <div v-if="path.ageGroup" class="anton age">{{ path.ageGroup }}</div>
      </div>

      <div v-if="isChampion && format === 'story'" class="trophy-hero">
        <svg
          class="trophy-big"
          width="190"
          height="190"
          viewBox="0 0 24 24"
          fill="none"
          stroke="#facc15"
          stroke-width="1.6"
          stroke-linecap="round"
          stroke-linejoin="round"
          aria-hidden="true"
        >
          <path d="M8 21h8M12 17v4M7 4h10v5a5 5 0 0 1-10 0V4z" />
          <path d="M7 6H4v2a3 3 0 0 0 3 3M17 6h3v2a3 3 0 0 1-3 3" />
        </svg>
        <div class="anton champions-big">CHAMPIONS</div>
      </div>

      <div class="team">
        <div
          v-if="path.teamLogoUrl"
          class="crest"
          :style="{ backgroundImage: `url(${path.teamLogoUrl})` }"
        ></div>
        <div v-else class="crest crest-initials">
          {{ path.teamInitials }}
        </div>
        <div class="team-text">
          <div class="eyebrow" data-testid="tp-eyebrow">{{ path.eyebrow }}</div>
          <div
            class="anton team-name"
            data-testid="tp-team-name"
            :style="{ fontSize: nameSize(path.teamName, nameBase) }"
          >
            {{ path.teamName }}
          </div>
        </div>
      </div>

      <div v-if="path.group" class="group" data-testid="tp-group">
        <div class="group-head">
          <div class="anton group-name">{{ path.group.name }}</div>
          <div class="group-record">GROUP STAGE · {{ path.group.record }}</div>
        </div>
        <div class="group-games">
          <div
            v-for="g in path.group.games"
            :key="g.id"
            class="game"
            data-testid="tp-group-game"
          >
            <div
              class="anton chip"
              :class="g.result ? `chip--${g.result.letter}` : 'chip--tbd'"
            >
              {{ g.result ? `${g.result.letter} ${g.result.score}` : 'TBD' }}
            </div>
            <div class="game-opp">{{ g.vs }} {{ g.opponent.initials }}</div>
          </div>
        </div>
      </div>

      <div v-if="path.rungs.length" class="ladder" data-testid="tp-ladder">
        <div
          v-for="(r, i) in path.rungs"
          :key="r.key"
          class="rung"
          :class="`rung--${r.state}`"
          data-testid="tp-rung"
          :data-state="r.state"
        >
          <div class="anton rung-label">{{ r.label }}</div>
          <div class="rail">
            <div
              class="rail-line"
              :class="{
                'rail-line--off': i === 0,
                'rail-line--lit': i > 0 && reached(r),
              }"
            ></div>
            <div class="node">
              <svg
                v-if="r.state === 'won'"
                width="22"
                height="22"
                viewBox="0 0 24 24"
                fill="none"
                stroke="#ffffff"
                stroke-width="4"
                stroke-linecap="round"
                stroke-linejoin="round"
                aria-hidden="true"
              >
                <path d="M5 12l5 5 9-10" />
              </svg>
              <svg
                v-else-if="r.state === 'lost'"
                width="20"
                height="20"
                viewBox="0 0 24 24"
                fill="none"
                stroke="#0a1224"
                stroke-width="4"
                stroke-linecap="round"
                aria-hidden="true"
              >
                <path d="M6 6l12 12M18 6L6 18" />
              </svg>
            </div>
            <div
              class="rail-line"
              :class="{
                'rail-line--off': i === path.rungs.length - 1,
                'rail-line--lit':
                  r.state === 'won' && reached(path.rungs[i + 1]),
              }"
            ></div>
          </div>
          <div class="rung-card">
            <template v-if="r.opponent">
              <div
                v-if="r.opponent.logoUrl"
                class="opp-crest"
                :style="{ backgroundImage: `url(${r.opponent.logoUrl})` }"
              ></div>
              <div v-else class="opp-crest opp-initials">
                {{ r.opponent.initials }}
              </div>
              <div class="rung-text">
                <div class="anton opp-name">{{ r.opponent.name }}</div>
                <div class="rung-sub">{{ subLine(r) }}</div>
              </div>
              <div
                class="anton chip"
                :class="chipClass(r)"
                data-testid="tp-chip"
              >
                {{ chipText(r) }}
              </div>
            </template>
          </div>
        </div>
      </div>

      <!-- The champions Story already says so in its hero. -->
      <div
        v-if="!(isChampion && format === 'story')"
        class="banner"
        data-testid="tp-banner"
      >
        <svg
          v-if="isChampion && format === 'post'"
          width="54"
          height="54"
          viewBox="0 0 24 24"
          fill="none"
          stroke="#0a1224"
          stroke-width="2"
          stroke-linecap="round"
          stroke-linejoin="round"
          aria-hidden="true"
        >
          <path d="M8 21h8M12 17v4M7 4h10v5a5 5 0 0 1-10 0V4z" />
          <path d="M7 6H4v2a3 3 0 0 0 3 3M17 6h3v2a3 3 0 0 1-3 3" />
        </svg>
        <span class="anton">{{ path.banner }}</span>
      </div>
    </div>

    <div class="abs footer">
      <div>
        <div v-if="format === 'story'" class="footer-eyebrow">
          FOLLOW EVERY RESULT
        </div>
        <div class="anton footer-url">MISSINGTABLE.COM</div>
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
import mtLogo from '@/assets/ig/mt-logo-clear.png';

const REACHED_STATES = new Set(['won', 'lost', 'live', 'next', 'upcoming']);

export default {
  name: 'IgTeamPath',
  props: {
    /**
     * Built by the share modal: utils/teamPath's teamPath() plus
     * { teamName, teamLogoUrl, teamInitials, ageGroup, tournamentName }.
     */
    path: { type: Object, required: true },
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
    const isChampion = computed(() => props.path.outcome === 'champion');
    const nameBase = computed(() => (props.format === 'story' ? 84 : 76));
    // Long club names wrap to two lines before they shrink much.
    const nameSize = (name, base) => {
      const len = String(name || '').length;
      if (len <= 16) return `${base}px`;
      if (len <= 24) return `${Math.round(base * 0.82)}px`;
      return `${Math.round(base * 0.72)}px`;
    };

    const reached = r => !!r && REACHED_STATES.has(r.state);

    const subLine = r => {
      const when = [r.day, r.date].filter(Boolean).join(' ');
      const parts = [];
      if (r.state === 'won' || r.state === 'lost') {
        parts.push(when || 'Final');
        if (r.result?.pens) {
          parts.push(
            `${r.state === 'won' ? 'won' : 'lost'} ${r.result.pens.replace(/ (pens|PK)$/, '')} on pens`
          );
        }
      } else if (r.state === 'live') {
        parts.push('Live now');
      } else {
        if (when) parts.push(when);
        if (r.time) parts.push(r.time);
        if (r.field) parts.push(r.field);
      }
      return parts.join(' · ');
    };

    const chipText = r => {
      if (r.state === 'won' || r.state === 'lost')
        return `${r.result.letter} ${r.result.score}`;
      if (r.state === 'live') return `LIVE ${r.result.score}`;
      if (r.state === 'next') return 'NEXT';
      return r.time || 'TBD';
    };
    const chipClass = r => {
      if (r.state === 'won' || r.state === 'lost')
        return `chip--${r.result.letter}`;
      if (r.state === 'live') return 'chip--live';
      if (r.state === 'next') return 'chip--next';
      return 'chip--tbd';
    };

    return {
      root,
      isChampion,
      nameBase,
      reached,
      subLine,
      chipText,
      chipClass,
      nameSize,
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
  background: #0a1224;
  font-family: Inter, sans-serif;
  color: #ffffff;
  isolation: isolate;
}
.tp--post {
  height: 1350px;
}
.tp--story {
  height: 1920px;
}
.abs {
  position: absolute;
}
.anton {
  font-family: Anton, sans-serif;
  font-weight: 400;
}

.top-shade {
  left: 0;
  top: 0;
  width: 1080px;
  height: 440px;
  background: #0f1a33;
}
.tp--story .top-shade {
  height: 860px;
}
.edge {
  left: 0;
  top: 0;
  bottom: 0;
  width: 14px;
  background: #dc2626;
}

.content {
  left: 0;
  right: 0;
  top: 0;
  bottom: 110px;
  display: flex;
  flex-direction: column;
  padding: 52px 64px 34px 70px;
  box-sizing: border-box;
}
.tp--story .content {
  bottom: 150px;
  padding: 72px 72px 44px 80px;
}

/* ── header ───────────────────────────────────────────────── */
.header {
  display: flex;
  justify-content: space-between;
  align-items: flex-start;
  gap: 24px;
}
.header-text {
  display: flex;
  flex-direction: column;
  gap: 8px;
  min-width: 0;
}
.tournament {
  font-size: 24px;
  font-weight: 800;
  letter-spacing: 5px;
  text-transform: uppercase;
  color: #cbd5e1;
}
.bracket {
  font-size: 22px;
  font-weight: 800;
  letter-spacing: 5px;
  text-transform: uppercase;
  color: #f87171;
}
.tp--story .tournament {
  font-size: 28px;
}
.tp--story .bracket {
  font-size: 26px;
}
.age {
  flex-shrink: 0;
  font-size: 44px;
  line-height: 1.25;
  padding: 2px 22px;
  border-radius: 12px;
  background: #dc2626;
}
.tp--story .age {
  font-size: 52px;
}

/* ── champions hero (Story) ───────────────────────────────── */
.trophy-hero {
  display: flex;
  flex-direction: column;
  align-items: center;
  gap: 12px;
  margin-top: 50px;
}
.champions-big {
  font-size: 200px;
  line-height: 1.05;
  color: #facc15;
}

/* ── team ─────────────────────────────────────────────────── */
.team {
  display: flex;
  align-items: center;
  gap: 30px;
  margin-top: 34px;
}
.tp--story .team {
  margin-top: 50px;
}
.crest {
  width: 150px;
  height: 150px;
  flex-shrink: 0;
  background-size: contain;
  background-position: center;
  background-repeat: no-repeat;
  filter: drop-shadow(0 8px 18px rgba(0, 0, 0, 0.5));
}
.tp--story .crest {
  width: 180px;
  height: 180px;
}
.crest-initials {
  border-radius: 50%;
  background: #ffffff;
  color: #0a1224;
  display: flex;
  align-items: center;
  justify-content: center;
  font-family: Anton, sans-serif;
  font-size: 56px;
}
.team-text {
  display: flex;
  flex-direction: column;
  gap: 6px;
  min-width: 0;
}
.eyebrow {
  font-size: 22px;
  font-weight: 900;
  letter-spacing: 6px;
  color: #f87171;
}
.tp--alive .eyebrow {
  color: #4ade80;
}
.tp--champion .eyebrow,
.tp--runner_up .eyebrow,
.tp--third .eyebrow {
  color: #facc15;
}
.team-name {
  line-height: 1.1;
  text-transform: uppercase;
  overflow-wrap: anywhere;
}

/* ── group block ──────────────────────────────────────────── */
.group {
  margin-top: 32px;
  padding: 16px 24px;
  border-radius: 18px;
  background: #16223f;
  display: flex;
  align-items: center;
  gap: 24px;
}
.group-head {
  display: flex;
  flex-direction: column;
  flex-shrink: 0;
}
.group-name {
  font-size: 40px;
  line-height: 1.2;
}
.group-record {
  font-size: 17px;
  font-weight: 800;
  letter-spacing: 3px;
  color: #94a3b8;
}
.group-games {
  display: flex;
  gap: 12px;
  flex-grow: 1;
  justify-content: flex-end;
  flex-wrap: wrap;
}
.game {
  display: flex;
  flex-direction: column;
  align-items: center;
  gap: 4px;
  min-width: 112px;
  padding: 8px 10px;
  border-radius: 12px;
  background: #0a1224;
}
.game .chip {
  font-size: 28px;
  min-width: 0;
}
.game-opp {
  font-size: 16px;
  font-weight: 800;
  letter-spacing: 2px;
  color: #cbd5e1;
}

/* ── the ladder ───────────────────────────────────────────── */
.ladder {
  flex-grow: 1;
  display: flex;
  flex-direction: column;
  justify-content: center;
  padding: 14px 0;
}
.rung {
  display: flex;
  align-items: stretch;
  gap: 24px;
  height: 122px;
}
.tp--story .rung {
  height: 140px;
}
.rung-label {
  width: 140px;
  flex-shrink: 0;
  display: flex;
  align-items: center;
  font-size: 42px;
  line-height: 1.2;
}
.rail {
  width: 44px;
  flex-shrink: 0;
  display: flex;
  flex-direction: column;
  align-items: center;
}
.rail-line {
  width: 6px;
  flex-grow: 1;
  background: #1e2b48;
}
.rail-line--lit {
  background: #dc2626;
}
.rail-line--off {
  background: transparent;
}
.node {
  width: 40px;
  height: 40px;
  flex-shrink: 0;
  box-sizing: border-box;
  border-radius: 50%;
  display: flex;
  align-items: center;
  justify-content: center;
  border: 4px dashed #334155;
}
.rung--won .node {
  background: #dc2626;
  border: none;
}
.rung--lost .node {
  background: #ffffff;
  border: none;
}
.rung--next .node,
.rung--live .node {
  background: #0a1224;
  border: 6px solid #facc15;
}
.rung--upcoming .node {
  border: 4px solid #94a3b8;
}
.rung-card {
  flex-grow: 1;
  min-width: 0;
  display: flex;
  align-items: center;
  gap: 18px;
  margin: 9px 0;
  padding: 0 22px;
  border-radius: 16px;
  background: #16223f;
  border: 3px solid transparent;
}
.rung--next .rung-card,
.rung--live .rung-card {
  background: rgba(250, 204, 21, 0.12);
  border-color: #facc15;
}
.rung--future .rung-card,
.rung--dead .rung-card {
  background: transparent;
  border: 3px dashed #1e2b48;
}
.rung--future .rung-label,
.rung--dead .rung-label {
  color: #475569;
}
.opp-crest {
  width: 66px;
  height: 66px;
  flex-shrink: 0;
  background-size: contain;
  background-position: center;
  background-repeat: no-repeat;
}
.opp-initials {
  border-radius: 50%;
  background: #e2e8f0;
  color: #0a1224;
  display: flex;
  align-items: center;
  justify-content: center;
  font-family: Anton, sans-serif;
  font-size: 24px;
}
.rung-text {
  flex-grow: 1;
  min-width: 0;
  display: flex;
  flex-direction: column;
  gap: 2px;
}
.opp-name {
  font-size: 34px;
  line-height: 1.2;
  text-transform: uppercase;
  overflow-wrap: anywhere;
}
.tp--story .opp-name {
  font-size: 38px;
}
.rung-sub {
  font-size: 19px;
  font-weight: 700;
  line-height: 1.3;
  color: #94a3b8;
}

/* ── chips ────────────────────────────────────────────────── */
.chip {
  flex-shrink: 0;
  min-width: 120px;
  box-sizing: border-box;
  text-align: center;
  font-size: 30px;
  line-height: 1.25;
  padding: 2px 14px;
  border-radius: 10px;
  white-space: nowrap;
}
.chip--W {
  background: #15803d;
}
.chip--D {
  background: #475569;
}
.chip--L {
  background: #dc2626;
}
.chip--live {
  background: #ffffff;
  color: #dc2626;
}
.chip--next {
  background: #facc15;
  color: #0a1224;
}
.chip--tbd {
  border: 3px solid #334155;
}

/* ── banner ───────────────────────────────────────────────── */
.banner {
  margin-top: auto;
  padding: 14px 26px;
  border-radius: 16px;
  display: flex;
  align-items: center;
  justify-content: center;
  gap: 18px;
  font-size: 48px;
  line-height: 1.25;
  background: #1e293b;
  text-align: center;
}
.tp--alive .banner {
  background: #dc2626;
}
.tp--champion .banner,
.tp--runner_up .banner,
.tp--third .banner {
  background: #facc15;
  color: #0a1224;
}

/* ── footer ───────────────────────────────────────────────── */
.footer {
  left: 0;
  right: 0;
  bottom: 0;
  height: 110px;
  background: #ffffff;
  color: #0a1224;
  display: flex;
  align-items: center;
  justify-content: space-between;
  padding: 0 64px 0 70px;
  box-sizing: border-box;
}
.tp--story .footer {
  height: 150px;
  padding: 0 72px 0 80px;
}
.footer-eyebrow {
  font-size: 20px;
  font-weight: 800;
  letter-spacing: 5px;
  color: #dc2626;
}
.footer-url {
  font-size: 56px;
  line-height: 1.1;
}
.tp--story .footer-url {
  font-size: 64px;
}
.mt-logo {
  height: 74px;
  width: 120px;
  background-size: contain;
  background-position: center;
  background-repeat: no-repeat;
}
.tp--story .mt-logo {
  height: 90px;
  width: 140px;
}
</style>
