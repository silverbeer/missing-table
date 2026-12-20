<template>
  <div
    :class="
      viewMode === 'bracket' || viewMode === 'standings'
        ? 'max-w-7xl mx-auto'
        : '-mx-2 sm:mx-auto max-w-5xl'
    "
  >
    <EmptyState v-if="loading" role="status">Loading tournaments…</EmptyState>
    <EmptyState v-else-if="error" role="alert">{{ error }}</EmptyState>

    <template v-else>
      <!-- Season selector: always visible so the user can switch seasons even
           when the selected season has no tournaments. -->
      <div v-if="seasons.length > 0" class="mb-3 sm:mb-6 max-w-xs">
        <label
          for="tournament-season"
          class="block text-sm font-medium text-fg mb-1"
          >Season</label
        >
        <AppSelect
          id="tournament-season"
          v-model="selectedSeasonId"
          class="w-full"
          data-testid="tournament-season-select"
        >
          <option v-for="season in seasons" :key="season.id" :value="season.id">
            {{ season.name }} ({{ formatSeasonDates(season) }})
          </option>
        </AppSelect>
      </div>

      <!-- No tournaments in the selected season -->
      <EmptyState
        v-if="tournaments.length === 0"
        title="No tournaments this season"
      >
        <p>Try another season, or check back soon for upcoming events.</p>
        <p
          v-if="indexNotice"
          class="mt-3"
          data-testid="tournament-index-notice"
        >
          {{ indexNotice }}
        </p>
      </EmptyState>

      <!-- Season index (SB-1767): one card per tournament. -->
      <TournamentIndex
        v-else-if="selectedId == null"
        :tournaments="tournaments"
        :notice="indexNotice"
        @open="openTournament"
      />

      <template v-else>
        <!-- Back to the index, and a compact switcher between this season's
             tournaments when there is more than one. -->
        <div class="mb-3 sm:mb-6 flex items-center gap-2 min-w-0">
          <AppButton
            variant="quiet"
            class="shrink-0"
            data-testid="tournament-back-to-index"
            @click="backToIndex"
            >← All tournaments</AppButton
          >
          <div
            v-if="tournaments.length > 1"
            class="flex gap-2 overflow-x-auto min-w-0 p-0.5"
            data-testid="tournament-switcher"
          >
            <AppChip
              v-for="t in tournaments"
              :key="t.id"
              class="shrink-0 whitespace-nowrap"
              :selected="selectedId === t.id"
              :aria-current="selectedId === t.id ? 'page' : undefined"
              @click="openTournament(t.id)"
              >{{ t.name }}</AppChip
            >
          </div>
        </div>

        <!-- Tournament detail -->
        <div v-if="selected">
          <!-- Hero card: says where the tournament is in its own life before
               it says what is in it. -->
          <TournamentHeroCard
            :tournament="selected"
            :matches="selected.matches || []"
            :total-matches="isLargeTournament ? selected.match_count : null"
            :my-club-id="myClubId"
            :my-team-id="myTeamId"
            :stage-label="stageLabel"
            @select-match="viewMatch"
          >
            <template #actions>
              <AppSegmented
                v-if="viewOptions.length > 1"
                label="View"
                class="shrink-0"
                :options="viewOptions"
                :model-value="viewMode"
                data-testid="tournament-view-toggle"
                @update:model-value="setViewMode"
              />
            </template>
          </TournamentHeroCard>
          <!-- Follow your team (SB-1921): a selected team's Follow button,
               or a nudge to find yours. -->
          <TournamentFollowPrompt
            v-if="isLargeTournament && viewMode === 'list' && !matchesLoading"
            :tournament-id="selected.id"
            :team="teamMode ? selectedTeam : null"
            :age-group-id="teamMode ? selectedAgeGroupId : null"
            :age-name="teamMode ? teamAgeName : ''"
          />
          <!-- Large tournament: day strip and filters, pinned while the list
               scrolls (SB-1865). Compact on a phone — one row of days, the
               league toggle, then a Filters button, the active choices and
               the team search (SB-1870). A team's schedule swaps all of it
               for one clearable chip. -->
          <!-- Club Day (SB-1953): one club's day across every age and stage,
               in place of the filters and the list. -->
          <TournamentClubDay
            v-if="clubView && viewMode === 'list' && !matchesLoading"
            :tournament-id="selected.id"
            :location="selected.location || null"
            :club="clubView.club"
            :day="clubView.day"
            :days="filterDays"
            :today="tournamentToday"
            @close="onCloseClubDay"
            @update:day="onClubDay"
            @select-match="viewMatch"
          />
          <div
            v-if="
              isLargeTournament &&
              viewMode === 'list' &&
              !matchesLoading &&
              !clubView
            "
            class="sticky top-0 z-sticky -mx-2 sm:-mx-4 px-2 sm:px-4 pt-1 pb-2 mb-3 bg-card border-b border-line shadow-[0_6px_12px_-10px_rgba(0,0,0,0.35)] space-y-1.5"
            data-testid="tournament-sticky-bar"
          >
            <TeamBar
              v-if="teamMode"
              :tournament-id="selected.id"
              :team="selectedTeam"
              :label="teamChipText"
              :ages="teamAges"
              :age-group-id="selectedAgeGroupId"
              :club="selectedTeamClub"
              @clear="onClearTeam"
              @update:age-group-id="onTeamAge"
              @club-day="onOpenClubDay($event)"
              @select-team="onTeam"
            />
            <template v-else>
              <TournamentDayStrip
                v-if="showDayStrip"
                :days="filterDays"
                :selected="selectedDay"
                :today="tournamentToday"
                @update:day="onDay"
              />
              <div
                class="flex flex-wrap items-center gap-x-2 gap-y-1.5 min-w-0"
              >
                <TournamentLeagueToggle
                  class="order-1"
                  :leagues="filterLeagues"
                  :selected="selectedLeague"
                  :all-count="leagueAllCount"
                  @update:league="onLeague"
                />
                <TournamentFilters
                  class="order-2 sm:order-3 flex-1 sm:basis-full"
                  :age-groups="filterAgeGroups"
                  :selected-age-group-id="viewedAgeGroupId"
                  :groups="filterGroups"
                  :selected-group="selectedGroupKey"
                  :selected-group-stage="selectedGroupStage"
                  :conferences="filterConferences"
                  :selected-conference-id="selectedConferenceId"
                  :unplaced="filterUnplaced"
                  :selected-league="selectedLeague"
                  :stages="filterStages"
                  :selected-stage="selectedStage"
                  :unstaged-count="filterUnstagedCount"
                  :day-mode="dayMode"
                  @update:age-group="onAge"
                  @update:group="onGroup"
                  @update:conference="onConference"
                  @update:stage="onStage"
                />
                <TournamentTeamSearch
                  class="order-3 sm:order-2 shrink-0 sm:ml-auto"
                  :tournament-id="selected.id"
                  @select="onTeam"
                />
              </div>
            </template>
          </div>
          <!-- Tournament Match of the Day (SB-1560): the pick for the day
               being viewed — the day chip, else today (SB-1929), for the
               age group being viewed (SB-1750). All Ages stacks one banner
               per age group. No pick renders nothing. Not on the Bracket or
               Conferences views (SB-2000): the stack pushed them off screen,
               and the bracket marks the pick on its own card. -->
          <TournamentMotdBanner
            v-for="entry in motdBannersShown ? viewedMotds : []"
            :key="entry.key"
            :pick="entry.pick"
            :live-match="entry.liveMatch"
            :day-label="motd.dayLabel.value"
            @select-match="viewMatch"
            :can-share="isSignedIn"
            @share="shareMatch"
          />
          <MatchesSkeleton v-if="matchesLoading" />

          <template
            v-else-if="selected.matches && viewMode === 'list' && !clubView"
          >
            <!-- Age group filter -->
            <div
              v-if="!isLargeTournament && availableAgeGroups.length > 1"
              class="mb-4 flex flex-wrap gap-2"
              role="group"
              aria-label="Age group"
            >
              <AppChip
                v-for="ag in [
                  { id: null, name: 'All Ages' },
                  ...availableAgeGroups,
                ]"
                :key="ag.id ?? 'all'"
                :selected="ageGroupFilter === ag.id"
                @click="ageGroupFilter = ag.id"
                >{{ ag.name }}</AppChip
              >
            </div>

            <!-- Team filter: only earns its row once the list is long enough
                 to need filtering. The match count lives in the hero card. -->
            <div
              v-if="showTeamFilter"
              class="mb-4 flex flex-wrap items-center gap-3"
            >
              <input
                v-model="teamFilter"
                type="text"
                placeholder="Filter by team…"
                aria-label="Filter by team"
                class="min-h-[44px] w-full rounded-lg border-line bg-card px-3 text-sm text-fg focus:border-brand-400 focus:ring-brand-400 sm:w-48"
              />
              <span class="text-sm text-fg-muted"
                >{{ filteredMatches.length }} match{{
                  filteredMatches.length !== 1 ? 'es' : ''
                }}</span
              >
              <AppButton
                v-if="teamFilter || ageGroupFilter"
                variant="quiet"
                @click="
                  teamFilter = '';
                  ageGroupFilter = null;
                "
                >clear all</AppButton
              >
            </div>
            <!-- Age filter is on but the team input is hidden: still offer a
                 way back to the unfiltered list. -->
            <div v-else-if="ageGroupFilter" class="mb-4">
              <AppButton variant="quiet" @click="ageGroupFilter = null"
                >clear filter</AppButton
              >
            </div>

            <!-- Large tournament: the page for the current filters is on its
                 way, failed, or is genuinely empty. Empty is said in words —
                 a spinner would promise matches that are not coming. -->
            <template v-if="isLargeTournament">
              <MatchesSkeleton
                v-if="pageLoading"
                :count="6"
                data-testid="tournament-page-loading"
              />
              <EmptyState
                v-else-if="pageError && selected.matches.length === 0"
                role="alert"
                data-testid="tournament-page-error"
              >
                {{ pageError }}
                <template #actions
                  ><AppButton @click="reloadPage"
                    >Try again</AppButton
                  ></template
                >
              </EmptyState>
              <EmptyState
                v-else-if="selected.matches.length === 0"
                data-testid="tournament-page-empty-state"
              >
                <p data-testid="tournament-page-empty">{{ largeEmptyText }}</p>
                <div
                  v-if="emptyActions.length > 0"
                  class="mt-4 flex flex-wrap justify-center gap-2"
                >
                  <AppButton
                    v-for="action in emptyActions"
                    :key="action.key"
                    :data-testid="`tournament-empty-${action.key}`"
                    @click="action.run"
                    >{{ action.label }}</AppButton
                  >
                </div>
              </EmptyState>
            </template>
            <!-- No matches -->
            <EmptyState v-else-if="selected.matches.length === 0"
              >No matches entered yet.</EmptyState
            >
            <!-- Matches exist, but the current filter hides all of them. This
                 is a filter result, not an empty tournament — say so. -->
            <EmptyState v-else-if="filteredMatches.length === 0"
              >No matches match this filter.</EmptyState
            >

            <!-- One day of a large tournament (SB-1865): the day's matches
                 under kickoff time-slot headers, in venue time. -->
            <template v-if="dayMode && !pageLoading">
              <div
                v-if="selected.matches.length > 0"
                class="flex items-baseline justify-between gap-3 mb-2 px-0.5"
                data-testid="tournament-day-heading"
              >
                <h3 class="text-sm font-bold text-fg">
                  {{ selectedDayLong }}
                  <span
                    v-if="relativeDay(selectedDay)"
                    class="text-accent-600 dark:text-accent-400"
                    >· {{ relativeDay(selectedDay) }}</span
                  >
                </h3>
                <span class="flex items-center gap-2 shrink-0">
                  <span
                    v-if="zoneLabel"
                    class="text-xs text-fg-muted"
                    data-testid="tournament-zone-note"
                    >Times {{ zoneLabel }}</span
                  >
                  <!-- A conference's day, to the Story (SB-2102): once age
                       group, stage and conference are all chosen. -->
                  <ConferenceDayPost
                    v-if="
                      viewedAgeGroupId &&
                      selectedStage &&
                      selectedConferenceId != null
                    "
                    :tournament-id="selected.id"
                    :age-group-id="Number(viewedAgeGroupId)"
                    :stage="selectedStage"
                    :conference-id="Number(selectedConferenceId)"
                    :date="selectedDay"
                  />
                </span>
              </div>
              <MatchBand
                v-for="slot in timeSlots"
                :key="slot.key"
                class="mb-4"
                :matches="slot.matches"
                :row-props="slotRow(slot)"
                :aria-label="
                  slot.label
                    ? `Kick-off ${slot.label}`
                    : 'Kick-off time to be decided'
                "
                data-testid="tournament-time-slot"
                @select="viewMatch"
                @save="scoring.save"
              >
                <template #label>
                  <span
                    class="text-xs font-bold uppercase tracking-wider text-fg tabular-nums"
                    data-testid="tournament-time-slot-label"
                    >{{ slot.label || 'Time TBD' }}</span
                  >
                </template>
                <!-- Every match here shares one tag: said once, here. -->
                <template v-if="slot.sharedGroup" #tag>
                  <TournamentChip
                    variant="group"
                    class="max-w-[45%] shrink-0 truncate"
                    data-testid="tournament-time-slot-group"
                    >{{ slot.sharedGroup }}</TournamentChip
                  >
                </template>
              </MatchBand>
            </template>

            <!-- One team's whole tournament (SB-1870): every day it plays,
                 under day headers, kickoffs in venue time. -->
            <template v-if="teamMode && !pageLoading">
              <div
                v-if="selected.matches.length > 0"
                class="flex flex-wrap items-baseline justify-between gap-x-3 gap-y-0.5 mb-2 px-0.5"
                data-testid="tournament-team-heading"
              >
                <h3 class="text-sm font-bold text-fg min-w-0">
                  {{ teamChipText }} schedule
                </h3>
                <span
                  v-if="zoneLabel"
                  class="text-xs text-fg-muted shrink-0"
                  data-testid="tournament-zone-note"
                  >Times {{ zoneLabel }}</span
                >
              </div>
              <MatchBand
                v-for="day in teamDays"
                :key="day.date ?? 'undated'"
                class="mb-4"
                :date="day.date"
                :matches="day.matches"
                :row-props="teamRow"
                :aria-label="formatDayBand(day.date)"
                data-testid="tournament-team-day"
                @select="viewMatch"
                @save="scoring.save"
              />
            </template>

            <!-- Group stage / Showcase / Knockout / Placement finals /
                 Consolation / Matches, each grouped by day. -->
            <div
              v-for="section in dayMode || teamMode ? [] : listSections"
              :key="section.key"
              class="mb-6"
              data-testid="tournament-section"
            >
              <h3
                class="text-xs font-semibold text-fg-muted uppercase tracking-wider mb-2"
              >
                <!-- Phones get the short round label (SB-1875); the full
                     heading stays for screen readers. -->
                <span
                  data-testid="tournament-section-title"
                  :class="section.shortTitle ? 'sr-only sm:not-sr-only' : ''"
                  >{{ section.title }}</span
                >
                <span
                  v-if="section.shortTitle"
                  class="sm:hidden"
                  aria-hidden="true"
                  >{{ section.shortTitle }}</span
                >
              </h3>

              <MatchBand
                v-for="day in section.days"
                :key="`${section.key}-${day.date ?? 'undated'}`"
                class="mb-3 last:mb-0"
                :date="day.date"
                :matches="day.matches"
                :row-props="sectionRow(section)"
                @select="viewMatch"
                @save="scoring.save"
              />
            </div>

            <!-- Large tournament: how much of the filtered list is on screen,
                 and the next page. No count is shown until the server has
                 given one. -->
            <div
              v-if="isLargeTournament && selected.matches.length > 0"
              class="mt-2 mb-6 flex flex-wrap items-center justify-center gap-3 text-sm text-fg-muted"
              data-testid="tournament-page-footer"
            >
              <span v-if="filteredTotal != null" data-testid="tournament-shown">
                Showing {{ selected.matches.length }} of {{ filteredTotal }}
                {{ filteredTotal === 1 ? 'match' : 'matches' }}
              </span>
              <span v-if="pageError" data-testid="tournament-more-error">{{
                pageError
              }}</span>
              <AppButton
                v-if="hasMoreMatches"
                :disabled="loadingMore"
                data-testid="tournament-load-more"
                @click="loadMore"
                >{{ loadingMore ? 'Loading…' : 'Load more' }}</AppButton
              >
            </div>
          </template>
          <!-- ── Bracket view ── -->
          <!-- ── Large tournament: one bracket at a time (SB-1986) ── -->
          <TournamentLargeBracket
            v-else-if="isLargeTournament && viewMode === 'bracket'"
            :key="`bracket-${selected.id}`"
            :tournament-id="selected.id"
            :age-groups="filterAgeGroups || []"
            :initial-age-group-id="viewedAgeGroupId"
            :my-team-id="myTeamId"
            :motd-match-ids="motdMatchIds"
            :tournament-name="selected.name"
            @select-match="viewMatch"
          />
          <template v-else-if="selected.matches && viewMode === 'bracket'">
            <RoundPicker
              v-model:age-group-id="bracketAgeGroupId"
              v-model:group="bracketGroup"
              :tournament-id="selected.id"
              :age-groups="bracket.ageGroups.value"
              :groups="bracket.groups.value"
            />
            <TournamentBracket
              :matches="bracket.matches.value"
              :motd-match-ids="motdMatchIds"
              @match-click="viewMatch"
            />
          </template>

          <!-- ── Standings view ── -->
          <template v-else-if="selected.matches && viewMode === 'standings'">
            <RoundPicker
              v-model:age-group-id="standingsAgeGroupId"
              v-model:group="standingsGroup"
              :tournament-id="selected.id"
              :age-groups="standings.ageGroups.value"
              :groups="standings.groups.value"
              :min-age-groups="2"
              test-prefix="standings-"
            />
            <TournamentStandings :matches="standings.matches.value" />
          </template>

          <!-- ── Conferences view (SB-1971) ── -->
          <TournamentConferenceStandings
            v-else-if="viewMode === 'conferences'"
            :key="selected.id"
            :tournament-id="selected.id"
            :age-groups="filterAgeGroups || []"
            :initial-age-group-id="viewedAgeGroupId"
            :initial-league="selectedLeague"
            :my-team-id="myTeamId"
            :initial-conference-id="
              selectedConferenceId != null ? Number(selectedConferenceId) : null
            "
          />
        </div>
      </template>
    </template>
  </div>
