<template>
  <header class="club-header" :style="{ background: kit.base, color: kit.ink }">
    <svg
      class="club-sash"
      viewBox="0 0 1120 260"
      preserveAspectRatio="xMaxYMid slice"
      aria-hidden="true"
    >
      <path
        d="M720 0H800L650 260H570ZM820 0H836L686 260H670Z"
        :fill="kit.trim"
      />
    </svg>

    <div class="club-main">
      <div class="club-title">
        <div class="club-crest">
          <ClubLogo
            :logo-url="club.logo_url || ''"
            :name="club.name"
            size="xl"
          />
        </div>
        <div class="club-names">
          <h2 class="club-team">{{ title }}</h2>
          <p v-if="where" class="club-where" data-testid="club-where">
            {{ where }}
          </p>
        </div>
      </div>
      <FollowButton
        on-club
        :key="`${team.id}-${ageGroup?.id}`"
        :team-id="team.id"
        :team-name="team.name"
        :age-group-id="ageGroup?.id ?? null"
      />
    </div>

    <div v-if="next || form.length || failed" class="club-panel">
      <p v-if="failed" class="club-muted" role="status">
        Fixtures couldn't load right now.
      </p>
      <a
        v-if="next"
        class="club-next"
        :href="`/matches/${next.id}`"
        data-testid="next-match"
        @click.exact.prevent="$emit('open-match', next.id)"
      >
        <span class="club-muted" :class="{ 'club-live': next.live }">{{
          nextMatchLabel(next)
        }}</span>
        <span class="club-opponent">v {{ next.opponent.name }}</span>
        <span class="club-muted">{{ nextWhen }}</span>
      </a>
      <div v-if="form.length" class="club-form">
        <span class="club-muted">{{ formTitle }}</span>
        <span
          class="club-chips"
          role="img"
          :aria-label="formStripLabel(form.map(f => f.result))"
        >
          <span
            v-for="f in form"
            :key="f.id"
            class="club-chip"
            :class="`club-chip--${f.result}`"
            :title="formChipTitle(f)"
            >{{ f.result }}</span
          >
        </span>
      </div>
    </div>
  </header>
</template>

<script setup>
import { computed } from 'vue';
import ClubLogo from '@/components/shared/ClubLogo.vue';
import FollowButton from '@/components/notifications/FollowButton.vue';
import { formChipTitle, formStripLabel } from '@/utils/formStrip';
import { heroKickoff } from '@/utils/matchHero';
import { lastFive, nextMatch, nextMatchLabel } from '@/utils/myClub';

const props = defineProps({
  club: { type: Object, required: true },
  team: { type: Object, required: true },
  ageGroup: { type: Object, default: null },
  kit: { type: Object, required: true },
  // This season's matches at the age group; null while they load.
  matches: { type: Array, default: null },
  failed: { type: Boolean, default: false },
});
defineEmits(['open-match']);

const title = computed(() =>
  [props.team.name, props.ageGroup?.name].filter(Boolean).join(' ')
);
const where = computed(() =>
  [props.team.league, props.ageGroup?.conferences.join(' / ')]
    .filter(Boolean)
    .join(', ')
);

const next = computed(() => nextMatch(props.matches, props.team.id));
const form = computed(() => lastFive(props.matches, props.team.id));
const formTitle = computed(() =>
  form.value.length === 5 ? 'Last five' : 'Results so far'
);

const nextWhen = computed(() => {
  const [y, m, d] = next.value.date.split('-').map(Number);
  const day = new Date(y, m - 1, d).toLocaleDateString('en-US', {
    weekday: 'short',
    month: 'short',
    day: 'numeric',
  });
  const kickoff = heroKickoff(next.value.match);
  const clock = kickoff
    ? [kickoff.clock, kickoff.zone].filter(Boolean).join(' ')
    : null;
  return [
    day,
    clock,
    // Nobody is at home at a tournament.
    next.value.tournament ? 'tournament' : next.value.home ? 'home' : 'away',
  ]
    .filter(Boolean)
    .join(', ');
});
</script>

<style scoped>
.club-header {
  position: relative;
  display: flex;
  flex-wrap: wrap;
  gap: 24px;
  justify-content: space-between;
  overflow: hidden;
  padding: 28px;
  border-radius: 20px;
}

.club-sash {
  position: absolute;
  inset: 0;
  width: 100%;
  height: 100%;
}

.club-main {
  position: relative;
  flex: 1 1 280px;
  display: flex;
  flex-direction: column;
  align-items: flex-start;
  gap: 18px;
}

.club-title {
  display: flex;
  align-items: center;
  gap: 18px;
}

.club-crest {
  display: grid;
  flex-shrink: 0;
  place-items: center;
  width: 96px;
  height: 96px;
  overflow: hidden;
  border-radius: 20px;
  background: #ffffff;
}

/* ClubLogo is a fixed circle; here it fills the square. */
.club-crest :deep(> div) {
  width: 100%;
  height: 100%;
  border-radius: 0;
}

.club-crest :deep(img) {
  max-width: 84px;
  max-height: 84px;
  object-fit: contain;
}

.club-team {
  margin: 0;
  font-size: clamp(28px, 5vw, 44px);
  font-weight: 900;
  line-height: 1.05;
  letter-spacing: -0.02em;
  overflow-wrap: anywhere;
}

.club-where {
  margin: 6px 0 0;
  font-size: 15px;
  font-weight: 500;
}

.club-panel {
  position: relative;
  flex: 0 1 320px;
  display: flex;
  flex-direction: column;
  gap: 12px;
  justify-content: center;
  padding: 18px;
  border-radius: 14px;
  background: rgb(var(--color-card));
  color: rgb(var(--color-fg));
}

.club-next {
  display: flex;
  flex-direction: column;
  gap: 2px;
  color: inherit;
  text-decoration: none;
}

.club-next:hover .club-opponent {
  text-decoration: underline;
}

.club-muted {
  margin: 0;
  font-size: 13px;
  font-weight: 600;
  color: rgb(var(--color-fg-muted));
}

.club-live {
  color: #b91c1c;
}

:global(.dark .club-live) {
  color: #f87171;
}

.club-opponent {
  font-size: 20px;
  font-weight: 800;
}

.club-form,
.club-chips {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  gap: 6px;
}

.club-form {
  gap: 10px;
}

.club-chip {
  display: grid;
  place-items: center;
  width: 28px;
  height: 28px;
  border-radius: 7px;
  font-size: 13px;
  font-weight: 800;
}

.club-chip--W {
  background: #146c43;
  color: #ffffff;
}

.club-chip--D {
  background: #cbd5e1;
  color: #0f172a;
}

.club-chip--L {
  background: #b42318;
  color: #ffffff;
}

@media (max-width: 640px) {
  .club-header {
    padding: 18px;
  }

  .club-sash {
    opacity: 0.35;
  }

  .club-crest {
    width: 76px;
    height: 76px;
  }

  .club-crest :deep(img) {
    max-width: 66px;
    max-height: 66px;
  }

  .club-panel {
    flex-basis: 100%;
  }
}
</style>
