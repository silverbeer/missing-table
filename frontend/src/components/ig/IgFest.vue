<template>
  <!--
    Fest Story template (SB-1883). A 1080×1920 (9:16) Instagram Story card
    for MLS NEXT Fest matches, in the "Mesa Dusk" palette. Two variants:
      - with a photo: photo on top, skyline cut, matchup below
      - without: desert sun behind the crests, plus each team's league
        table line and last five results from the matchup endpoint
    Logos and the photo are CSS background-images, not <img>, because
    html2canvas mis-renders object-fit.
  -->
  <div
    ref="root"
    class="ig-share-card ig-fest"
    :class="photoSrc ? 'ig-fest--photo' : 'ig-fest--sun'"
    data-testid="ig-share-card"
    data-template="fest"
    :data-mode="mode"
  >
    <!-- ── WITH PHOTO ─────────────────────────────────────────── -->
    <template v-if="photoSrc">
      <div
        class="abs photo"
        data-testid="ig-photo"
        :style="{ backgroundImage: `url(${photoSrc})` }"
      ></div>
      <div class="abs scrim-top"></div>
      <svg
        class="abs"
        width="1080"
        height="420"
        viewBox="0 0 1080 420"
        style="left: 0; top: 920px"
        aria-hidden="true"
      >
        <path
          d="M0 150 L150 150 L185 90 L400 90 L440 170 L620 170 L660 120 L840 120 L870 70 L1080 70 L1080 420 L0 420 Z"
          fill="#DD5236"
        />
        <path
          d="M0 220 L230 220 L270 175 L500 175 L545 240 L1080 240 L1080 420 L0 420 Z"
          fill="#6E2A6A"
        />
        <path d="M0 300 L1080 285 L1080 420 L0 420 Z" fill="#24163F" />
        <path
          d="M930 290 L930 150 Q930 128 948 128 Q966 128 966 150 L966 290 Z M930 222 L904 222 Q888 222 888 206 L888 172 Q888 158 900 158 Q912 158 912 172 L912 200 L930 200 Z M966 194 L988 194 L988 160 Q988 146 1000 146 Q1012 146 1012 160 L1012 200 Q1012 216 996 216 L966 216 Z"
          fill="#24163F"
        />
      </svg>

      <div class="abs top-row top-row--photo">
        <div
          class="lockup lockup--photo"
          role="img"
          aria-label="MLS NEXT Fest"
          :style="{ backgroundImage: `url(${festLockup})` }"
        ></div>
        <div
          v-if="ageGroup"
          class="anton age-pill age-pill--photo"
          data-testid="ig-fest-age"
        >
          {{ ageGroup }}
        </div>
      </div>

      <div class="abs eyebrow photo-eyebrow" data-testid="ig-fest-eyebrow">
        {{ eyebrowLabel }}
      </div>

      <div class="abs photo-matchup">
        <div class="photo-side">
          <div
            v-if="homeLogoUrl"
            class="crest crest--150"
            :style="{ backgroundImage: `url(${homeLogoUrl})` }"
          ></div>
          <div v-else class="crest crest--150 crest-initials">
            {{ homeInitials }}
          </div>
          <div
            v-if="homeStats.conference"
            class="eyebrow side-conf side-conf--photo"
          >
            {{ homeStats.conference }}
          </div>
        </div>
        <div class="photo-names">
          <div
            class="team team-name"
            data-testid="ig-home-name"
            :style="{ fontSize: nameSize(homeTeamName, 74) }"
          >
            {{ homeTeamName }}
          </div>
          <div class="team photo-vs">VS</div>
          <div
            class="team team-name"
            data-testid="ig-away-name"
            :style="{ fontSize: nameSize(awayTeamName, 74) }"
          >
            {{ awayTeamName }}
          </div>
        </div>
        <div class="photo-side">
          <div
            v-if="awayLogoUrl"
            class="crest crest--150"
            :style="{ backgroundImage: `url(${awayLogoUrl})` }"
          ></div>
          <div v-else class="crest crest--150 crest-initials">
            {{ awayInitials }}
          </div>
          <div
            v-if="awayStats.conference"
            class="eyebrow side-conf side-conf--photo"
          >
            {{ awayStats.conference }}
          </div>
        </div>
      </div>

      <div
        v-if="photoDateLine"
        class="abs anton photo-date"
        data-testid="ig-fest-date"
      >
        {{ photoDateLine }}
      </div>
      <div
        v-if="venueLine"
        class="abs venue-line venue-line--photo"
        data-testid="ig-fest-venue"
      >
        {{ venueLine }}
      </div>
    </template>

    <!-- ── NO PHOTO: desert sun ───────────────────────────────── -->
    <template v-else>
      <div
        class="abs band"
        style="top: 520px; height: 200px; background: #3d1f57"
      ></div>
      <div
        class="abs band"
        style="top: 720px; height: 160px; background: #6e2a6a"
      ></div>
      <div
        class="abs band"
        style="top: 880px; height: 130px; background: #a8386a"
      ></div>
      <div
        class="abs band"
        style="top: 1010px; height: 110px; background: #dd5236"
      ></div>
      <div
        class="abs band"
        style="top: 1120px; height: 120px; background: #f08a2b"
      ></div>
      <div class="abs sun" data-testid="ig-fest-sun"></div>
      <svg
        class="abs"
        width="1080"
        height="760"
        viewBox="0 0 1080 760"
        style="left: 0; top: 1160px"
        aria-hidden="true"
      >
        <path
          d="M0 120 L120 120 L150 60 L360 60 L395 130 L560 130 L600 90 L760 90 L790 40 L1000 40 L1040 110 L1080 110 L1080 760 L0 760 Z"
          fill="#6B2747"
        />
        <path
          d="M0 210 L210 210 L250 160 L470 160 L520 230 L1080 230 L1080 760 L0 760 Z"
          fill="#3A1A35"
        />
        <path d="M0 300 L1080 280 L1080 760 L0 760 Z" fill="#1C1226" />
        <path
          d="M92 300 L92 150 Q92 128 110 128 Q128 128 128 150 L128 300 Z M92 230 L66 230 Q50 230 50 212 L50 175 Q50 160 62 160 Q74 160 74 175 L74 206 L92 206 Z M128 200 L150 200 L150 160 Q150 146 162 146 Q174 146 174 160 L174 206 Q174 224 156 224 L128 224 Z"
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
        <div v-if="ageGroup" class="anton age-pill" data-testid="ig-fest-age">
          {{ ageGroup }}
        </div>
      </div>

      <div class="abs sun-head">
        <!-- SB-2098: a result leads with the moment; the kickoff shrinks
             to the eyebrow. -->
        <template v-if="isResult">
          <div
            v-if="photoDateLine"
            class="eyebrow sun-eyebrow"
            data-testid="ig-fest-kickoff"
          >
            {{ photoDateLine }}
          </div>
          <div class="anton sun-result" data-testid="ig-fest-eyebrow">
            {{ resultEyebrow }}
          </div>
        </template>
        <div v-else class="eyebrow sun-eyebrow" data-testid="ig-fest-eyebrow">
          {{ eyebrowLabel }}
        </div>
        <div
          v-if="!isResult && kickoff.date"
          class="anton sun-date"
          data-testid="ig-fest-date"
        >
          {{ kickoff.date }}
        </div>
        <div
          v-if="!isResult && sunTimeLine"
          class="anton sun-time"
          data-testid="ig-fest-time"
        >
          {{ sunTimeLine }}
        </div>
        <div v-if="venueLine" class="venue-line" data-testid="ig-fest-venue">
          {{ venueLine }}
        </div>
      </div>

      <!-- SB-2097: the goal this Story is about, and who scored it. -->
      <div
        v-if="isResult && goal"
        class="abs banner goal-banner"
        data-testid="ig-fest-goal"
      >
        <svg
          width="40"
          height="40"
          viewBox="0 0 24 24"
          aria-hidden="true"
          style="flex-shrink: 0"
        >
          <circle
            cx="12"
            cy="12"
            r="10"
            fill="none"
            stroke="#1C1226"
            stroke-width="2"
          />
          <path d="M12 7l4 3-1.5 4.5h-5L8 10z" fill="#1C1226" />
        </svg>
        <div class="banner-copy">
          <div class="eyebrow banner-eyebrow" data-testid="ig-fest-goal-for">
            {{ goal.eyebrow }}
          </div>
          <div
            v-if="goal.scorer"
            class="banner-text goal-scorer"
            :style="{ fontSize: `${goal.scorerSize}px` }"
            data-testid="ig-fest-goal-scorer"
          >
            {{ goal.scorer }}
          </div>
          <div
            v-if="goal.assist"
            class="goal-assist"
            data-testid="ig-fest-goal-assist"
          >
            Assist: {{ goal.assist }}
          </div>
        </div>
      </div>
      <div
        v-else-if="!isResult && banner"
        class="abs banner"
        data-testid="ig-fest-banner"
      >
        <svg
          width="34"
          height="34"
          viewBox="0 0 24 24"
          aria-hidden="true"
          style="flex-shrink: 0"
        >
          <path
            d="M12 2l2.9 6.6 7.1.6-5.4 4.7 1.6 7-6.2-3.7-6.2 3.7 1.6-7L2 9.2l7.1-.6z"
            fill="#1C1226"
          />
        </svg>
        <div class="banner-copy">
          <div class="eyebrow banner-eyebrow">{{ banner.eyebrow }}</div>
          <div class="banner-text">{{ banner.text }}</div>
        </div>
      </div>

      <div class="abs sun-crests">
        <div
          v-if="homeLogoUrl"
          class="crest crest--300"
          :style="{ backgroundImage: `url(${homeLogoUrl})` }"
        ></div>
        <div v-else class="crest crest--300 crest-initials">
          {{ homeInitials }}
        </div>
        <div v-if="isResult" class="score-pk">
          <div class="anton sun-score" data-testid="ig-fest-score">
            <span>{{ homeScore }}</span
            ><span class="sun-score-dash">–</span><span>{{ awayScore }}</span>
          </div>
          <div v-if="shootoutLabel" class="anton pk-line" data-testid="ig-pk">
            {{ shootoutLabel }}
          </div>
        </div>
        <div v-else class="anton sun-vs">VS</div>
        <div
          v-if="awayLogoUrl"
          class="crest crest--300"
          :style="{ backgroundImage: `url(${awayLogoUrl})` }"
        ></div>
        <div v-else class="crest crest--300 crest-initials">
          {{ awayInitials }}
        </div>
      </div>

      <div class="abs sun-columns">
        <div
          v-for="col in columns"
          :key="col.side"
          class="sun-column"
          :data-testid="`ig-fest-column-${col.side}`"
        >
          <div
            class="team team-name"
            :data-testid="`ig-${col.side}-name`"
            :style="{ fontSize: nameSize(col.name, 76) }"
          >
            {{ col.name }}
          </div>
          <div v-if="col.stats.conference" class="eyebrow side-conf">
            {{ col.stats.conference }}
          </div>
          <div
            v-if="isResult && (col.scorers.length || col.kicks.length)"
            class="stat-panel scorer-panel"
            :class="{ 'scorer-panel--pk': col.kicks.length }"
            :data-testid="`ig-fest-scorers-${col.side}`"
          >
            <div v-for="g in col.scorers" :key="g.id" class="scorer-row">
              <span class="anton scorer-min">{{ g.minute }}</span>
              <span class="scorer-name">{{ g.label }}</span>
            </div>
            <div v-if="col.moreGoals" class="eyebrow scorer-more">
              +{{ col.moreGoals }} more
            </div>
            <!-- SB-2130/2132: the shootout in two rows whatever its length:
                 a strip of marks in kick order, then who took them. -->
            <template v-if="col.kicks.length">
              <div class="pk-strip" :data-testid="`ig-fest-pk-${col.side}`">
                <span class="eyebrow pk-strip-label">Pens</span>
                <span
                  v-for="k in col.kicks"
                  :key="`pk-${k.id}`"
                  class="pk-mark"
                  :class="k.scored ? 'pk-mark-in' : 'pk-mark-out'"
                  >{{ k.scored ? '✓' : '✕' }}</span
                >
                <span v-if="col.moreKicks" class="eyebrow pk-strip-more"
                  >+{{ col.moreKicks }}</span
                >
              </div>
              <div
                v-if="col.kickNames"
                class="pk-names"
                :data-testid="`ig-fest-pk-names-${col.side}`"
              >
                {{ col.kickNames }}
              </div>
            </template>
          </div>
          <div
            v-else-if="!isResult && col.showPanel"
            class="stat-panel"
            :data-testid="`ig-fest-stats-${col.side}`"
          >
            <div v-if="col.cells.length" class="stat-cells">
              <div
                v-for="cell in col.cells"
                :key="cell.label"
                class="stat-cell"
              >
                <div class="anton stat-value">{{ cell.value }}</div>
                <div class="eyebrow stat-label">{{ cell.label }}</div>
              </div>
            </div>
            <template v-if="col.stats.last5.length">
              <div class="tiles">
                <div
                  v-for="(r, i) in col.stats.last5"
                  :key="i"
                  class="anton tile"
                  :class="[
                    `tile--${r}`,
                    { 'tile--newest': i === col.stats.last5.length - 1 },
                  ]"
                  data-testid="ig-fest-tile"
                >
                  {{ r }}
                </div>
              </div>
              <div class="eyebrow tiles-caption">
                Last {{ col.stats.last5.length }} · oldest → newest
              </div>
            </template>
          </div>
        </div>
      </div>
    </template>

    <!-- ── Both: gold bar ─────────────────────────────────────── -->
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
import {
  festKickoff,
  festNameSize,
  festVenueLine,
  headline,
  matchupLabel,
  ordinal,
  sideStats,
} from '@/utils/festCard';
import { goalHighlight, resultLabel } from '@/utils/igGoals';
import festLockup from '@/assets/ig/mls-next-fest-reversed.png';