</template>

<script setup>
import { computed, onMounted, onUnmounted, ref, unref, watch } from 'vue';
import { useRouter } from 'vue-router';
import { openMatch } from '../router';
import { useAuthStore } from '@/stores/auth';
import { getApiBaseUrl } from '../config/api';
import ConferenceDayPost from './ConferenceDayPost.vue';
import TournamentBracket from './TournamentBracket.vue';
import TournamentClubDay from './TournamentClubDay.vue';
import TournamentConferenceStandings from './TournamentConferenceStandings.vue';
import TournamentDayStrip from './TournamentDayStrip.vue';
import TournamentFilters from './TournamentFilters.vue';
import TournamentFollowPrompt from './TournamentFollowPrompt.vue';
import TournamentHeroCard from './TournamentHeroCard.vue';
import TournamentIndex from './TournamentIndex.vue';
import TournamentLargeBracket from './TournamentLargeBracket.vue';
import TournamentLeagueToggle from './TournamentLeagueToggle.vue';
import TournamentMotdBanner from './TournamentMotdBanner.vue';
import TournamentStandings from './TournamentStandings.vue';
import TournamentTeamSearch from './TournamentTeamSearch.vue';
import MatchBand from './tournament/MatchBand.vue';
import MatchesSkeleton from './tournament/MatchesSkeleton.vue';
import RoundPicker from './tournament/RoundPicker.vue';
import TeamBar from './tournament/TeamBar.vue';
import AppButton from './ui/AppButton.vue';
import AppChip from './ui/AppChip.vue';
import AppSegmented from './ui/AppSegmented.vue';
import AppSelect from './ui/AppSelect.vue';
import EmptyState from './ui/EmptyState.vue';
import TournamentChip from './ui/TournamentChip.vue';
import { useBracketFollows } from '../composables/useBracketFollows';
import { useFilterMemory } from '@/composables/useFilterMemory';
import { useInlineScoring } from '../composables/useInlineScoring';
import { useLiveRowSync } from '@/composables/useLiveRowSync';
import { useRoundPicker } from '../composables/useRoundPicker';
import { useSelectedTeam } from '../composables/useSelectedTeam';
import { useTabAddress } from '../composables/useTabAddress';
import {
  isLargeTournament as isLargeSummary,
  useTournamentMatches,
} from '../composables/useTournamentMatches';
import { useTournamentMotd } from '../composables/useTournamentMotd';
import {
  conferenceDisplayName,
  findGroupOption,
  formatDayLong,
  groupByTimeSlot,
  groupDisplayLabel,
  hasTournamentView,
  readTournamentQuery,
  rememberedTournamentView,
  tournamentQueryString,
  tournamentViewToRemember,
  venueTimeZone,
  zoneAbbreviation,
} from '../utils/tournamentDays';
import { tournamentPath } from '../utils/tournamentRoute';
import { BRACKET_ROUNDS, KNOCKOUT_ROUNDS } from '../utils/tournamentRounds';
import {
  byKickoffAsc,
  currentStageLabel,
  emptyListText,
  formatDayBand,
  tournamentListSections,
} from '../utils/tournamentSections';
import {
  compareByStatus,
  groupMatchesByDay,
  localDateKey,
  relativeDayLabel as relativeDay,
} from '../utils/tournamentStatus';

