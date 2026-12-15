<template>
  <!--
    The Rating tab (SB-1785; was Ranking until SB-2152). Leaderboards first, then the Power Rating
    (SB-1809) for whoever canSeePowerRating allows. The sub-nav stays hidden
    while there is one entry.
  -->
  <div data-testid="ranking-view">
    <nav
      v-if="subTabs.length > 1"
      class="flex flex-wrap gap-2 mb-4"
      aria-label="Rating views"
      data-testid="ranking-subnav"
    >
      <button
        v-for="tab in subTabs"
        :key="tab.id"
        type="button"
        @click="activeSubTab = tab.id"
        :class="[
          'px-4 py-2 text-sm rounded-lg font-medium transition-colors',
          activeSubTab === tab.id
            ? 'bg-brand-500 text-white shadow-sm'
            : 'bg-surface-alt text-fg-muted hover:bg-line',
        ]"
      >
        {{ tab.name }}
        <span
          v-if="tab.preview"
          class="ml-1 inline-block rounded px-1.5 py-0.5 align-[1px] text-[10px] font-semibold uppercase tracking-wide bg-accent-100 text-accent-800 dark:bg-accent-900/40 dark:text-accent-200"
          data-testid="power-rating-preview-chip"
          >Preview</span
        >
      </button>
    </nav>
    <!-- SB-1803: announce the Power Rating (SB-1784) before it ships. Wording
         promises only what the approved design commits to. Once it is public
         the same spot invites people to it (SB-2149). Neither shows on the
         Power Rating sub-tab itself. -->
    <aside
      v-if="activeSubTab !== 'power-rating' && isPublic"
      class="mb-4 flex flex-wrap items-center gap-x-3 gap-y-2 rounded-lg border border-brand-200 bg-brand-50 px-3 py-2 text-sm text-fg dark:border-brand-500/30 dark:bg-brand-500/15"
      data-testid="power-rating-launch"
    >
      <p class="flex-1 min-w-[14rem]">
        <span
          class="mr-1.5 inline-block rounded px-1.5 py-0.5 align-[1px] text-[10px] font-semibold uppercase tracking-wide bg-accent-100 text-accent-800 dark:bg-accent-900/40 dark:text-accent-200"
          >New</span
        >
        <strong class="font-semibold">Power Rating.</strong>
        One rating for every Homegrown team from U15 to U19 and every pro
        academy from U16 to U19, built from League, Flex and MLS NEXT Fest
        results and the strength of every opponent. See where your team stands.
      </p>
      <button
        type="button"
        class="shrink-0 rounded-lg bg-brand-500 px-3 py-1.5 text-sm font-medium text-white shadow-sm hover:bg-brand-600"
        data-testid="power-rating-launch-open"
        @click="activeSubTab = 'power-rating'"
      >
        See the Power Rating →
      </button>
    </aside>
    <aside
      v-else-if="activeSubTab !== 'power-rating'"
      class="mb-4 rounded-lg border border-line bg-card px-3 py-2 text-sm text-fg"
      data-testid="power-rating-coming-soon"
    >
      <p>
        <span
          class="mr-1.5 inline-block rounded px-1.5 py-0.5 align-[1px] text-[10px] font-semibold uppercase tracking-wide bg-accent-100 text-accent-800 dark:bg-accent-900/40 dark:text-accent-200"
          >Coming soon</span
        >
        <strong class="font-semibold">Power Rating.</strong>
        One rating for every Homegrown team from U15 to U19, built from results
        and opponent strength. It appears once MLS NEXT Fest results connect the
        conferences.
      </p>
    </aside>
    <LeaderboardsPanel
      v-if="activeSubTab === 'leaderboards'"
      :initial-age-group="initialAgeGroup"
      :initial-league="initialLeague"
      @navigate-to-team="$emit('navigate-to-team', $event)"
    />
    <PowerRatingPanel
      v-else-if="activeSubTab === 'power-rating'"
      @navigate-to-team="$emit('navigate-to-team', $event)"
    />
  </div>
</template>

<script setup>
import { computed, ref, watch } from 'vue';
import { useAuthStore } from '@/stores/auth';
import LeaderboardsPanel from './LeaderboardsPanel.vue';
import PowerRatingPanel from './PowerRatingPanel.vue';

const props = defineProps({
  // From a `/rating?age=&league=` link (SB-1933), for the Leaderboards.
  initialAgeGroup: { type: String, default: null },
  initialLeague: { type: String, default: null },
  // The launch gate below; a prop only so tests can render both states.
  powerRatingPublic: { type: Boolean, default: undefined },
});
defineEmits(['navigate-to-team']);

// Launch gate (SB-1809). Public since SB-2150, after the Fest backtest
// (SB-1806): every signed-in viewer of the Ranking tab gets the sub-tab,
// without the Preview chip, and the launch banner (SB-2149). Setting it back
// to false returns the admin-only preview and the "Coming soon" note.
const POWER_RATING_PUBLIC = true;
const isPublic = computed(() => props.powerRatingPublic ?? POWER_RATING_PUBLIC);

const authStore = useAuthStore();
const canSeePowerRating = computed(
  () => isPublic.value || Boolean(authStore.isAdmin?.value)
);

const subTabs = computed(() => [
  { id: 'leaderboards', name: 'Leaderboards' },
  ...(canSeePowerRating.value
    ? [
        {
          id: 'power-rating',
          name: 'Power Rating',
          preview: !isPublic.value,
        },
      ]
    : []),
]);
const activeSubTab = ref('leaderboards');

// Signing out of admin mid-view must not leave a hidden panel on screen.
watch(subTabs, tabs => {
  if (!tabs.some(t => t.id === activeSubTab.value)) {
    activeSubTab.value = tabs[0].id;
  }
});
</script>
