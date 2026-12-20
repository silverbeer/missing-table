<template>
  <div class="match-preview bg-card border border-line rounded-xl p-3 sm:p-5">
    <EmptyState
      v-if="loading && !scoutingTab"
      role="status"
      data-testid="preview-loading"
      >Loading match preview...</EmptyState
    >
    <EmptyState
      v-else-if="error && !scoutingTab"
      role="alert"
      data-testid="preview-error"
    >
      {{ error }}
      <template #actions>
        <AppButton @click="fetchPreview">Retry</AppButton>
      </template>
    </EmptyState>

    <!-- Content -->
    <div v-else-if="preview || scoutingTab" data-testid="preview-content">
      <!-- Tab bar. Left out of the copied scoreboard (SB-2109). -->
      <div
        class="mb-4"
        data-html2canvas-ignore="true"
        data-testid="preview-tab-bar"
      >
        <AppTabs
          :model-value="activeTab"
          :tabs="tabs"
          label="Match preview sections"
          @update:model-value="pickTab"
        >
          <template #tab="{ tab }">
            {{ tab.label }}
            <span
              v-if="tab.count !== null"
              class="ml-1 rounded-full bg-surface-alt px-1.5 py-0.5 text-xs text-fg-muted"
              >{{ tab.count }}</span
            >
          </template>
        </AppTabs>
      </div>

      <!-- ── Scouting (SB-1782) ── -->
      <div v-if="activeTab === 'scouting'" data-testid="tab-panel-scouting">
        <EmptyState
          v-if="matchupLoading"
          role="status"
          data-testid="scouting-loading"
          >Loading scouting report...</EmptyState
        >
        <EmptyState
          v-else-if="matchupError || !matchup"
          role="alert"
          data-testid="scouting-error"
        >
          {{ matchupError || 'The scouting report is unavailable.' }}
          <template #actions>
            <AppButton data-testid="scouting-retry" @click="fetchMatchup"
              >Retry</AppButton
            >
          </template>
        </EmptyState>
        <EmptyState v-else-if="scoutingEmpty" data-testid="scouting-empty"
          >No results tracked for either team this season.</EmptyState
        >
        <ScoutingHeadToHead
          v-else
          :home="matchup.home"
          :away="matchup.away"
          :homeTeamName="homeTeamName"
          :awayTeamName="awayTeamName"
        />
      </div>

      <!-- ── Lineups (SB-1915): the parent's slot ── -->
      <div v-else-if="activeTab === 'lineup'" data-testid="tab-panel-lineup">
        <slot name="lineup" />
      </div>

      <!-- The preview's own tabs, while it loads or after it failed -->
      <EmptyState
        v-else-if="loading || error || !preview"
        :role="loading ? 'status' : 'alert'"
        :data-testid="loading ? 'preview-loading' : 'preview-error'"
      >
        {{ loading ? 'Loading match preview...' : error }}
        <template v-if="!loading" #actions>
          <AppButton @click="fetchPreview">Retry</AppButton>
        </template>
      </EmptyState>

      <div v-else-if="activeTab === 'form'" data-testid="tab-panel-form">
        <EmptyState
          v-if="
            preview.home_team_recent.length === 0 &&
            preview.away_team_recent.length === 0
          "
          data-testid="form-empty"
          >No recent form data available.</EmptyState
        >
        <div v-else class="grid grid-cols-1 sm:grid-cols-2 gap-3">
          <RecentForm
            v-for="side in formSides"
            :key="side.side"
            v-bind="side"
          />
        </div>
      </div>

      <div v-else-if="activeTab === 'common'" data-testid="tab-panel-common">
        <CommonOpponents
          :opponents="preview.common_opponents"
          :home-team-id="homeTeamId"
          :home-team-name="homeTeamName"
          :away-team-id="awayTeamId"
          :away-team-name="awayTeamName"
        />
      </div>

      <div v-else-if="activeTab === 'h2h'" data-testid="tab-panel-h2h">
        <HeadToHead
          :matches="preview.head_to_head"
          :home-team-id="homeTeamId"
          :home-team-name="homeTeamName"
          :away-team-name="awayTeamName"
        />
      </div>
    </div>
  </div>
</template>

<script setup>
import { ref, computed, watch, onMounted } from 'vue';
import { useAuthStore } from '@/stores/auth';
import { getApiBaseUrl } from '@/config/api';
import CommonOpponents from './match/CommonOpponents.vue';
import HeadToHead from './match/HeadToHead.vue';
import RecentForm from './match/RecentForm.vue';
import ScoutingHeadToHead from './match/ScoutingHeadToHead.vue';
import AppButton from './ui/AppButton.vue';
import AppTabs from './ui/AppTabs.vue';
import EmptyState from './ui/EmptyState.vue';

// ─── Props ────────────────────────────────────────────────────────────────────