// Past this many matches the list is long enough that a team filter earns its
// row. Below it the input is larger than the thing it filters.
const TEAM_FILTER_THRESHOLD = 8;

const authStore = useAuthStore();
// The last view this viewer picked on a tournament page (SB-1905): this
// browser's copy and, signed in, the account's, like Table and Matches.
const viewMemory = useFilterMemory(
  'tournament',
  () => authStore.state?.profile?.id ?? authStore.state?.user?.id ?? null
);

const tournaments = ref([]);
const loading = ref(true);
const error = ref(null);

// ── season selector ──
// Tournaments are scoped to a season; the view defaults to the newest
// season and lets the user switch back to prior seasons (same idiom as
// the Table / Matches tabs).
const seasons = ref([]);
const selectedSeasonId = ref(null);

// How the matches are fetched — one detail call, or paged and filtered
// by the server for a large tournament — lives in the composable
// (SB-1749). `selected` is its tournament: the header plus whichever
// matches are loaded.
const tournamentMatches = useTournamentMatches();
const selectedId = ref(null);
const selected = tournamentMatches.tournament;
const matchesLoading = ref(false);
const isLargeTournament = tournamentMatches.isLarge;

const teamFilter = ref('');
// SB-1953: { club, day } while one club's day is open, else null.
const clubView = ref(null);
const ageGroupFilter = ref(null);

