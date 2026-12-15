<template>
  <!--
    Fest Post template (SB-1893). A 1080×1080 Instagram feed post for MLS
    NEXT Fest matches: crests with the score on a result, VS and kickoff on a
    preview. Background is the Mesa Dusk desert sun, or the visitor's photo
    darkened behind the match when they add one.
    Logos and the photo are CSS background-images, not <img>, because
    html2canvas mis-renders object-fit.
  -->
  <div
    ref="root"
    class="ig-share-card ig-fest-post"
    :class="photoSrc ? 'ig-fest-post--photo' : 'ig-fest-post--sun'"
    data-testid="ig-share-card"
    data-template="fest-post"
    :data-mode="mode"
  >
    <template v-if="photoSrc">
      <div
        class="abs photo"
        data-testid="ig-photo"
        :style="{ backgroundImage: `url(${photoSrc})` }"
      ></div>
      <div class="abs photo-shade"></div>
    </template>
    <template v-else>
      <div
        class="abs band"
        style="top: 0; height: 330px; background: #24163f"
      ></div>
      <div
        class="abs band"
        style="top: 330px; height: 120px; background: #3d1f57"
      ></div>
      <div
        class="abs band"
        style="top: 450px; height: 100px; background: #6e2a6a"
      ></div>
      <div
        class="abs band"
        style="top: 550px; height: 80px; background: #a8386a"
      ></div>
      <div
        class="abs band"
        style="top: 630px; height: 70px; background: #dd5236"
      ></div>
      <div
        class="abs band"
        style="top: 700px; height: 80px; background: #f08a2b"
      ></div>
      <div class="abs sun" data-testid="ig-fest-sun"></div>
      <svg
        class="abs"
        width="1080"
        height="340"
        viewBox="0 0 1080 340"
        style="left: 0; top: 740px"
        aria-hidden="true"
      >
        <path
          d="M0 70 L120 70 L150 30 L360 30 L395 80 L560 80 L600 50 L760 50 L790 20 L1000 20 L1040 60 L1080 60 L1080 340 L0 340 Z"
          fill="#6B2747"
        />
        <path
          d="M0 120 L210 120 L250 90 L470 90 L520 135 L1080 135 L1080 340 L0 340 Z"
          fill="#3A1A35"
        />
        <path d="M0 180 L1080 170 L1080 340 L0 340 Z" fill="#1C1226" />
      </svg>
    </template>

    <div class="abs top-row">
      <div
        class="lockup"
        role="img"
        aria-label="MLS NEXT Fest"
        :style="{ backgroundImage: `url(${festLockup})` }"
      ></div>
      <div v-if="ageGroup" class="anton age-pill" data-testid="ig-fest-age">
        {{ ageGroup }}
      </div>
    </div>

    <div class="abs eyebrow headline-eyebrow" data-testid="ig-fest-eyebrow">
      {{ eyebrow }}
    </div>

    <div class="abs matchup">
      <div class="side">
        <div
          v-if="homeLogoUrl"
          class="crest"
          :style="{ backgroundImage: `url(${homeLogoUrl})` }"
        ></div>
        <div v-else class="crest crest-initials">{{ homeInitials }}</div>
        <div
          class="team team-name"
          data-testid="ig-home-name"
          :style="{ fontSize: nameSize(homeTeamName, 60) }"
        >
          {{ homeTeamName }}
        </div>
      </div>
      <div v-if="isResult" class="score-pk">
        <div class="anton score" data-testid="ig-fest-score">
          <span>{{ homeScore }}</span>
          <span class="score-dash">–</span>
          <span>{{ awayScore }}</span>
        </div>
        <div v-if="shootoutLabel" class="anton pk-line" data-testid="ig-pk">
          {{ shootoutLabel }}
        </div>
      </div>
      <div v-else class="anton vs">VS</div>
      <div class="side">
        <div
          v-if="awayLogoUrl"
          class="crest"
          :style="{ backgroundImage: `url(${awayLogoUrl})` }"
        ></div>
        <div v-else class="crest crest-initials">{{ awayInitials }}</div>
        <div
          class="team team-name"
          data-testid="ig-away-name"
          :style="{ fontSize: nameSize(awayTeamName, 60) }"
        >
          {{ awayTeamName }}
        </div>
      </div>
    </div>

    <div class="abs info">
      <div
        v-if="!isResult && dateLine"
        class="anton date-line"
        data-testid="ig-fest-date"
      >
        {{ dateLine }}
      </div>
      <!-- SB-2097: who scored, where it was recorded. -->
      <template v-if="isResult">
        <div
          v-for="line in scorerLines"
          :key="line.side"
          class="scorer-line"
          :data-testid="`ig-fest-scorers-${line.side}`"
        >
          <span class="scorer-team">{{ line.team }}</span> {{ line.text }}
        </div>
        <!-- SB-2130: who took the pens, in order. -->
        <div
          v-for="line in kickLines"
          :key="`pk-${line.side}`"
          class="scorer-line"
          :data-testid="`ig-fest-pk-${line.side}`"
        >
          <span class="scorer-team">{{ line.team }}</span> {{ line.text }}
        </div>
      </template>
      <div v-if="venueLine" class="venue-line" data-testid="ig-fest-venue">
        {{ venueLine }}
      </div>
    </div>

    <div class="abs gold-bar">
      <div class="anton gold-url">MISSINGTABLE.COM</div>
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
import { kickLine, scorerLine } from '@/utils/igGoals';
import { useIgShareData } from '@/composables/useIgShareData';
import { festKickoff, festNameSize, festVenueLine } from '@/utils/festCard';
import festLockup from '@/assets/ig/mls-next-fest-reversed.png';
import mtLogo from '@/assets/ig/mt-logo-clear.png';