const props = defineProps({
  homeTeamId: { type: Number, required: true },
  homeTeamName: { type: String, default: 'Home Team' },
  awayTeamId: { type: Number, required: true },
  awayTeamName: { type: String, default: 'Away Team' },
  /** Season ID scopes "recent form" and "common opponents". Null = all seasons. */
  seasonId: { type: Number, default: null },
  /** Optional: narrow to a specific age group */
  ageGroupId: { type: Number, default: null },
  /** How many recent matches to fetch per team */
  recentCount: { type: Number, default: 5 },
  /**
   * The previewed match's competition. A League or Flex match shows League
   * and Flex form only; the server decides which types qualify (SB-1346).
   */
  matchTypeId: { type: Number, default: null },
  /** The previewed match; with tournamentId, the matchup is read too (SB-1782). */
  matchId: { type: Number, default: null },
  /** Set for a tournament match: the Scouting tab leads, and is read. */
  tournamentId: { type: Number, default: null },
  // Show a Lineups tab; its content is the `lineup` slot (SB-1915).
  lineupTab: { type: Boolean, default: false },
});

// ─── State ────────────────────────────────────────────────────────────────────

const authStore = useAuthStore();
const preview = ref(null);
const loading = ref(false);
const error = ref(null);
const activeTab = ref('form');
const matchup = ref(null);
const matchupLoading = ref(false);
const matchupError = ref(null);
// Once the user picks a tab, a late response never moves them.
const userPicked = ref(false);

function pickTab(id) {
  userPicked.value = true;
  activeTab.value = id;
}

// The API refused the matchup (4xx: a past-season match, say). Not a blip, so
// no retry: the Scouting tab goes and the usual tab choice applies.
const matchupRefused = ref(false);

// Bumped on every read, so a late answer for a previous match is dropped.
let previewSeq = 0;
// Each team's own season age when it is not the match's (SB-1908): a pro
// academy's U15 side plays its league at U16. Learned from the matchup.
const sideAges = ref({ home: null, away: null });
let matchupSeq = 0;

/**
 * Scouting leads for a tournament match: Fest teams come from different
 * conferences, so Common Opponents and Head-to-Head are mostly empty. It shows
 * from the start, loading or failed. A league match keeps the old tabs and
 * never reads the matchup.
 */
const scoutingTab = computed(
  () =>
    props.matchId != null && props.tournamentId != null && !matchupRefused.value
);

const sideHasNoData = side =>
  !!side?.dossier && !side.dossier.error && side.dossier.totals == null;

const scoutingEmpty = computed(
  () => sideHasNoData(matchup.value?.home) && sideHasNoData(matchup.value?.away)
);

// ─── Tabs ────────────────────────────────────────────────────────────────────

/**
 * Only tabs that actually hold something (SB-892).
 *
 * These used to render with a literal `0` badge, so two of the three tabs
 * advertised their own emptiness and invited a click that led nowhere. A tab
 * with no rows is not a tab.
 *
 * Recent Form always shows: it is the default view, and it has its own
 * per-team empty states rather than a single empty tab.
 */
const tabs = computed(() => {
  const commonCount = preview.value?.common_opponents?.length ?? 0;
  const h2hCount = preview.value?.head_to_head?.length ?? 0;
  const out = [];
  if (scoutingTab.value) {
    out.push({ id: 'scouting', label: 'Scouting', count: null });
  }
  out.push({ id: 'form', label: 'Recent Form', count: null });
  if (commonCount > 0) {
    out.push({ id: 'common', label: 'Common Opponents', count: commonCount });
  }
  if (h2hCount > 0) {
    out.push({ id: 'h2h', label: 'Head-to-Head', count: h2hCount });
  }
  // Starting lineups (SB-1915): the parent decides who sees it — managers
  // always, everyone else only once a lineup is set — and fills the panel.
  if (props.lineupTab) {
    out.push({ id: 'lineup', label: 'Lineups', count: null });
  }
  return out;
});

// If the active tab disappears (a reload returns no common opponents, say),
// fall back to Recent Form rather than rendering an empty panel.
watch(tabs, list => {
  if (!list.some(t => t.id === activeTab.value)) activeTab.value = 'form';
});

// ─── Recent form, one column a side ──────────────────────────────────────────

const formSides = computed(() => {
  const p = preview.value;
  const qop = p.has_qop_data;
  return [
    {
      side: 'home',
      teamId: props.homeTeamId,
      teamName: props.homeTeamName,
      matches: p.home_team_recent,
      seasonAge: sideAges.value.home?.name,
      qopRank: qop ? p.home_qop_rank : null,
      qopRankChange: p.home_qop_rank_change,
    },
    {
      side: 'away',
      teamId: props.awayTeamId,
      teamName: props.awayTeamName,
      matches: p.away_team_recent,
      seasonAge: sideAges.value.away?.name,
      qopRank: qop ? p.away_qop_rank : null,
      qopRankChange: p.away_qop_rank_change,
    },
  ];
});

// ─── Data fetching ───────────────────────────────────────────────────────────