const selectedMatches = computed(() => selected.value?.matches ?? []);

// ── which view, and what it is showing ──
const viewMode = ref('list'); // 'list' | 'bracket' | 'standings' | 'conferences'

// The knockout bracket and the group tables each keep their own age group and
// group (SB-1750). "Championship" first, then by name.
const bracket = useRoundPicker(
  selectedMatches,
  m => BRACKET_ROUNDS.has(m.tournament_round),
  (a, b) =>
    (b === 'Championship') - (a === 'Championship') || a.localeCompare(b)
);
const standings = useRoundPicker(
  selectedMatches,
  m => m.tournament_round === 'group_stage' && !!m.tournament_group
);
const {
  isOffered: hasBracketRounds,
  ageGroupId: bracketAgeGroupId,
  group: bracketGroup,
} = bracket;
const {
  isOffered: hasStandingsRounds,
  ageGroupId: standingsAgeGroupId,
  group: standingsGroup,
} = standings;

// The age group on screen, in either mode: the server-side selection of a
// large tournament, the chip of a small one (null = All Ages). The
// bracket and standings views of a small tournament each keep their own
// age selection (SB-1750).
const viewedAgeGroupId = computed(() => {
  if (isLargeTournament.value) {
    return tournamentMatches.selectedAgeGroupId.value;
  }
  if (viewMode.value === 'bracket') return bracketAgeGroupId.value;
  if (viewMode.value === 'standings') return standingsAgeGroupId.value;
  return ageGroupFilter.value;
});

const router = useRouter();
// ── match details ──
// A page of their own at /matches/:id (SB-2171), drawn by App.vue over
// this tournament, so Back returns here. The MOTD banner's share opens
// the share sheet straight away (SB-1930), as from the MOTW strip.
const isSignedIn = computed(() => !!unref(authStore.isAuthenticated));
const BACK_LABEL = 'Back to tournament';
const viewMatch = match =>
  openMatch(router, match.id, { backLabel: BACK_LABEL });
const shareMatch = match =>
  openMatch(router, match.id, { share: true, backLabel: BACK_LABEL });

const formatSeasonDates = season => {
  if (!season?.start_date || !season?.end_date) return '';
  const startYear = new Date(season.start_date).getFullYear();
  const endYear = new Date(season.end_date).getFullYear();
  return `${startYear}-${endYear}`;
};

const fetchSeasons = async () => {
  try {
    const data = await authStore.apiRequest(`${getApiBaseUrl()}/api/seasons`, {
      method: 'GET',
    });
    // Newest first, so seasons[0] is the fallback default.
    const sorted = (data || []).sort(
      (a, b) => new Date(b.start_date) - new Date(a.start_date)
    );
    seasons.value = sorted;
    // Default to the admin-set current season, else newest.
    const current = sorted.find(s => s.is_current) || sorted[0];
    if (current && selectedSeasonId.value == null) {
      selectedSeasonId.value = current.id;
    }
  } catch (err) {
    // Seasons are a secondary filter; a failure here should not blank the
    // whole view. Fall back to the unfiltered tournament list (no season
    // selector) rather than surfacing a page-level error.
    console.error('Error fetching seasons:', err);
  }
};