// A side's goals on a result card (SB-2097); the rest are "+N more".
const MAX_SCORER_ROWS = 4;
// SB-2130: with a shootout the panel also lists kicks, so goals give up rows
// to them and a long sudden death is cut short with "+N more".
// SB-2132: the kicks take two rows (marks, names) under the goals, which keep
// their usual rows; the panel tightens instead (.scorer-panel--pk). The strip
// holds at most 8 marks before "+N".
const MAX_KICK_MARKS = 8;
import mtLogo from '@/assets/ig/mt-logo-clear.png';

export default {
  name: 'IgFest',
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
    // GET /api/matches/{id}/matchup. Null while loading or when it failed:
    // the card is complete without it, it just has no stat panels.
    matchup: { type: Object, default: null },
    // SB-2097: the goal a live goal Story is about (its event id). Null for
    // every other card: half-time and the share modal list the scorers.
    goalEventId: { type: Number, default: null },
  },
  setup(props) {
    const root = ref(null);
    const { match, mode, events } = toRefs(props);
    const data = useIgShareData(match, mode, events);

    const ageGroup = computed(() => {
      const name = props.match?.age_group_name;
      return name && name !== 'Unknown' ? name : null;
    });

    const homeStats = computed(() =>
      props.matchup ? sideStats(props.matchup.home) : sideStats(null)
    );
    const awayStats = computed(() =>
      props.matchup ? sideStats(props.matchup.away) : sideStats(null)
    );

    const eyebrowLabel = computed(() =>
      matchupLabel(homeStats.value, awayStats.value)
    );

    const banner = computed(() =>
      props.matchup
        ? headline(props.matchup.home, props.matchup.away, {
            home: data.homeTeamName.value,
            away: data.awayTeamName.value,
          })
        : null
    );

    const kickoff = computed(() => festKickoff(props.match));

    const sunTimeLine = computed(() =>
      [kickoff.value.day, kickoff.value.time].filter(Boolean).join(' · ')
    );
    const photoDateLine = computed(() => {
      const k = kickoff.value;
      const day = [k.day, k.date].filter(Boolean).join(' ');
      return [day, k.time].filter(Boolean).join(' · ');
    });

    const venueLine = computed(() => festVenueLine(props.match));

    const column = (side, name, stats) => {
      const cells = [];
      if (stats.position) {
        cells.push({ label: 'Table', value: ordinal(stats.position) });
      }
      if (stats.record) cells.push({ label: 'W-D-L', value: stats.record });
      if (stats.goals !== null) {
        cells.push({ label: 'Goals', value: String(stats.goals) });
      }
      return {
        side,
        name,
        stats,
        cells,
        showPanel:
          !!props.matchup && (cells.length > 0 || stats.last5.length > 0),
      };
    };

    // SB-2097: a result lists each side's goals, at most MAX_SCORER_ROWS.
    const scorerRows = (list, limit = MAX_SCORER_ROWS) => {
      const rows = list.map(g => ({
        id: g.id,
        minute: g.minute,
        label: g.named ? g.name : 'Goal',
      }));
      const shown = rows.slice(0, limit);
      return { scorers: shown, moreGoals: rows.length - shown.length };
    };

    const sideRows = (scorers, kicks) => {
      if (!kicks.length)
        return {
          ...scorerRows(scorers),
          kicks: [],
          moreKicks: 0,
          kickNames: '',
        };
      const shownKicks = kicks.slice(0, MAX_KICK_MARKS);
      return {
        ...scorerRows(scorers),
        kicks: shownKicks,
        moreKicks: kicks.length - shownKicks.length,
        // Recorded takers only, in order; none recorded, no line.
        kickNames: kicks
          .map(k => k.name)
          .filter(Boolean)
          .join(' · '),
      };
    };

    const columns = computed(() => [
      {
        ...column('home', data.homeTeamName.value, homeStats.value),
        ...sideRows(data.homeScorers.value, data.homeKicks.value),
      },
      {
        ...column('away', data.awayTeamName.value, awayStats.value),
        ...sideRows(data.awayScorers.value, data.awayKicks.value),
      },
    ]);

    const goal = computed(() => {
      const g = goalHighlight(props.events, props.goalEventId, props.match);
      if (!g) return null;
      const team =
        g.side === 'home' ? data.homeTeamName.value : data.awayTeamName.value;
      return {
        ...g,
        eyebrow: [team, g.minute].filter(Boolean).join(' · '),
        // SB-2098: a long name steps down so it stays on the card.
        scorerSize: scorerFontSize(g.scorer),
      };
    });

    const scorerFontSize = name => {
      const n = (name || '').length;
      if (n <= 14) return 96;
      if (n <= 20) return 72;
      return 56;
    };

    const resultEyebrow = computed(() =>
      resultLabel(props.match, !!goal.value)
    );

    return {
      root,
      ...data,
      ageGroup,
      homeStats,
      awayStats,
      eyebrowLabel,
      banner,
      kickoff,
      sunTimeLine,
      photoDateLine,
      venueLine,
      columns,
      goal,
      resultEyebrow,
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

/* Team names: shrink by length (inline font-size), wrap, two lines max. */
.team-name {
  line-height: 1.05;
  max-width: 100%;
  text-align: center;
}

.crest {
  flex-shrink: 0;
  background-size: contain;
  background-position: center;
  background-repeat: no-repeat;
  filter: drop-shadow(0 6px 14px rgba(0, 0, 0, 0.45));
}

.crest--150 {
  width: 150px;
  height: 150px;
}

.crest--300 {
  width: 300px;
  height: 300px;
}

.crest-initials {
  display: flex;
  align-items: center;
  justify-content: center;
  border-radius: 50%;
  background: #e9d6b5;
  color: #1c1226;
  font-family: Anton, sans-serif;
}

.crest--150.crest-initials {
  font-size: 56px;
}

.crest--300.crest-initials {
  font-size: 110px;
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

.lockup--photo {
  height: 120px;
  width: 275px;
}

/* A solid gold badge (SB-1916), not a thin outline. */
.age-pill {
  font-size: 48px;
  line-height: 1.25;
  padding: 4px 26px;
  border-radius: 14px;
  background: #f6b637;
  color: #1c1226;
}

.age-pill--photo {
  font-size: 52px;
}

/* ── with photo ──────────────────────────────────────────── */
.photo {
  left: 0;
  top: 0;
  width: 1080px;
  height: 1160px;
  background-size: cover;
  background-position: 50% 30%;
  background-repeat: no-repeat;
}

.scrim-top {
  left: 0;
  top: 0;
  width: 1080px;
  height: 320px;
  background: linear-gradient(
    180deg,
    rgba(20, 12, 30, 0.78) 0%,
    rgba(20, 12, 30, 0) 100%
  );
}

.photo-eyebrow {
  left: 64px;
  right: 64px;
  top: 1275px;
  font-size: 28px;
  color: #f6b637;
}

.photo-matchup {
  left: 64px;
  right: 64px;
  top: 1340px;
  display: flex;
  align-items: center;
  gap: 28px;
}

.photo-side {
  display: flex;
  flex-direction: column;
  align-items: center;
  flex-shrink: 0;
  width: 190px;
}

.photo-names {
  flex: 1;
  min-width: 0;
  text-align: center;
  display: flex;
  flex-direction: column;
  align-items: center;
}

.photo-vs {
  font-size: 36px;
  color: #f6b637;
  margin: 2px 0;
}

.side-conf {
  font-size: 22px;
  letter-spacing: 4px;
  color: #f6b637;
  margin-top: 8px;
  white-space: nowrap;
}

.side-conf--photo {
  font-size: 20px;
  margin-top: 12px;
}

.photo-date {
  left: 64px;
  right: 64px;
  top: 1572px;
  font-size: 98px;
  line-height: 1;
  white-space: nowrap;
}

.venue-line {
  font-size: 28px;
  font-weight: 800;
  margin-top: 14px;
}

.venue-line--photo {
  left: 64px;
  right: 64px;
  bottom: 186px;
  margin-top: 0;
}

/* ── no photo: desert sun ────────────────────────────────── */
.band {
  left: 0;
  width: 1080px;
}

.sun {
  left: 290px;
  top: 830px;
  width: 500px;
  height: 500px;
  border-radius: 50%;
  background: #f6b637;
}

.sun-head {
  left: 64px;
  right: 64px;
  top: 230px;
}

.sun-eyebrow {
  font-size: 30px;
  color: #e9c9f0;
}

.sun-date {
  font-size: 280px;
  line-height: 0.9;
  margin-top: 18px;
  white-space: nowrap;
}

.sun-time {
  font-size: 88px;
  line-height: 1;
  color: #f6b637;
  margin-top: 8px;
}

.banner {
  left: 64px;
  right: 64px;
  top: 712px;
  display: flex;
  align-items: center;
  gap: 18px;
  background: #f6b637;
  color: #1c1226;
  border-radius: 18px;
  padding: 18px 26px;
}

.banner-copy {
  min-width: 0;
}

.banner-eyebrow {
  font-size: 18px;
  letter-spacing: 4px;
}

.banner-text {
  font-size: 34px;
  font-weight: 800;
  line-height: 1.15;
  margin-top: 2px;
}

.sun-crests {
  left: 0;
  right: 0;
  top: 960px;
  display: flex;
  justify-content: center;
  align-items: center;
  gap: 56px;
}

.score-pk {
  display: flex;
  flex-direction: column;
  align-items: center;
}

.pk-strip {
  display: flex;
  align-items: center;
  gap: 8px;
  min-width: 0;
}

.pk-strip-label,
.pk-strip-more {
  font-size: 20px;
  color: #e9c9f0;
  flex-shrink: 0;
}

.pk-mark {
  display: inline-flex;
  align-items: center;
  justify-content: center;
  width: 28px;
  height: 28px;
  border-radius: 999px;
  font-size: 18px;
  font-weight: 900;
  line-height: 1;
  flex-shrink: 0;
}

.pk-mark-in {
  background: #22c55e;
  color: #052e16;
}

.pk-mark-out {
  background: #ef4444;
  color: #ffffff;
}

.pk-names {
  font-size: 20px;
  font-weight: 700;
  color: #fff6e6;
  white-space: nowrap;
  overflow: hidden;
  text-overflow: ellipsis;
  min-width: 0;
}

.pk-line {
  font-size: 48px;
  line-height: 1;
  letter-spacing: 2px;
  margin-top: 4px;
}

.sun-score {
  font-size: 128px;
  line-height: 1;
  color: #1c1226;
  white-space: nowrap;
}

.sun-score-dash {
  margin: 0 8px;
}

/* SB-2098: the goal leads a result card, under the moment. */
.sun-result {
  font-size: 200px;
  line-height: 0.9;
  margin-top: 14px;
  white-space: nowrap;
  text-transform: uppercase;
}

.goal-banner {
  top: 540px;
  gap: 28px;
  padding: 26px 36px;
}

.goal-banner .banner-eyebrow {
  font-size: 28px;
  letter-spacing: 5px;
}

.goal-scorer {
  font-family: 'Anton', sans-serif;
  font-weight: 400;
  font-size: 96px;
  line-height: 1.05;
}

.goal-assist {
  font-size: 40px;
  font-weight: 800;
  margin-top: 6px;
}

.scorer-panel {
  gap: 10px;
}

/* SB-2132: goals plus a shootout in the space goals alone had. */
.stat-panel.scorer-panel--pk {
  gap: 8px;
  padding-top: 14px;
  padding-bottom: 14px;
}

.scorer-panel--pk .scorer-min,
.scorer-panel--pk .scorer-name {
  font-size: 25px;
  line-height: 1.15;
}

.scorer-panel--pk .pk-strip {
  margin-top: 4px;
}

.scorer-row {
  display: flex;
  align-items: baseline;
  gap: 14px;
  min-width: 0;
}

.scorer-min {
  font-size: 30px;
  color: #f6b637;
  flex-shrink: 0;
}

.scorer-name {
  font-size: 30px;
  font-weight: 800;
  color: #fff6e6;
  white-space: nowrap;
  overflow: hidden;
  text-overflow: ellipsis;
  min-width: 0;
}

.scorer-more {
  font-size: 20px;
  color: #e9c9f0;
}

.sun-vs {
  font-size: 96px;
  color: #1c1226;
}

.sun-columns {
  left: 48px;
  right: 48px;
  top: 1370px;
  display: grid;
  grid-template-columns: repeat(2, minmax(0, 1fr));
  gap: 36px;
}

.sun-column {
  display: flex;
  flex-direction: column;
  align-items: center;
  min-width: 0;
}

.stat-panel {
  margin-top: 16px;
  width: 100%;
  box-sizing: border-box;
  padding: 18px 14px;
  border-radius: 16px;
  background: #2e1b3d;
  display: flex;
  flex-direction: column;
  gap: 16px;
}

.stat-cells {
  display: flex;
  justify-content: space-around;
  gap: 6px;
}

.stat-cell {
  flex: 1;
  min-width: 0;
  text-align: center;
}

.stat-value {
  font-size: 52px;
  line-height: 1;
}

.stat-label {
  font-size: 15px;
  letter-spacing: 3px;
  color: #c9b8d6;
  margin-top: 6px;
}

.tiles {
  display: flex;
  gap: 6px;
  justify-content: center;
}

.tile {
  width: 46px;
  height: 46px;
  border-radius: 9px;
  display: flex;
  align-items: center;
  justify-content: center;
  font-size: 26px;
}

.tile--W {
  background: #f6b637;
  color: #1c1226;
}

.tile--D {
  background: #8d6a99;
  color: #f3e6f6;
}

.tile--L {
  background: #5a2a3a;
  color: #e9d6b5;
}

/* The most recent result, rightmost. */
.tile--newest {
  box-shadow: 0 0 0 3px #e9d6b5;
}

.tiles-caption {
  font-size: 13px;
  letter-spacing: 3px;
  color: #9c88ac;
  text-align: center;
  margin-top: -8px;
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
