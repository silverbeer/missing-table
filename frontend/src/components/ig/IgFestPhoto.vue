<template>
  <!--
    Fest Photo template (SB-1893). A 1080×1920 (9:16) Instagram Story for MLS
    NEXT Fest matches, built around the visitor's own photo: it fills the
    whole card, with the Fest lockup on top and the match at the bottom —
    the final score (and scorers, when live-scored) on a result, the
    matchup and kickoff on a preview.

    Without a photo it falls back to the Mesa Dusk gradient so the card is
    never broken; the modal tells the visitor this template wants one.
    The photo and logos are CSS background-images, not <img>, because
    html2canvas mis-renders object-fit.
  -->
  <div
    ref="root"
    class="ig-share-card ig-fest-photo"
    :class="{ 'ig-fest-photo--empty': !photoSrc }"
    data-testid="ig-share-card"
    data-template="fest-photo"
    :data-mode="mode"
  >
    <div
      v-if="photoSrc"
      class="abs photo"
      data-testid="ig-photo"
      :style="{ backgroundImage: `url(${photoSrc})` }"
    ></div>
    <div v-else class="abs dusk" data-testid="ig-fest-photo-fallback"></div>
    <div class="abs scrim-top"></div>
    <div class="abs scrim-bottom"></div>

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

    <div class="abs bottom" :class="{ 'bottom--scorers': showScorers }">
      <div class="eyebrow headline-eyebrow" data-testid="ig-fest-eyebrow">
        {{ eyebrow }}
      </div>

      <div class="matchup">
        <div class="side">
          <div
            v-if="homeLogoUrl"
            class="crest"
            :style="{ backgroundImage: `url(${homeLogoUrl})` }"
          ></div>
          <div v-else class="crest crest-initials">{{ homeInitials }}</div>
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
        </div>
      </div>

      <div class="names">
        <div
          class="team team-name"
          data-testid="ig-home-name"
          :style="{ fontSize: nameSize(homeTeamName, 60) }"
        >
          {{ homeTeamName }}
        </div>
        <div
          class="team team-name"
          data-testid="ig-away-name"
          :style="{ fontSize: nameSize(awayTeamName, 60) }"
        >
          {{ awayTeamName }}
        </div>
      </div>

      <IgScorers
        v-if="showScorers"
        class="scorers"
        :home="homeScorers"
        :away="awayScorers"
        :hat-tricks="hatTricks"
        :home-kicks="homeKicks"
        :away-kicks="awayKicks"
        size="sm"
      />

      <div
        v-if="!isResult && dateLine"
        class="anton date-line"
        data-testid="ig-fest-date"
      >
        {{ dateLine }}
      </div>
      <div v-if="venueLine" class="venue-line" data-testid="ig-fest-venue">
        {{ venueLine }}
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

<script>
import { computed, ref, toRefs } from 'vue';
import { useIgShareData } from '@/composables/useIgShareData';
import { festKickoff, festNameSize, festVenueLine } from '@/utils/festCard';
import IgScorers from './IgScorers.vue';
import festLockup from '@/assets/ig/mls-next-fest-reversed.png';
import mtLogo from '@/assets/ig/mt-logo-clear.png';

export default {
  name: 'IgFestPhoto',
  components: { IgScorers },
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

    const showScorers = computed(
      () =>
        data.isResult.value && (data.hasScorers.value || data.hasKicks.value)
    );

    return {
      root,
      ...data,
      ageGroup,
      eyebrow,
      dateLine,
      venueLine,
      showScorers,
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

.photo {
  inset: 0;
  background-size: cover;
  background-position: 50% 35%;
  background-repeat: no-repeat;
}

/* No photo: the Mesa Dusk sky, top to horizon. */
.dusk {
  inset: 0;
  background: linear-gradient(
    180deg,
    #24163f 0%,
    #3d1f57 30%,
    #6e2a6a 50%,
    #a8386a 62%,
    #dd5236 72%,
    #f08a2b 80%,
    #24163f 100%
  );
}

.scrim-top {
  left: 0;
  top: 0;
  width: 1080px;
  height: 340px;
  background: linear-gradient(
    180deg,
    rgba(20, 12, 30, 0.8) 0%,
    rgba(20, 12, 30, 0) 100%
  );
}

/* Reads over any photo: dark from the matchup down to the gold bar. */
.scrim-bottom {
  left: 0;
  bottom: 0;
  width: 1080px;
  height: 1000px;
  background: linear-gradient(
    180deg,
    rgba(20, 12, 30, 0) 0%,
    rgba(20, 12, 30, 0.72) 35%,
    rgba(20, 12, 30, 0.94) 70%,
    #140c1e 100%
  );
}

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
  height: 120px;
  width: 275px;
  background-size: contain;
  background-position: left center;
  background-repeat: no-repeat;
  filter: drop-shadow(0 2px 6px rgba(0, 0, 0, 0.45));
}

/* A solid gold badge (SB-1916), not a thin outline. */
.age-pill {
  font-size: 52px;
  line-height: 1.25;
  padding: 4px 26px;
  border-radius: 14px;
  background: #f6b637;
  color: #1c1226;
}

/* Bottom block, anchored above the gold bar so it grows upward. */
.bottom {
  left: 64px;
  right: 64px;
  bottom: 200px;
  display: flex;
  flex-direction: column;
  align-items: center;
  text-align: center;
}

.headline-eyebrow {
  font-size: 30px;
  color: #f6b637;
  margin-bottom: 22px;
}

.matchup {
  display: flex;
  align-items: center;
  justify-content: center;
  gap: 40px;
  width: 100%;
}

.side {
  flex-shrink: 0;
}

.crest {
  width: 190px;
  height: 190px;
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
  font-size: 70px;
}

.score-pk {
  display: flex;
  flex-direction: column;
  align-items: center;
}

.pk-line {
  font-size: 72px;
  line-height: 1;
  letter-spacing: 2px;
  margin-top: 4px;
}

.score {
  font-size: 230px;
  line-height: 1;
  color: #fff6e6;
  display: flex;
  align-items: center;
  gap: 18px;
  text-shadow: 0 6px 24px rgba(0, 0, 0, 0.5);
  white-space: nowrap;
}

.score-dash {
  color: #f6b637;
  font-size: 150px;
}

.vs {
  font-size: 120px;
  color: #f6b637;
  line-height: 1;
}

.names {
  display: grid;
  grid-template-columns: repeat(2, minmax(0, 1fr));
  gap: 40px;
  width: 100%;
  margin-top: 26px;
}

.team-name {
  line-height: 1.05;
  overflow-wrap: anywhere;
  text-align: center;
  color: #fff6e6;
}

.scorers {
  width: 100%;
  margin-top: 28px;
}

.date-line {
  font-size: 84px;
  line-height: 1;
  margin-top: 36px;
  white-space: nowrap;
  color: #fff6e6;
}

.venue-line {
  font-size: 28px;
  font-weight: 800;
  margin-top: 18px;
  color: #e9d6b5;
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
  font-size: 22px;
  font-weight: 800;
  letter-spacing: 5px;
}

.gold-url {
  font-size: 72px;
  line-height: 1;
}

.mt-logo {
  /* 512×323 asset */
  height: 100px;
  width: 159px;
  background-size: contain;
  background-position: center;
  background-repeat: no-repeat;
}
</style>