// ── URLs (SB-1767) ──
// `/tournaments` is the season index, `/tournaments/<id>` one tournament.
// App.vue decides that a path opens this tab; this component decides
// index vs detail. Nothing here ever writes the page title or a preview
// tag: the title stays "Missing Table" whatever is open.
const indexNotice = ref(null);
// Async work outlives the component (tab switched, signed out) and must
// not write the address bar or fetch for a page nobody is on.
let isUnmounted = false;
// Bumped by every navigation: card, switcher, "All tournaments", back /
// forward, season change. A continuation that finds it moved belongs to
// a navigation the visitor has already left, and does nothing.
let navSeq = 0;
// Bumped by every list fetch; only the latest one owns `loading` and
// `tournaments`.
let listSeq = 0;
// The visitor asked for the index, so a one-tournament season is not
// opened for them again until the season changes or the tab is re-entered.
let indexRequested = false;
// The open tournament was pushed on top of the index: "All tournaments"
// is then a history.back(), so the back button and the link agree.
let pushedFromIndex = false;
// The season was set to follow a link into another season, not by the
// selector, so its watcher must not fetch or reset the URL.
let seasonSetByLink = false;

// The address is the router's (SB-2170). This component decides index vs
// detail and the view, and writes them through this.
const address = useTabAddress(() => followAddress());
const writeHistory = address.write;

const fetchTournamentList = async seasonId => {
  const url = new URL(`${getApiBaseUrl()}/api/tournaments`);
  if (seasonId != null) url.searchParams.set('season_id', seasonId);
  const data = await authStore.apiRequest(url.toString(), {
    method: 'GET',
  });
  // Live first, then what is about to start, then the rest of the
  // calendar, then what is finished — the index reads in that order.
  return (data || []).slice().sort((a, b) => compareByStatus(a, b));
};

const showIndex = () => {
  selectedId.value = null;
  selected.value = null;
  motd.picks.value = [];
  viewMode.value = 'list';
  pushedFromIndex = false;
};

// No id asked for: the index, except that a season with exactly one
// tournament opens it — replacing the URL, so back does not land on an
// index that would only open it again.
const openDefault = async () => {
  if (tournaments.value.length === 1 && !indexRequested) {
    const id = tournaments.value[0].id;
    // Replaced, not pushed: there is no index behind it to go back to.
    pushedFromIndex = false;
    writeHistory('replace', tournamentPath(id));
    await selectTournament(id);
  } else {
    showIndex();
  }
};

// An id from the URL. It must be opened from its row in a tournament
// list — `match_count` there picks small or large mode — so an id in
// another season is looked up in the unfiltered list, never through the
// detail endpoint.
const openFromLink = async (id, seq) => {
  if (
    !tournaments.value.some(t => t.id === id) &&
    selectedSeasonId.value != null
  ) {
    const all = await fetchTournamentList(null);
    if (isUnmounted || seq !== navSeq) return;
    const row = all.find(t => t.id === id);
    if (row && row.season_id != null) {
      if (row.season_id !== selectedSeasonId.value) {
        seasonSetByLink = true;
        selectedSeasonId.value = row.season_id;
      }
      tournaments.value = all.filter(t => t.season_id === row.season_id);
    }
  }
  if (tournaments.value.some(t => t.id === id)) {
    await selectTournament(id);
    return;
  }
  // Unknown, inactive or hidden from this viewer: the same words for
  // each, so a link never confirms that a tournament exists.
  indexNotice.value = "That tournament isn't available.";
  showIndex();
  writeHistory('replace', tournamentPath());
};

// `wantedId`: an id from the URL, opened once the list can say where it
// is. Without one the season's default applies.
const fetchTournaments = async (wantedId = null) => {
  const seq = navSeq;
  const fetchId = ++listSeq;
  const current = () => !isUnmounted && fetchId === listSeq;
  try {
    loading.value = true;
    error.value = null;
    const list = await fetchTournamentList(selectedSeasonId.value);
    if (!current()) return;
    tournaments.value = list;
    // A navigation since this fetch began has already chosen the view.
    if (seq !== navSeq) return;
    if (wantedId != null) {
      await openFromLink(wantedId, seq);
    } else {
      await openDefault();
    }
  } catch (err) {
    if (current()) error.value = err.message;
  } finally {
    if (current()) loading.value = false;
  }
};

// A card or a switcher chip. Pushed, so back returns to where it was
// opened from.
const openTournament = async id => {
  if (id === selectedId.value) return;
  navSeq += 1;
  const fromIndex = selectedId.value == null;
  writeHistory('push', tournamentPath(id));
  pushedFromIndex = fromIndex;
  indexNotice.value = null;
  await selectTournament(id);
};

const backToIndex = () => {
  navSeq += 1;
  indexRequested = true;
  indexNotice.value = null;
  if (pushedFromIndex) {
    // Back to the index entry; the route watcher then shows it (again).
    address.back();
  } else {
    writeHistory('push', tournamentPath());
  }
  showIndex();
};

// Back / forward between the index and a tournament. A path outside the
// tab is App.vue's to handle: it switches tabs, and this unmounts.
function followAddress() {
  const route = address.current();
  if (!route) return;
  navSeq += 1;
  indexNotice.value = null;
  pushedFromIndex = false;
  if (route.kind === 'index') {
    indexRequested = true;
    showIndex();
    return;
  }
  if (route.id === selectedId.value) {
    // Same tournament, another day, filter or view: put that back.
    viewMode.value = linkedViewMode() ?? 'list';
    const view = readTournamentQuery(address.search());
    if (view.clubId) {
      const club =
        clubView.value?.club?.id === view.clubId
          ? clubView.value.club
          : { id: view.clubId, name: '', logo_url: null };
      clubView.value = { club, day: view.day || clubDayDefault() };
      return;
    }
    clubView.value = null;
    tournamentMatches
      .applyView(view)
      .then(() => syncViewUrl('replace'))
      .catch(err => console.error('Error restoring the view:', err));
    return;
  }
  if (tournaments.value.some(t => t.id === route.id)) {
    selectTournament(route.id);
  } else {
    fetchTournaments(route.id);
  }
}