/** The tab with the most content: Recent Form, else Common Opponents, else Head-to-Head. */
function autoTab() {
  if (!preview.value) {
    activeTab.value = 'form';
    return;
  }
  const { home_team_recent, away_team_recent, common_opponents } =
    preview.value;
  if (home_team_recent.length > 0 || away_team_recent.length > 0) {
    activeTab.value = 'form';
  } else if (common_opponents.length > 0) {
    activeTab.value = 'common';
  } else {
    activeTab.value = 'h2h';
  }
}

async function fetchPreview() {
  const seq = ++previewSeq;
  loading.value = true;
  error.value = null;
  try {
    const params = new URLSearchParams();
    if (props.seasonId) params.set('season_id', props.seasonId);
    if (props.ageGroupId) params.set('age_group_id', props.ageGroupId);
    params.set('recent_count', props.recentCount);
    if (props.matchTypeId) params.set('match_type_id', props.matchTypeId);
    if (sideAges.value.home) {
      params.set('home_age_group_id', sideAges.value.home.id);
    }
    if (sideAges.value.away) {
      params.set('away_age_group_id', sideAges.value.away.id);
    }

    const url = `${getApiBaseUrl()}/api/matches/preview/${props.homeTeamId}/${props.awayTeamId}?${params}`;
    const data = await authStore.apiRequest(url);
    if (seq !== previewSeq) return; // a previous match's answer
    // Normalize to guarantee expected arrays are always present
    preview.value = {
      home_team_id: data?.home_team_id ?? props.homeTeamId,
      away_team_id: data?.away_team_id ?? props.awayTeamId,
      home_team_recent: Array.isArray(data?.home_team_recent)
        ? data.home_team_recent
        : [],
      away_team_recent: Array.isArray(data?.away_team_recent)
        ? data.away_team_recent
        : [],
      common_opponents: Array.isArray(data?.common_opponents)
        ? data.common_opponents
        : [],
      head_to_head: Array.isArray(data?.head_to_head) ? data.head_to_head : [],
      has_qop_data: data?.has_qop_data ?? false,
      home_qop_rank: data?.home_qop_rank ?? null,
      home_qop_rank_change: data?.home_qop_rank_change ?? null,
      away_qop_rank: data?.away_qop_rank ?? null,
      away_qop_rank_change: data?.away_qop_rank_change ?? null,
    };

    // The user's pick, or a leading Scouting tab, stands.
    if (!userPicked.value && !scoutingTab.value) autoTab();
  } catch (err) {
    if (seq !== previewSeq) return;
    error.value = err.message || 'Failed to load match preview';
  } finally {
    if (seq === previewSeq) loading.value = false;
  }
}

async function fetchMatchup() {
  const seq = ++matchupSeq;
  if (!scoutingTab.value) {
    matchup.value = null;
    matchupLoading.value = false;
    return;
  }
  matchupLoading.value = true;
  matchupError.value = null;
  try {
    const url = `${getApiBaseUrl()}/api/matches/${props.matchId}/matchup`;
    const data = await authStore.apiRequest(url);
    if (seq !== matchupSeq) return; // a previous match's answer
    matchup.value = data;
    // A team measured at another age than the bracket: read its form there.
    const ages = { home: ownAge(data?.home), away: ownAge(data?.away) };
    if (ages.home || ages.away) {
      sideAges.value = ages;
      fetchPreview();
    }
  } catch (err) {
    if (seq !== matchupSeq) return;
    matchup.value = null;
    if (err?.status >= 400 && err?.status < 500) {
      matchupRefused.value = true;
      if (!userPicked.value) autoTab();
    } else {
      matchupError.value = 'The scouting report is unavailable right now.';
    }
  } finally {
    if (seq === matchupSeq) matchupLoading.value = false;
  }
}

/** A side's season age, only when its dossier says it differs from the match's. */
function ownAge(side) {
  const d = side?.dossier;
  if (!props.ageGroupId) return null; // no match age to differ from
  const age = d && !d.error ? d.age_group : null;
  return age?.id != null && age.id !== props.ageGroupId ? age : null;
}

/** Both reads at once; each owns its loading and error, so one never blanks the other. */
function fetchAll() {
  // A new match: nothing of the last one may show, or decide this one's tabs.
  userPicked.value = false;
  preview.value = null;
  error.value = null;
  matchup.value = null;
  matchupError.value = null;
  matchupRefused.value = false;
  sideAges.value = { home: null, away: null };
  activeTab.value = scoutingTab.value ? 'scouting' : 'form';
  return Promise.allSettled([fetchPreview(), fetchMatchup()]);
}

// Refetch when key props change
watch(
  () => [
    props.homeTeamId,
    props.awayTeamId,
    props.seasonId,
    props.ageGroupId,
    props.matchTypeId,
    props.matchId,
    props.tournamentId,
  ],
  () => fetchAll(),
  { immediate: false }
);

onMounted(fetchAll);
</script>