export default {
  name: 'IgFestPost',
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
  },
  setup(props) {
    const root = ref(null);
    const { match, mode, events } = toRefs(props);
    const data = useIgShareData(match, mode, events);

    const ageGroup = computed(() => {
      const name = props.match?.age_group_name;
      return name && name !== 'Unknown' ? name : null;
    });

    const eyebrow = computed(() =>
      data.isResult.value ? 'Full-time' : 'Matchday'
    );

    const dateLine = computed(() => {
      const k = festKickoff(props.match);
      const day = [k.day, k.date].filter(Boolean).join(' ');
      return [day, k.time].filter(Boolean).join(' · ');
    });

    const venueLine = computed(() => festVenueLine(props.match));

    // SB-2097: one line per side that has a goal to name.
    const kickLines = computed(() =>
      [
        {
          side: 'home',
          team: data.homeTeamName.value,
          text: kickLine(data.homeKicks.value),
        },
        {
          side: 'away',
          team: data.awayTeamName.value,
          text: kickLine(data.awayKicks.value),
        },
      ].filter(l => l.text)
    );

    const scorerLines = computed(() =>
      [
        {
          side: 'home',
          team: data.homeTeamName.value,
          text: scorerLine(data.homeScorers.value),
        },
        {
          side: 'away',
          team: data.awayTeamName.value,
          text: scorerLine(data.awayScorers.value),
        },
      ].filter(l => l.text)
    );

    return {
      root,
      ...data,
      ageGroup,
      eyebrow,
      dateLine,
      venueLine,
      scorerLines,
      kickLines,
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
  height: 1080px;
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

.photo {
  inset: 0;
  background-size: cover;
  background-position: 50% 35%;
  background-repeat: no-repeat;
}

/* The match has to read over any photo. */
.photo-shade {
  inset: 0;
  background: linear-gradient(
    180deg,
    rgba(20, 12, 30, 0.75) 0%,
    rgba(20, 12, 30, 0.45) 35%,
    rgba(20, 12, 30, 0.6) 60%,
    rgba(20, 12, 30, 0.92) 100%
  );
}

.band {
  left: 0;
  width: 1080px;
}

/* Sits on the horizon, clear of the date line below it. */
.sun {
  left: 390px;
  top: 470px;
  width: 300px;
  height: 300px;
  border-radius: 50%;
  background: #f6b637;
  opacity: 0.9;
}

.top-row {
  left: 56px;
  right: 56px;
  top: 48px;
  display: flex;
  justify-content: space-between;
  align-items: center;
}

.lockup {
  /* 768×335 asset */
  height: 96px;
  width: 220px;
  background-size: contain;
  background-position: left center;
  background-repeat: no-repeat;
  filter: drop-shadow(0 2px 6px rgba(0, 0, 0, 0.45));
}

/* A solid gold badge, like the gold bar, not a thin outline. */
.age-pill {
  font-size: 46px;
  line-height: 1.25;
  padding: 4px 26px;
  border-radius: 14px;
  background: #f6b637;
  color: #1c1226;
}

.headline-eyebrow {
  left: 56px;
  right: 56px;
  top: 200px;
  text-align: center;
  font-size: 28px;
  color: #f6b637;
}

.matchup {
  left: 40px;
  right: 40px;
  top: 270px;
  display: grid;
  grid-template-columns: minmax(0, 1fr) auto minmax(0, 1fr);
  align-items: start;
  gap: 24px;
}

.side {
  display: flex;
  flex-direction: column;
  align-items: center;
  min-width: 0;
}

.crest {
  width: 240px;
  height: 240px;
  background-size: contain;
  background-position: center;
  background-repeat: no-repeat;
  filter: drop-shadow(0 6px 14px rgba(0, 0, 0, 0.55));
}

.crest-initials {
  display: flex;
  align-items: center;
  justify-content: center;
  border-radius: 50%;
  background: #e9d6b5;
  color: #1c1226;
  font-family: Anton, sans-serif;
  font-size: 90px;
}

/* On a dark plate so it reads over any band or the sun. No max-height or
   overflow clip: html2canvas draws condensed text lower than the browser
   and the clip cut exported names in half. Length-based sizing keeps names
   to two lines. */
.team-name {
  margin-top: 18px;
  max-width: 100%;
  box-sizing: border-box;
  padding: 8px 18px;
  border-radius: 12px;
  background: rgba(20, 12, 30, 0.8);
  line-height: 1.2;
  overflow-wrap: anywhere;
  text-align: center;
  color: #fff6e6;
}

.score-pk {
  display: flex;
  flex-direction: column;
  align-items: center;
}

.pk-line {
  font-size: 56px;
  line-height: 1;
  letter-spacing: 2px;
  margin-top: 4px;
}

.score {
  height: 240px;
  display: flex;
  align-items: center;
  gap: 12px;
  font-size: 170px;
  line-height: 1;
  color: #fff6e6;
  text-shadow: 0 6px 24px rgba(0, 0, 0, 0.55);
  white-space: nowrap;
}

.score-dash {
  color: #f6b637;
  font-size: 110px;
}

/* Gold on the dark sky: the old near-black VS vanished into the purple. */
.vs {
  height: 240px;
  display: flex;
  align-items: center;
  font-size: 110px;
  color: #f6b637;
  text-shadow: 0 4px 16px rgba(0, 0, 0, 0.6);
}

.info {
  left: 56px;
  right: 56px;
  bottom: 150px;
  text-align: center;
}

.date-line {
  font-size: 64px;
  line-height: 1;
  color: #fff6e6;
  text-shadow: 0 3px 12px rgba(0, 0, 0, 0.55);
  white-space: nowrap;
}

.scorer-line {
  font-size: 28px;
  font-weight: 700;
  line-height: 1.25;
  color: #fff6e6;
  white-space: nowrap;
  overflow: hidden;
  text-overflow: ellipsis;
}

.scorer-team {
  color: #f6b637;
  font-weight: 800;
}

.venue-line {
  font-size: 24px;
  font-weight: 800;
  margin-top: 12px;
  color: #e9d6b5;
}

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

.gold-url {
  font-size: 58px;
  line-height: 1;
}

.mt-logo {
  /* 512×323 asset */
  height: 76px;
  width: 120px;
  background-size: contain;
  background-position: center;
  background-repeat: no-repeat;
}
</style>