// ── Tournament Match of the Day (SB-1560) ──
const motd = useTournamentMotd({
  selectedId,
  selectedMatches,
  // One team's every day has no day open.
  day: computed(() =>
    tournamentMatches.teamMode.value
      ? null
      : (tournamentMatches.selectedDay.value ?? null)
  ),
  ageGroupId: viewedAgeGroupId,
  stage: tournamentMatches.selectedStage,
});
const { banners: viewedMotds, matchIds: motdMatchIds } = motd;
// Not on the Bracket or Conferences views (SB-2000): the stack pushed them off
// screen, and the bracket marks the pick on its own card.
const motdBannersShown = computed(
  () => !clubView.value && !['bracket', 'conferences'].includes(viewMode.value)
);

const selectTournament = async id => {
  if (isUnmounted) return;
  selectedId.value = id;
  motd.picks.value = [];
  motd.load(id);
  matchesLoading.value = true;
  teamFilter.value = '';
  ageGroupFilter.value = null;
  // The row from the tournament list carries the exact match_count the
  // scale switch reads, and is the header of a large tournament.
  const summary = tournaments.value.find(t => t.id === id) ?? { id };
  // A large tournament has no bracket or standings view to stay on.
  if (isLargeSummary(summary)) viewMode.value = 'list';
  // A link to this tournament may name a day and filters (SB-1865).
  // One that names none opens on what this viewer last picked here
  // (SB-1905); a link that names a view always wins.
  const route = address.current();
  const linked = route?.kind === 'detail' && route.id === id;
  let wanted = linked ? readTournamentQuery(address.search()) : {};
  // `?view=` (SB-2170): which of List / Bracket / Tables / Conferences.
  const wantedView = linked ? linkedViewMode() : null;
  if (!hasTournamentView(wanted)) {
    wanted = rememberedTournamentView(viewMemory.load(), id);
  }
  // A `?club=` link opens that club's day (SB-1953); the list underneath
  // loads its own day so closing the club view lands somewhere sensible.
  const wantedClub = wanted?.clubId ?? null;
  clubView.value = null;
  try {
    await tournamentMatches.load(
      summary,
      wantedClub ? { day: wanted.day } : wanted
    );
    if (wantedClub && selectedId.value === id) {
      clubView.value = {
        club: { id: wantedClub, name: '', logo_url: null },
        day: wanted.day || clubDayDefault(),
      };
    }
    // The linked view, if this tournament offers it.
    if (wantedView && selectedId.value === id && viewOffered(wantedView)) {
      viewMode.value = wantedView;
    }
    // The address bar says what actually opened, not what was asked.
    if (selectedId.value === id) syncViewUrl('replace');
  } catch (err) {
    error.value = err.message;
  } finally {
    matchesLoading.value = false;
  }
};

// A tournament page is often left open through a match — on a phone, on a
// sideline. Realtime keeps live rows current, and a refetch when the tab
// comes back covers whatever the socket missed (SB-909). Without this the
// page shows the score it loaded with until someone reloads it.
const refreshSelected = async () => {
  if (selectedId.value == null) return;
  motd.load(selectedId.value);
  try {
    await tournamentMatches.refresh();
  } catch (err) {
    // A background refresh that fails leaves what is on screen alone —
    // it is stale, not wrong, and blanking the page would be worse.
    console.error('Error refreshing tournament:', err);
  }
};

// ── the list ──

const availableAgeGroups = computed(() => {
  const matches = selected.value?.matches ?? [];
  const seen = new Map();
  for (const m of matches) {
    if (m.age_group && !seen.has(m.age_group.id)) {
      seen.set(m.age_group.id, m.age_group);
    }
  }
  return [...seen.values()].sort((a, b) => a.name.localeCompare(b.name));
});

// In a large tournament the server has already applied the filters, so
// the loaded rows are the filtered rows.
const filteredMatches = computed(() => {
  let matches = selected.value?.matches ?? [];
  if (ageGroupFilter.value !== null) {
    matches = matches.filter(m => m.age_group?.id === ageGroupFilter.value);
  }
  if (!teamFilter.value) return matches;
  const q = teamFilter.value.toLowerCase();
  return matches.filter(
    m =>
      m.home_team?.name?.toLowerCase().includes(q) ||
      m.away_team?.name?.toLowerCase().includes(q)
  );
});

const listSections = computed(() =>
  tournamentListSections(filteredMatches.value)
);
const stageLabel = computed(() => currentStageLabel(selectedMatches.value));

// True when the tournament has more than one age group represented in
// its matches — drives whether each row should show the age-group chip.
// For single-age tournaments (e.g. NAC = U14-only) the chip is pure
// noise, since the tournament header already states the age group.
const showAgeChip = computed(() => availableAgeGroups.value.length > 1);

// The filter input is only worth its row once the list is long enough to
// need it. Kept visible while a filter is active so it can be cleared.
// Not offered for a large tournament: it would search only the rows
// loaded so far and read as "this team is not here".
const showTeamFilter = computed(
  () =>
    !isLargeTournament.value &&
    ((selected.value?.matches?.length ?? 0) > TEAM_FILTER_THRESHOLD ||
      !!teamFilter.value)
);

// ── days, filters and the address bar (SB-1865) ──

const {
  ageGroups: filterAgeGroups,
  conferences: filterConferences,
  groups: filterGroups,
  hasMore: hasMoreMatches,
  leagues: filterLeagues,
  loadingMore,
  loadMore,
  pageError,
  pageLoading,
  reloadPage,
  selectedAgeGroupId,
  selectedConferenceId,
  selectedDay,
  selectedGroup: selectedGroupKey,
  selectedGroupStage,
  selectedLeague,
  selectedStage,
  selectedTeam,
  stages: filterStages,
  teamMode,
  total: filteredTotal,
  unplaced: filterUnplaced,
  unstagedCount: filterUnstagedCount,
} = tournamentMatches;
const filterDays = computed(() => tournamentMatches.days.value ?? []);
// A day is open: the list is that day's, under time-slot headers.
const dayMode = computed(
  () => isLargeTournament.value && !!selectedDay.value && !teamMode.value
);

// One team on screen (SB-1870): its name, its ages, its club.
const {
  ages: teamAges,
  ageName: teamAgeName,
  label: teamChipText,
  club: selectedTeamClub,
} = useSelectedTeam({
  team: selectedTeam,
  ageGroupId: selectedAgeGroupId,
  ageGroups: filterAgeGroups,
  matches: selectedMatches,
});
// The team's matches, in kickoff order, under one header per day.
const teamDays = computed(() =>
  teamMode.value
    ? groupMatchesByDay(
        (selected.value?.matches ?? []).slice().sort(byKickoffAsc)
      )
    : []
);
const selectedStageRow = computed(
  () =>
    (tournamentMatches.stages.value || []).find(
      st => st.key === selectedStage.value
    ) ?? null
);
// A group as the Group control names it: "Group 17" inside the Showcase
// stage, its stored key elsewhere (SB-1873).
const groupLabel = key =>
  groupDisplayLabel(
    findGroupOption(
      tournamentMatches.groups.value,
      key,
      selectedGroupStage.value ?? selectedStage.value
    ) ?? { key },
    selectedStage.value
  );
// The All segment's count: the age's matches on the open day (or in
// all), when the server counted them.
const leagueAllCount = computed(() => {
  const age = tournamentMatches.ageGroups.value.find(
    ag => ag.id === selectedAgeGroupId.value
  );
  const n = dayMode.value ? age?.matches_on_date : age?.matches;
  return typeof n === 'number' ? n : null;
});
// One day needs no strip; its date is in the heading.
const showDayStrip = computed(() => filterDays.value.length > 1);
const tournamentToday = computed(
  () => tournamentMatches.venueToday.value ?? localDateKey()
);
const selectedConference = computed(
  () =>
    (tournamentMatches.conferences.value || []).find(
      c => c.id === selectedConferenceId.value
    ) ?? null
);
const selectedDayLong = computed(() => formatDayLong(selectedDay.value));

// Kickoffs read in the venue's time, and say which zone that is.
const venueZone = computed(() => venueTimeZone(selected.value));
const zoneLabel = computed(() => {
  if (!venueZone.value) return '';
  const abbr = zoneAbbreviation(venueZone.value);
  const place = selected.value?.location;
  return place ? `local to ${place}${abbr ? ` (${abbr})` : ''}` : abbr;
});
// A tag every match in a slot shares rides on the slot header instead
// of repeating on each card; a slot with mixed tags keeps them per card.
const timeSlots = computed(() =>
  groupByTimeSlot(selected.value?.matches ?? [], venueZone.value).map(slot => {
    const tags = new Set(slot.matches.map(m => m.tournament_group));
    const [only] = tags;
    return {
      ...slot,
      sharedGroup: tags.size === 1 && only ? only : null,
    };
  })
);
const isKnockoutRound = match => KNOCKOUT_ROUNDS.has(match.tournament_round);

// What an empty page of a large tournament says. An age group with no matches
// is a real state, so it is named, not left spinning.
const largeEmptyText = computed(() =>
  emptyListText({
    team: teamMode.value ? teamChipText.value : null,
    ageName: filterAgeGroups.value.find(
      ag => ag.id === selectedAgeGroupId.value
    )?.name,
    day: dayMode.value ? selectedDayLong.value : null,
    narrowed: [
      selectedConference.value
        ? conferenceDisplayName(
            selectedConference.value,
            filterConferences.value
          )
        : selectedLeague.value,
      selectedStageRow.value?.label,
      selectedGroupKey.value ? groupLabel(selectedGroupKey.value) : null,
    ],
  })
);
// Ways out of an empty list: drop the narrowing filter.
const emptyActions = computed(() => {
  if (teamMode.value) return [];
  return [
    [selectedLeague.value, 'all-leagues', 'Show both leagues', onLeague],
    [
      selectedConferenceId.value != null,
      'all-conferences',
      'Show all conferences',
      onConference,
    ],
    [selectedStage.value, 'all-stages', 'Show all stages', onStage],
    [selectedGroupKey.value, 'all-groups', 'Show all groups', onGroup],
  ]
    .filter(([on]) => on)
    .map(([, key, label, change]) => ({ key, label, run: () => change(null) }));
});

// The open view as a URL:
// `/tournaments/<id>?day=&age=&league=&conf=&stage=&group=`, or one
// team's schedule, `?age=&team=`. Only a large tournament has a
// server-side view to put there.
// The stage of the picked group's option goes in the link only when the
// link would not say it otherwise: the group is an option of more than
// one stage, and it is not the selected stage's (SB-1875).
const linkedGroupStage = () => {
  const key = tournamentMatches.selectedGroup.value;
  const stage = tournamentMatches.selectedGroupStage.value;
  if (!key || !stage || stage === tournamentMatches.selectedStage.value) {
    return null;
  }
  const options = (tournamentMatches.groups.value || []).filter(
    g => g.key === key
  );
  return options.length > 1 ? stage : null;
};
const viewPath = () => {
  if (selectedId.value == null) return null;
  let query = '';
  if (clubView.value) {
    query = tournamentQueryString({
      day: clubView.value.day,
      clubId: clubView.value.club.id,
    });
  } else if (isLargeTournament.value && teamMode.value) {
    query = tournamentQueryString({
      ageGroupId: tournamentMatches.selectedAgeGroupId.value,
      teamId: selectedTeam.value.team_id,
    });
  } else if (isLargeTournament.value) {
    query = tournamentQueryString({
      day: selectedDay.value,
      ageGroupId: tournamentMatches.selectedAgeGroupId.value,
      conferenceId: tournamentMatches.selectedConferenceId.value,
      group: tournamentMatches.selectedGroup.value,
      groupStage: linkedGroupStage(),
      league: tournamentMatches.selectedLeague.value,
      stage: tournamentMatches.selectedStage.value,
    });
  }
  // The view mode, when it is not the default List (SB-2170).
  if (viewMode.value !== 'list' && !clubView.value) {
    query += `${query ? '&' : '?'}view=${viewMode.value}`;
  }
  return `${tournamentPath(selectedId.value)}${query}`;
};
// Writes only while this tournament is the one in the address bar, and
// only when the view actually differs from it.
function syncViewUrl(method) {
  return writeHistory(method, () => {
    const here = address.current();
    if (here?.kind !== 'detail' || here.id !== selectedId.value) {
      return null;
    }
    const path = viewPath();
    if (!path) return null;
    return address.isHere(path) ? null : path;
  });
}

// A visitor's change is a new history entry, so back undoes it. The
// entry is rewritten once the server has had its say (a conference the
// new age does not have is dropped, say).
const changeView = async change => {
  const pending = change();
  syncViewUrl('push');
  try {
    await pending;
  } finally {
    syncViewUrl('replace');
    rememberView();
  }
};
// Only a viewer's own change is remembered, never a load: opening another
// tournament must not overwrite what they picked on this one (SB-1905).
function rememberView() {
  const path = viewPath();
  // A club's day is a link to share, not a view to reopen on (SB-1953).
  if (!path || !isLargeTournament.value || clubView.value) return;
  const at = path.indexOf('?');
  const view = readTournamentQuery(at === -1 ? '' : path.slice(at));
  viewMemory.save(tournamentViewToRemember(view, selectedId.value));
}
// ── View mode in the URL (SB-2170) ──
// `?view=bracket|standings|conferences`; List is the default and is never
// written. A view this tournament does not offer is ignored: Bracket and Tables
// are built from every match at once, which a paged tournament never holds
// (SB-1749), except Bracket, which there loads one at a time (SB-1986).
// Conferences is only there: the server computes it (SB-1971).
const viewOptions = computed(() =>
  [
    { id: 'list', label: 'List' },
    { id: 'bracket', label: 'Bracket' },
    { id: 'standings', label: 'Tables' },
    {
      id: 'conferences',
      label: 'Conferences',
      attrs: { 'data-testid': 'view-conferences' },
    },
  ].filter(view => viewOffered(view.id))
);
function linkedViewMode() {
  const view = new URLSearchParams(address.search()).get('view');
  return ['list', 'bracket', 'standings', 'conferences'].includes(view)
    ? view
    : null;
}
function viewOffered(mode) {
  if (mode === 'list') return true;
  if (mode === 'bracket') {
    return isLargeTournament.value || hasBracketRounds.value;
  }
  if (mode === 'standings') {
    return !isLargeTournament.value && hasStandingsRounds.value;
  }
  return mode === 'conferences' && isLargeTournament.value;
}
// A visitor's switch: a new history entry, so Back returns to the last.
const setViewMode = mode => {
  if (viewMode.value === mode) return;
  viewMode.value = mode;
  syncViewUrl('push');
};

const onDay = day => changeView(() => tournamentMatches.setDay(day));
const onAge = id => changeView(() => tournamentMatches.setAgeGroup(id));
const onConference = id =>
  changeView(() => tournamentMatches.setConference(id));
const onGroup = (key, option = null) =>
  changeView(() => tournamentMatches.setGroup(key, option));
const onLeague = league =>
  changeView(() => tournamentMatches.setLeague(league));
const onStage = key => changeView(() => tournamentMatches.setStage(key));
const onTeam = (team, ageGroupId = null) =>
  changeView(() => tournamentMatches.selectTeam(team, ageGroupId));
const onTeamAge = ageGroupId =>
  changeView(() => tournamentMatches.setTeamAge(ageGroupId));
const onClearTeam = () => changeView(() => tournamentMatches.clearTeam());

// ── Club Day (SB-1953) ──
// One club's matches on one day, every age and stage. Opened from a
// team's schedule or a `?club=&day=` link; its own fetch, so the list's
// filters and paging are left as they were. `clubView` is declared with
// the page state above.
// The day a club view opens on: the open day chip, else today when the
// tournament plays then, else its first day.
const clubDayDefault = () => {
  const days = filterDays.value.map(d => d.date);
  if (selectedDay.value) return selectedDay.value;
  if (days.includes(tournamentToday.value)) return tournamentToday.value;
  return days[0] || tournamentToday.value;
};
const onOpenClubDay = (club, day = null) => {
  clubView.value = { club, day: day || clubDayDefault() };
  syncViewUrl('push');
};
const onClubDay = day => {
  if (!clubView.value) return;
  clubView.value = { ...clubView.value, day };
  syncViewUrl('push');
};
const onCloseClubDay = () => {
  clubView.value = null;
  syncViewUrl('push');
};

// ── who is viewing ──
// A parent follows a club across age groups, so club is the primary
// identity and team is the fallback for accounts that only carry team_id.
// Signed out, both are null and every highlight silently switches off.
// `unref` rather than `.value`: the store exposes these as computed refs,
// but a caller (or a test double) may hand over plain ids, and an account
// with neither simply has none.
const myClubId = computed(() => unref(authStore.userClubId) ?? null);
const myTeamId = computed(() => unref(authStore.userTeamId) ?? null);

// ── inline scoring ──
const scoring = useInlineScoring(selected);
// Realtime updates land in the same merge the inline editor uses (SB-909).
useLiveRowSync(selectedMatches, scoring.applyUpdate, {
  onReturn: refreshSelected,
});

// What a match's row is given: the same everywhere, plus the chips its heading
// does not already say.
const rowProps = chips => match => ({
  myClubId: myClubId.value,
  myTeamId: myTeamId.value,
  isMotd: motdMatchIds.value.includes(match.id),
  ...scoring.rowProps(match),
  ...chips(match),
});
const slotRow = slot =>
  rowProps(match => ({
    showKickoff: false,
    timeZone: venueZone.value,
    showAgeChip: false,
    showRoundChip: isKnockoutRound(match),
    showGroupChip: !slot.sharedGroup,
  }));
const teamRow = rowProps(match => ({
  timeZone: venueZone.value,
  showAgeChip: false,
  showRoundChip: isKnockoutRound(match),
  showGroupChip: true,
}));
const sectionRow = section =>
  rowProps(() => ({
    showAgeChip: showAgeChip.value,
    showRoundChip: section.showRoundChip,
    showGroupChip: section.showGroupChip,
  }));

// Refetch tournaments whenever the season changes, and show that season's
// index. The default season set on mount is skipped — onMounted fetches
// for it, and a second fetch would race the id from the URL.
watch(selectedSeasonId, (seasonId, previous) => {
  if (previous == null) return;
  if (seasonSetByLink) {
    seasonSetByLink = false;
    return;
  }
  navSeq += 1;
  indexRequested = false;
  indexNotice.value = null;
  writeHistory('replace', tournamentPath());
  fetchTournaments();
});

onMounted(async () => {
  const route = address.current();
  const wantedId = route?.kind === 'detail' ? route.id : null;
  if (!route) {
    // Entered from the tab bar: the address bar says where we are.
    writeHistory('replace', tournamentPath());
  }
  const mountSeq = navSeq;
  await fetchSeasons();
  if (isUnmounted) return;
  if (navSeq === mountSeq) {
    await fetchTournaments(wantedId);
  } else if (listSeq === 0) {
    // Back / forward to the index while seasons loaded: that season's
    // index, without the link that is no longer in the address bar.
    await fetchTournaments();
  }
  if (isUnmounted) return;
  useBracketFollows().ensureLoaded();
});

// After this, nothing still in flight writes the address bar or fetches.
// The tab's own address is the router's (SB-2168), so leaving the tab
// needs no rewrite.
onUnmounted(() => {
  isUnmounted = true;
});
</script>
