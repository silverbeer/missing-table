<template>
  <!-- A match's details open at /matches/:id (SB-2171), drawn by App.vue over
       this list, so Back returns here. -->
  <div>
    <div
      v-if="loading"
      class="py-4 text-center text-fg-muted"
      role="status"
      data-testid="loading-state"
    >
      Loading teams and matches...
    </div>

    <EmptyState v-if="error" role="alert" data-testid="error-state"
      >Error: {{ error }}</EmptyState
    >

    <div v-else>
      <AppTabs
        v-model="selectedViewTab"
        class="mb-6"
        label="Match view tabs"
        :tabs="VIEW_TABS"
      />

      <MatchesFilters
        v-model:club-id="selectedClubId"
        v-model:team-id="selectedTeamId"
        v-model:season-id="selectedSeasonId"
        v-model:match-type-id="selectedMatchTypeId"
        v-model:division-ids="selectedDivisionIds"
        :view-tab="selectedViewTab"
        :summary="filterSummaryText"
        :clubs="filteredClubs"
        :teams="filteredTeamsByLeague"
        :team-label="getTeamDisplayWithContext"
        :age-groups="filteredAgeGroups"
        :age-group-id="selectedAgeGroupId"
        :seasons="seasons"
        :match-type-chips="matchTypeChips"
        :conference-groups="conferenceGroups"
        @select-age-group="selectAgeGroup"
      />

      <!--
        Match of the Week and Week Navigation sit outside the filter panel:
        collapsing the filters must never hide them (SB-1714).
      -->
      <div v-if="selectedViewTab === 'all'" class="mb-6 space-y-4">
        <MotwHero
          v-if="motw"
          :match="motw.match"
          :blurb="motw.blurb"
          :reasons="motw.reasons ?? null"
          :can-share="authStore.isAuthenticated.value"
          :can-edit="authStore.isAdmin.value"
          :saving="motwSaving"
          @preview="viewMatch"
          @share="shareMotw"
          @save-blurb="saveMotwBlurb"
          @save-reasons="saveMotwReasons"
        />
        <!-- No pick this week: a nudge for admins, nothing for anyone else. -->
        <div
          v-else-if="authStore.isAdmin.value && !motwLoading && motwSlotExists"
          class="mb-4 flex items-center gap-3 rounded-lg border border-dashed border-line px-4 py-2.5"
          data-testid="motw-empty-admin"
        >
          <span class="text-sm text-accent-600 dark:text-accent-400">◆</span>
          <span class="text-sm text-fg-muted">
            No {{ motwSlotLabel }} Match of the Week for
            {{ weekRangeDisplay }} — pick one from the ◆ button on any row.
          </span>
        </div>

        <div>
          <h3 class="mb-2 text-sm font-medium text-fg">Week Navigation</h3>
          <div
            class="flex gap-2 max-sm:*:px-2.5"
            role="group"
            aria-label="Week"
          >
            <AppButton data-testid="week-prev" @click="weekOffset--"
              >← Previous</AppButton
            >
            <AppChip
              :selected="weekOffset === 0"
              data-testid="week-current"
              @click="weekOffset = 0"
              >This Week</AppChip
            >
            <AppButton data-testid="week-next" @click="weekOffset++"
              >Next →</AppButton
            >
          </div>
        </div>
      </div>

      <!-- Shown whenever a team is selected, even if it has no matches yet. -->
      <div
        v-if="selectedViewTab === 'myclub' && selectedTeam"
        class="mb-4"
        data-testid="my-club-team-header"
      >
        <div class="mb-2 flex flex-wrap items-center gap-3">
          <h3 class="text-lg font-semibold">
            Fixtures & Results for {{ getSelectedTeamName() }}
          </h3>
          <FollowButton
            :team-id="Number(selectedTeam)"
            :team-name="getSelectedTeamName()"
            :age-group-id="selectedAgeGroupId"
            variant="light"
          />
        </div>
        <p v-if="selectedTeamLeagueInfo" class="text-sm text-fg-muted">
          <span class="font-medium text-fg">Division:</span>
          {{ selectedTeamLeagueInfo.league }} -
          {{ selectedTeamLeagueInfo.division }} ({{
            selectedTeamLeagueInfo.ageGroup
          }}) • {{ selectedSeasonName }}
        </p>
      </div>

      <div v-if="sortedGames.length > 0">
        <h3
          v-if="selectedViewTab === 'all'"
          class="mb-4 text-lg font-semibold"
          data-testid="week-range"
        >
          {{ weekRangeDisplay }}
        </h3>

        <MatchesSeasonSummary
          v-if="selectedViewTab === 'myclub' && selectedTeam"
          :stats="seasonStats"
          :split="selectedTeamLeagueInfo?.sportType !== 'futsal'"
        />

        <MatchesTable
          class="hidden lg:table"
          :sections="matchSections"
          :team-id="selectedViewTab === 'myclub' ? selectedTeamId : null"
          :can-edit="canEditGame"
          :is-motw="isMotw"
          :is-admin="authStore.isAdmin.value"
          :is-authenticated="authStore.isAuthenticated.value"
          @view="viewMatch"
          @edit="editMatch"
          @toggle-motw="toggleMotw"
        />

        <!-- Phone: compact rows (SB-1101). -->
        <div class="lg:hidden">
          <MatchMobileList
            v-for="section in matchSections"
            :key="section.key"
            :matches="section.matches"
            :section-label="section.label"
            :section-class="section.class"
            :highlight-team-id="
              selectedViewTab === 'myclub' ? selectedTeam : null
            "
            :can-edit="canEditGame"
            :is-admin="authStore.isAdmin.value"
            @view="viewMatch"
            @edit="editMatch"
          />
        </div>
      </div>
      <EmptyState v-else data-testid="empty-state"
        >No matches found for the selected team.</EmptyState
      >
    </div>

    <MatchEditModal
      :show="showEditModal"
      :match="editingMatch"
      :teams="teams"
      :seasons="seasons"
      :match-types="matchTypes"
      :age-groups="ageGroups"
      @close="closeEditModal"
      @updated="onGameUpdated"
    />
  </div>
</template>

<script>
import { ref, onMounted, onUnmounted, computed, watch, nextTick } from 'vue';
import {
  combinedLabel,
  combinedTitle,
  competitionOfLeague,
  topLevelLeagueName,
} from '@/utils/competitions';
import { useAuthStore } from '@/stores/auth';
import { getApiBaseUrl } from '../config/api';
import { pickDefaultAgeGroupId } from '../utils/defaultAgeGroup';
import MatchEditModal from '@/components/MatchEditModal.vue';
import { useRouter } from 'vue-router';
import { openMatch } from '@/router';
import AppButton from '@/components/ui/AppButton.vue';
import AppChip from '@/components/ui/AppChip.vue';
import AppTabs from '@/components/ui/AppTabs.vue';
import EmptyState from '@/components/ui/EmptyState.vue';
import FollowButton from '@/components/notifications/FollowButton.vue';
import MotwHero from '@/components/MotwHero.vue';
import MatchesFilters from '@/components/matches/MatchesFilters.vue';
import MatchesSeasonSummary from '@/components/matches/MatchesSeasonSummary.vue';
import MatchesTable from '@/components/matches/MatchesTable.vue';
import { filterSummary, listSummary } from '@/utils/filterSummary';
import MatchMobileList from '@/components/matches/MatchMobileList.vue';
import { useMatchOfTheWeek } from '@/composables/useMatchOfTheWeek';
import { subscribeToMatch } from '@/composables/useMatchRealtime';
import { canEditMatch } from '@/utils/matchPermissions';
import {
  useFilterMemory,
  keepKnownIds,
  knownId,
} from '@/composables/useFilterMemory';
import { liveFirst } from '@/utils/matchRow';
import { weekBoundaries, weekLabel } from '@/utils/matchWeek';
import { seasonStats as computeSeasonStats } from '@/utils/seasonStats';
import {
  teamDivisionFor,
  teamDivisions,
  teamPlaysLeague,
} from '@/utils/teamDivisions';

const VIEW_TABS = [
  { id: 'all', label: 'All Fixtures' },
  { id: 'myclub', label: 'My Club' },
];

export default {
  name: 'MatchesView',
  components: {
    MatchEditModal,
    FollowButton,
    AppButton,
    AppChip,
    AppTabs,
    EmptyState,
    MotwHero,
    MatchesFilters,
    MatchesSeasonSummary,
    MatchesTable,
    MatchMobileList,
  },
  props: {
    initialAgeGroupId: { type: Number, default: null },
    initialLeagueId: { type: Number, default: null },
    initialDivisionId: { type: Number, default: null },
    initialClubId: { type: Number, default: null },
    initialTeamId: { type: Number, default: null },
    initialSeasonId: { type: Number, default: null },
    // undefined: not named. null: every competition. Else an id or
    // 'qualifying' (SB-2172) or 'rating' (SB-2186).
    initialMatchTypeId: { type: [Number, String], default: undefined },
    // From the address (SB-2172): `division=` (the chips) and `view=`.
    initialDivisionIds: { type: Array, default: null },
    initialViewTab: { type: String, default: null },
    // > 0 when the address (or a link) names filters.
    filterKey: { type: Number, default: 0 },
  },
  // `filters-changed`: what is on screen, for the address (SB-2172).
  emits: ['filters-changed'],
  setup(props, { emit }) {
    const authStore = useAuthStore();
    const teams = ref([]);
    const matches = ref([]);
    const ageGroups = ref([]);
    const seasons = ref([]);
    const matchTypes = ref([]);
    const leagues = ref([]);
    const clubs = ref([]); // All clubs for Club dropdown
    const selectedViewTab = ref('all'); // Default to "All Matches" tab
    const selectedTeam = ref('');
    const selectedClubId = ref(null); // Selected club for My Club tab
    const selectedLeagueId = ref(null); // Selected league for My Club tab
    const selectedAgeGroupId = ref(2); // Default to U14 (anonymous fallback)
    // True once the viewer picks an age group themselves, so a late-arriving
    // profile can't yank the list back to their own age group (SB-599).
    const ageGroupTouched = ref(false);
    const selectAgeGroup = id => {
      ageGroupTouched.value = true;
      selectedAgeGroupId.value = id;
    };
    const selectedSeasonId = ref(3); // Default to 2025-2026
    // Either a match_type id, the string 'qualifying' (the union of every
    // type flagged counts_for_qualification), or null for every competition.
    //
    // Defaults to null. It used to default to League, which is why six Flex
    // fixtures looked missing when they were merely filtered out (SB-849) —
    // a schedule should open showing the schedule.
    const selectedMatchTypeId = ref(null);
    // Division filter. An empty array means every division — the "All
    // Divisions" chip is that empty state, not a value of its own (SB-1007).
    const selectedDivisionIds = ref([]);

    // What this viewer last had on this tab (SB-1112). Read at mount, written
    // on every change after that — but only once the restore has run, or the
    // defaults this component mounts with would overwrite the memory before
    // anyone saw it.
    const filterMemory = useFilterMemory(
      'matches',
      () => authStore.state?.profile?.id ?? authStore.state?.user?.id ?? null
    );
    const filtersRestored = ref(false);

    // One predicate, so the match list, the chip counts and the season summary
    // can never disagree about what is filtered out.
    const matchInSelectedDivisions = match =>
      selectedDivisionIds.value.length === 0 ||
      selectedDivisionIds.value.includes(match.division_id);

    // Which match_type ids the current selection covers, or null for all.
    //
    // 'qualifying' resolves to every type flagged counts_for_qualification —
    // League and Flex today. It is read from the API rather than hardcoded so
    // the next qualifying competition needs one flag in one row, not an edit
    // here, in the CLI and in the standings (SB-849).
    const qualifyingTypeIds = computed(() =>
      (matchTypes.value || [])
        .filter(t => t.counts_for_qualification)
        .map(t => t.id)
    );
    const selectedMatchTypeIds = computed(() => {
      const selection = selectedMatchTypeId.value;
      if (selection === null) return null;
      if (selection === 'qualifying' || selection === 'rating') {
        return qualifyingTypeIds.value;
      }
      return [selection];
    });

    // 'rating' is what the MT Power Rating reads: the qualifying
    // competitions plus the tournaments flagged counts_for_power_rating
    // (MLS NEXT Fest; SB-2141). The API marks those matches
    // `in_rated_tournament`, so the next rated event needs one flag in one
    // row, not an edit here (SB-2186).
    const countsForRating = match =>
      qualifyingTypeIds.value.includes(match.match_type_id) ||
      Boolean(match.in_rated_tournament);

    // One predicate for the match list and the season summary.
    const matchInSelectedType = match => {
      if (selectedMatchTypeId.value === 'rating') return countsForRating(match);
      const ids = selectedMatchTypeIds.value;
      return ids === null || ids.includes(match.match_type_id);
    };

    // Matches for the current team/age/season, before any competition filter —
    // the population the chip counts describe.
    const matchesBeforeTypeFilter = computed(() => {
      if (!matches.value || !Array.isArray(matches.value)) return [];
      return matches.value.filter(
        m => m && m.match_date && matchInSelectedDivisions(m)
      );
    });

    // One chip per competition actually present, in display_order, plus the
    // synthetic Qualifying and All.
    //
    // Competitions with no matches get no chip. U13 plays no Flex, and a Flex
    // chip that always returns nothing is the empty state CLAUDE.md warns
    // about — it promises data that is not coming.
    const matchTypeChips = computed(() => {
      const rows = matchesBeforeTypeFilter.value;
      const counts = new Map();
      for (const m of rows) {
        counts.set(m.match_type_id, (counts.get(m.match_type_id) || 0) + 1);
      }

      const present = (matchTypes.value || [])
        .filter(t => counts.get(t.id))
        .map(t => ({
          key: String(t.id),
          label: t.name,
          value: t.id,
          count: counts.get(t.id),
          qualifies: Boolean(t.counts_for_qualification),
        }));

      const chips = [...present];

      // Qualifying sits immediately after the types it combines, and only
      // when it says something they do not: with a single qualifying
      // competition present it would just restate that chip.
      const qualifying = present.filter(c => c.qualifies);
      if (qualifying.length > 1) {
        const total = qualifying.reduce((sum, c) => sum + c.count, 0);
        const lastIndex = chips.map(c => c.qualifies).lastIndexOf(true);
        const names = qualifying.map(c => c.label);
        chips.splice(lastIndex + 1, 0, {
          key: 'qualifying',
          label: combinedLabel(names),
          title: combinedTitle(names),
          value: 'qualifying',
          count: total,
          qualifies: true,
        });
      }

      // Power Rating: League + Flex + the rated tournaments. Only when a
      // rated tournament match is here beside League or Flex — otherwise it
      // restates the Qualifying (or League, or Tournament) chip.
      const ratedTournament = rows.filter(
        m =>
          m.in_rated_tournament &&
          !qualifyingTypeIds.value.includes(m.match_type_id)
      ).length;
      if (ratedTournament > 0 && qualifying.length > 0) {
        const lastIndex = chips.map(c => c.qualifies).lastIndexOf(true);
        chips.splice(lastIndex + 1, 0, {
          key: 'rating',
          label: 'Power Rating',
          title:
            'The matches the MT Power Rating counts: League, Flex and rated tournaments such as MLS NEXT Fest',
          value: 'rating',
          count: rows.filter(countsForRating).length,
          qualifies: false,
        });
      }

      chips.push({
        key: 'all',
        label: 'All',
        value: null,
        count: rows.length,
        qualifies: false,
      });
      return chips;
    });

    const isChipSelected = chip => selectedMatchTypeId.value === chip.value;

    const weekOffset = ref(0); // 0 = current week, -1 = last week, +1 = next week

    const error = ref(null);
    const loading = ref(true);
    const showEditModal = ref(false);
    const editingMatch = ref(null);
    let liveMatchRefreshInterval = null; // Auto-refresh interval for live matches

    const fetchAgeGroups = async () => {
      try {
        const data = await authStore.apiRequest(
          `${getApiBaseUrl()}/api/age-groups`
        );
        ageGroups.value = data.sort((a, b) => a.name.localeCompare(b.name));
      } catch (err) {
        console.error('Error fetching age groups:', err);
      }
    };

    const fetchSeasons = async () => {
      try {
        const data = await authStore.apiRequest(
          `${getApiBaseUrl()}/api/seasons`
        );
        seasons.value = data.sort(
          (a, b) => new Date(b.start_date) - new Date(a.start_date)
        );

        // Default to the admin-set current season (falls back to newest).
        const current = data.find(s => s.is_current) || seasons.value[0];
        if (current) {
          selectedSeasonId.value = current.id;
        }
      } catch (err) {
        console.error('Error fetching seasons:', err);
      }
    };

    const fetchGameTypes = async () => {
      try {
        matchTypes.value = await authStore.apiRequest(
          `${getApiBaseUrl()}/api/match-types`
        );
      } catch (err) {
        console.error('Error fetching match types:', err);
      }
    };

    // Only leagues worth offering for the season being viewed: active, or with
    // matches in it (SB-851). This list was fetched and never used; it now
    // decides which of a club's teams are worth showing, which is what kept
    // four Kick Futsal teams in IFA's picker two seasons after that league
    // stopped running.
    const fetchLeagues = async () => {
      try {
        const params = new URLSearchParams({
          season_id: selectedSeasonId.value,
        });
        const data = await authStore.apiRequest(
          `${getApiBaseUrl()}/api/leagues/available?${params}`
        );
        leagues.value = data.sort((a, b) => a.name.localeCompare(b.name));
      } catch (err) {
        console.error('Error fetching leagues:', err);
        leagues.value = [];
      }
    };

    const availableLeagueIds = computed(
      () => new Set((leagues.value || []).map(l => l.id))
    );

    // A team belongs in a picker when the league it plays this age group in is
    // one we are offering. A team whose division we cannot identify is kept:
    // missing metadata is not evidence that a team is defunct, and hiding a
    // real team is the worse error.
    const playsAnOfferedLeague = team => {
      if (!availableLeagueIds.value.size) return true;
      const leagueIds = teamDivisions(team, selectedAgeGroupId.value)
        .map(d => d.league_id)
        .filter(id => id !== undefined && id !== null);
      if (!leagueIds.length) return true;
      return leagueIds.some(id => availableLeagueIds.value.has(Number(id)));
    };

    // Compute visible divisions from loaded matches (only shows divisions with matches in current view)
    const visibleDivisions = computed(() => {
      if (!matches.value || !Array.isArray(matches.value)) return [];
      const seen = new Map();
      for (const match of matches.value) {
        if (
          match.division &&
          match.division_id &&
          !seen.has(match.division_id)
        ) {
          seen.set(match.division_id, {
            id: match.division_id,
            name: match.division.name || match.division_name,
            league_id:
              match.division.league_id ?? match.division.leagues?.id ?? null,
          });
        }
      }
      return Array.from(seen.values()).sort((a, b) =>
        a.name.localeCompare(b.name)
      );
    });

    // Conferences grouped by the competition their tables belong to — League
    // conferences, then Flex conferences — in match_types.display_order. A
    // league that does not say (an API predating leagues.match_type_id)
    // groups as "Other", and with a single group no label is shown.
    const conferenceGroups = computed(() => {
      const order = new Map(
        (matchTypes.value || []).map((t, i) => [t.name, t.display_order ?? i])
      );
      const groups = new Map();
      for (const conference of visibleDivisions.value) {
        const competition = competitionOfLeague(
          leagues.value,
          matchTypes.value,
          conference.league_id
        );
        const key = competition ?? 'other';
        if (!groups.has(key)) {
          groups.set(key, {
            key: key.toLowerCase().replace(/[^a-z0-9]+/g, '-'),
            label: competition ?? 'Other',
            order: competition ? (order.get(competition) ?? 99) : 999,
            conferences: [],
          });
        }
        groups.get(key).conferences.push(conference);
      }
      return Array.from(groups.values()).sort((a, b) => a.order - b.order);
    });

    // Drop divisions that the new age group / season does not play. Without
    // this a selection carried over from U15 leaves U13 showing an empty list
    // with no visibly-selected chip to explain why.
    //
    // Only prunes once divisions are known — matches load async, and an empty
    // visibleDivisions during that window would wipe a restored selection
    // before the rows that justify it have arrived.
    watch(visibleDivisions, divisions => {
      if (divisions.length === 0 || selectedDivisionIds.value.length === 0)
        return;
      const visibleIds = new Set(divisions.map(d => d.id));
      const kept = selectedDivisionIds.value.filter(id => visibleIds.has(id));
      if (kept.length !== selectedDivisionIds.value.length) {
        selectedDivisionIds.value = kept;
      }
    });

    const fetchClubs = async () => {
      try {
        const data = await authStore.apiRequest(`${getApiBaseUrl()}/api/clubs`);
        clubs.value = data.sort((a, b) => a.name.localeCompare(b.name));
      } catch (err) {
        console.error('Error fetching clubs:', err);
      }
    };

    // Filter clubs to only those sharing leagues with the user's club
    const filteredClubs = computed(() => {
      const clubId = authStore.userClubId.value;
      if (authStore.isAdmin.value || !clubId) return clubs.value;

      // Find league IDs where the user's club has teams
      const userLeagueIds = new Set(
        teams.value
          .filter(t => t.club_id === clubId && t.league_id)
          .map(t => t.league_id)
      );

      if (userLeagueIds.size === 0) return clubs.value;

      // Find club IDs that have teams in those same leagues
      const sharedClubIds = new Set(
        teams.value
          .filter(t => t.league_id && userLeagueIds.has(t.league_id))
          .map(t => t.club_id)
      );

      return clubs.value.filter(c => sharedClubIds.has(c.id));
    });

    const fetchTeams = async () => {
      try {
        teams.value = await authStore.apiRequest(
          `${getApiBaseUrl()}/api/teams`
        );

        // Auto-select for non-admin users (team managers, fans, players)
        const currentTeamId = authStore.userCurrentTeamId?.value;
        if (currentTeamId && !selectedTeam.value) {
          const playerTeam = teams.value.find(
            team => team.id === currentTeamId
          );
          if (playerTeam) {
            // Select the club that owns their team first, so the My Club tab opens
            // on their team rather than an empty picker (SB-599). Order matters:
            // the selectedClubId watcher clears selectedTeam, so the club has to
            // settle before the team is assigned.
            if (!selectedClubId.value && playerTeam.club_id) {
              selectedClubId.value = playerTeam.club_id;
              await nextTick();
            }
            selectedTeam.value = String(currentTeamId);

            // Auto-select the league for their team. The league on their current
            // roster row is age-specific, so prefer it over the team-level lookup.
            // Only when the selected age group is that roster row's own; a
            // different preferred age group takes the per-age lookup.
            const personalLeagueId = authStore.userLeagueId?.value;
            if (
              personalLeagueId &&
              selectedAgeGroupId.value === authStore.userAgeGroupId?.value
            ) {
              selectedLeagueId.value = personalLeagueId;
            } else {
              const teamAgeGroup = playerTeam.age_groups.find(
                ag => ag.id === selectedAgeGroupId.value
              );
              if (teamAgeGroup) {
                const division = teamDivisionFor(
                  playerTeam,
                  selectedAgeGroupId.value
                );
                if (division && division.league_id) {
                  selectedLeagueId.value = division.league_id;
                }
              }
            }

            // Fetch matches for the user's team
            await fetchMatches();
          }
        }
      } catch (err) {
        console.error('Error fetching teams:', err);
        error.value = err.message;
      } finally {
        loading.value = false;
      }
    };

    const fetchMatches = async () => {
      if (selectedViewTab.value === 'all') {
        // All Matches view - fetch with date range
        console.log(
          'Fetching matches for All Matches with week offset:',
          weekOffset.value
        );
        const { start_date, end_date } = weekBoundaries(weekOffset.value);

        try {
          const url =
            `${getApiBaseUrl()}/api/matches?` +
            `start_date=${start_date}&end_date=${end_date}` +
            `&season_id=${selectedSeasonId.value}` +
            `&age_group_id=${selectedAgeGroupId.value}`;
          matches.value = await authStore.apiRequest(url);
          console.log('All Matches received:', matches.value);
        } catch (err) {
          error.value = err.message;
        }
        return; // Exit after fetching All Matches
      }

      // My Club view - fetch team-specific matches
      if (!selectedTeam.value) {
        // No team selected yet in My Club tab
        matches.value = [];
        return;
      }

      try {
        console.log(
          'Fetching matches for team:',
          selectedTeam.value,
          'season:',
          selectedSeasonId.value,
          'age_group:',
          selectedAgeGroupId.value
        );
        const url = `${getApiBaseUrl()}/api/matches/team/${selectedTeam.value}?season_id=${selectedSeasonId.value}&age_group_id=${selectedAgeGroupId.value}`;
        matches.value = await authStore.apiRequest(url);
        console.log('Games received:', matches.value);
      } catch (err) {
        error.value = err.message;
      }
    };

    const onTeamChange = async () => {
      console.log('Selected team:', selectedTeam.value);
      await fetchMatches();
    };

    // TeamCombobox (SB-964) works with a numeric id; `selectedTeam` stays a
    // string ref because it's read via parseInt() all over this file. This
    // computed is the conversion boundary so neither side has to change.
    const selectedTeamId = computed({
      get: () => (selectedTeam.value ? parseInt(selectedTeam.value, 10) : null),
      set: value => {
        selectedTeam.value = value == null ? '' : String(value);
        onTeamChange();
      },
    });

    const getSelectedTeamName = () => {
      const team = teams.value.find(t => t.id === parseInt(selectedTeam.value));
      return team ? team.name : 'Selected Club';
    };

    // Filter age groups to only show those that have teams
    const filteredAgeGroups = computed(() => {
      // Get unique age group IDs from teams
      const teamAgeGroupIds = new Set();
      teams.value.forEach(team => {
        if (team.age_groups && Array.isArray(team.age_groups)) {
          team.age_groups.forEach(ag => teamAgeGroupIds.add(ag.id));
        }
      });

      // Filter age groups to only those with teams
      return ageGroups.value.filter(ag => teamAgeGroupIds.has(ag.id));
    });

    // Filter teams based on selected age group
    const filteredTeams = computed(() => {
      return teams.value.filter(team => {
        if (!team.age_groups.some(ag => ag.id === selectedAgeGroupId.value)) {
          return false;
        }
        return playsAnOfferedLeague(team);
      });
    });

    // Filter teams by selected club (for My Club tab)
    const teamsForSelectedClub = computed(() => {
      if (!selectedClubId.value) return [];
      return filteredTeams.value.filter(
        team => team.club_id === selectedClubId.value
      );
    });

    // Get rich team display with context (Division - Conference)
    const getTeamDisplayWithContext = team => {
      const division = teamDivisionFor(team, selectedAgeGroupId.value, {
        leagueId: selectedLeagueId.value,
      });

      if (division) {
        return `${team.name} (${division.league_name || 'Unknown'} - ${division.name})`;
      }
      return team.name;
    };

    // Sort teams by league name, then by team name
    const sortTeamsByLeague = teams => {
      return [...teams].sort((a, b) => {
        const opts = { leagueId: selectedLeagueId.value };
        const divA = teamDivisionFor(a, selectedAgeGroupId.value, opts);
        const divB = teamDivisionFor(b, selectedAgeGroupId.value, opts);
        const leagueA = divA?.league_name || 'ZZZ'; // Put teams without league at end
        const leagueB = divB?.league_name || 'ZZZ';

        // First sort by league name
        const leagueCompare = leagueA.localeCompare(leagueB);
        if (leagueCompare !== 0) return leagueCompare;

        // Then sort by team name within the same league
        return a.name.localeCompare(b.name);
      });
    };

    // Filter teams by selected league (for My Club tab)
    const filteredTeamsByLeague = computed(() => {
      // For My Club tab, always use club-filtered teams when a club is selected
      if (selectedClubId.value) {
        let filtered = teamsForSelectedClub.value;

        // Optionally filter by league if selected (for admins)
        if (authStore.canBrowseAll.value && selectedLeagueId.value) {
          filtered = filtered.filter(team => {
            return teamPlaysLeague(
              team,
              selectedAgeGroupId.value,
              selectedLeagueId.value
            );
          });
        }

        return sortTeamsByLeague(filtered);
      }

      // Fallback for team managers/players with team_id but no club selection
      if (!authStore.canBrowseAll.value && authStore.userTeamId.value) {
        return filteredTeams.value.filter(
          team => team.id === authStore.userTeamId.value
        );
      }

      // Admins can browse all teams filtered by league
      if (authStore.canBrowseAll.value && selectedLeagueId.value) {
        return sortTeamsByLeague(
          filteredTeams.value.filter(team => {
            return teamPlaysLeague(
              team,
              selectedAgeGroupId.value,
              selectedLeagueId.value
            );
          })
        );
      }

      return sortTeamsByLeague(filteredTeams.value);
    });

    // Get league information for selected team
    const selectedTeamLeagueInfo = computed(() => {
      if (!selectedTeam.value) return null;

      const team = teams.value.find(t => t.id === parseInt(selectedTeam.value));
      if (!team) return null;

      const ageGroup = team.age_groups.find(
        ag => ag.id === selectedAgeGroupId.value
      );
      const division = teamDivisionFor(team, selectedAgeGroupId.value, {
        leagueId: selectedLeagueId.value,
      });

      if (ageGroup && division) {
        return {
          ageGroup: ageGroup.name,
          division: division.name,
          league: division.league_name || 'Unknown League',
          sportType: division.sport_type || 'soccer',
        };
      }

      return null;
    });

    // Get selected season name
    const selectedSeasonName = computed(() => {
      const season = seasons.value.find(s => s.id === selectedSeasonId.value);
      return season ? season.name : '';
    });

    const weekRangeDisplay = computed(() =>
      weekLabel(weekBoundaries(weekOffset.value))
    );

    // Get filtered games based on match type
    const getFilteredGames = () => {
      // Safety check: ensure matches.value is an array
      if (!matches.value || !Array.isArray(matches.value)) {
        return [];
      }

      let filteredGames = [...matches.value].filter(
        match => match && match.match_date
      );

      // Filter by match type if a specific competition is selected.
      // 'qualifying' matches a SET of types, not one — League and Flex
      // together are what count toward the cup.
      filteredGames = filteredGames.filter(matchInSelectedType);

      // Filter by division if any divisions are selected
      filteredGames = filteredGames.filter(matchInSelectedDivisions);

      return filteredGames;
    };

    // League-grouped matches for "All Matches" view
    const homegrownMatches = computed(() => {
      if (selectedViewTab.value !== 'all') return [];
      // The top-level division: a Flex fixture's conference belongs to the
      // Flex league, whose parent is Homegrown, so it files here (SB-1040).
      const filtered = getFilteredGames().filter(
        match => topLevelLeagueName(leagues.value, match) === 'Homegrown'
      );
      return filtered.sort(liveFirst);
    });

    const academyMatches = computed(() => {
      if (selectedViewTab.value !== 'all') return [];
      const filtered = getFilteredGames().filter(
        match => topLevelLeagueName(leagues.value, match) === 'Academy'
      );
      return filtered.sort(liveFirst);
    });

    const otherMatches = computed(() => {
      if (selectedViewTab.value !== 'all') return [];
      const filtered = getFilteredGames().filter(match => {
        const name = topLevelLeagueName(leagues.value, match);
        return name !== 'Homegrown' && name !== 'Academy';
      });
      return filtered.sort(liveFirst);
    });

    // Combined sorted games (used for My Club view and as fallback)
    const sortedGames = computed(() => {
      // For "All Matches" view, return empty (we use league-specific computed props)
      if (selectedViewTab.value === 'all') {
        return [
          ...homegrownMatches.value,
          ...academyMatches.value,
          ...otherMatches.value,
        ];
      }

      // For "My Club" view, use regular sorting
      const filteredGames = getFilteredGames();
      return filteredGames.sort(liveFirst);
    });

    // Check if there are any live matches
    const hasLiveMatches = computed(() => {
      return matches.value.some(match => match.match_status === 'live');
    });

    // The same filters as the match list, so the summary and the table below it
    // cannot disagree about what is counted.
    const seasonStats = computed(() =>
      computeSeasonStats(
        (matches.value || []).filter(
          match => matchInSelectedType(match) && matchInSelectedDivisions(match)
        ),
        parseInt(selectedTeam.value)
      )
    );

    // Watch for changes in age group and season to refresh teams and clear selection
    watch([selectedAgeGroupId, selectedSeasonId], () => {
      // Check if currently selected team is still available in filtered list
      if (selectedTeam.value) {
        const selectedTeamId = parseInt(selectedTeam.value);
        const teamStillAvailable = filteredTeams.value.some(
          team => team.id === selectedTeamId
        );
        if (!teamStillAvailable) {
          selectedTeam.value = ''; // Clear if selected team not in filtered list
          matches.value = []; // Clear matches
        }
        // If team is still available, the age group watcher will refetch matches
      }
    });

    // Watch for tab changes to refetch matches
    watch(selectedViewTab, () => {
      fetchMatches();
    });

    // Watch for team changes to fetch matches (My Club tab)
    watch(selectedTeam, () => {
      if (selectedViewTab.value === 'myclub') {
        fetchMatches();
      }
    });

    // Watch for season changes to refetch matches
    watch(selectedSeasonId, () => {
      // Which leagues are worth offering depends on the season, and so does
      // which of a club's teams are worth showing.
      fetchLeagues();
      fetchMatches();
    });

    // Watch for age group changes to refetch matches
    watch(selectedAgeGroupId, () => {
      fetchMatches();
    });

    // Watch for week offset changes to refetch matches for All Matches view
    watch(weekOffset, () => {
      if (selectedViewTab.value === 'all') {
        fetchMatches();
        fetchMotw();
      }
    });

    // A team that does not belong to the newly selected club is stale, so it
    // goes — but a team that does belong to it is the whole point of the
    // selection (SB-1114).
    //
    // Clicking a club on the Table sets the club and its team together in one
    // synchronous block, and a watcher flushes a microtask later. Clearing
    // unconditionally wiped the team it had just been handed, which left My
    // Club with a club, no team, and nothing downstream of the team: no
    // heading, no division chip, no Season Summary, no Last 5, no Result
    // column. A remembered My Club selection lost its team the same way.
    watch(selectedClubId, clubId => {
      const current = teams.value.find(
        team => Number(team.id) === Number(selectedTeam.value)
      );
      if (current && Number(current.club_id) === Number(clubId)) return;

      selectedTeam.value = '';
      matches.value = [];
    });

    // Watch for auth changes to auto-select player's team
    watch(
      () => authStore.userTeamId,
      newTeamId => {
        if (newTeamId && teams.value.length > 0) {
          const playerTeam = filteredTeams.value.find(
            team => team.id === newTeamId
          );
          if (playerTeam) {
            selectedTeam.value = String(newTeamId);
          }
        }
      }
    );

    // What both layouts draw: a band per division for every club's matches, one
    // plain list for a single team.
    const matchSections = computed(() =>
      selectedViewTab.value === 'all'
        ? [
            {
              key: 'homegrown',
              label: 'HOMEGROWN DIVISION',
              class: 'bg-brand-600 text-white',
              matches: homegrownMatches.value,
            },
            {
              key: 'academy',
              label: 'ACADEMY DIVISION',
              class: 'bg-pitch text-white',
              matches: academyMatches.value,
            },
            {
              key: 'other',
              label: 'OTHER MATCHES',
              class: 'bg-surface-alt text-fg',
              matches: otherMatches.value,
            },
          ].filter(section => section.matches.length > 0)
        : [{ key: 'team', matches: sortedGames.value }]
    );

    // Rule lives in utils/matchPermissions so the tournament rows enforce the
    // same one (SB-906). League matches carry no club on the match, so the
    // club comes from the teams list this view already loaded.
    const canEditGame = match =>
      canEditMatch(
        match,
        {
          isAdmin: authStore.isAdmin.value,
          isClubManager: authStore.isClubManager.value,
          isTeamManager: authStore.isTeamManager.value,
          clubId: authStore.userClubId.value,
          teamId: authStore.userTeamId.value,
        },
        {
          resolveClubId: teamId =>
            teams.value.find(t => t.id === teamId)?.club_id ?? null,
        }
      );

    const editMatch = match => {
      editingMatch.value = match;
      showEditModal.value = true;
    };

    // A match's details are a page of their own (SB-2171). A Match of the
    // Week pick carries its blurb along.
    const router = useRouter();
    const viewMatch = match =>
      openMatch(router, match.id, { motw: motwPickFor(match.id) });

    const { motwSlotKey, motwPickFor, isMotw, fetchMotw, ...matchOfTheWeek } =
      useMatchOfTheWeek({
        authStore,
        router,
        ageGroups,
        selectedAgeGroupId,
        selectedDivisionIds,
        visibleDivisions,
        weekStart: () => weekBoundaries(weekOffset.value).start_date,
      });

    // A different age group or pool is a different slot. Waits for the filter
    // restore, which makes the first fetch itself.
    watch(motwSlotKey, () => {
      if (filtersRestored.value) fetchMotw();
    });

    const closeEditModal = () => {
      showEditModal.value = false;
      editingMatch.value = null;
    };

    const onGameUpdated = updatedMatch => {
      console.log('MatchesView - Received updated match:', updatedMatch);

      // Scoring the featured match is exactly when the strip's answer
      // changes — from a countdown to a result — so re-read it rather than
      // leaving a stale "kicks off in 2 hours" above a match that finished.
      if (updatedMatch && isMotw(updatedMatch)) {
        fetchMotw();
      }

      if (updatedMatch && updatedMatch.id) {
        // Update the match in the local array immediately
        const index = matches.value.findIndex(m => m.id === updatedMatch.id);
        if (index !== -1) {
          console.log(
            'MatchesView - Updating match in local array at index:',
            index
          );
          matches.value[index] = updatedMatch;
          // Force reactivity by creating a new array reference
          matches.value = [...matches.value];
        } else {
          console.log(
            'MatchesView - Match not found in local array, will refetch'
          );
          // Fallback to refetching if match not found
          fetchMatches();
        }
      } else {
        // Fallback: Refresh the matches list if no updated match data provided
        console.log('MatchesView - No updated match data, refetching');
        fetchMatches();
      }
    };

    // Watch for live matches and set up auto-refresh
    watch(hasLiveMatches, newValue => {
      // Clear any existing interval
      if (liveMatchRefreshInterval) {
        clearInterval(liveMatchRefreshInterval);
        liveMatchRefreshInterval = null;
      }

      // If there are live matches, set up auto-refresh every 10 seconds
      if (newValue && selectedTeam.value) {
        console.log(
          'Live match detected - enabling auto-refresh every 10 seconds'
        );
        liveMatchRefreshInterval = setInterval(() => {
          console.log('Auto-refreshing match data for live matches...');
          fetchMatches();
        }, 10000); // Refresh every 10 seconds
      } else {
        console.log('No live matches - auto-refresh disabled');
      }
    });

    // Cold loads can resolve the profile after this component mounts, so re-apply
    // the personalized age group when it lands — never over the viewer's own pick.
    watch(
      () => [
        authStore.preferredAgeGroupId?.value,
        authStore.userAgeGroupId?.value,
      ],
      ([preferred, team]) => {
        if ((!preferred && !team) || ageGroupTouched.value) return;
        if (props.filterKey > 0 && props.initialAgeGroupId) return;
        if (!ageGroups.value.length) return;
        selectedAgeGroupId.value = pickDefaultAgeGroupId({
          preferred,
          team,
          ageGroups: ageGroups.value,
        });
      }
    );

    onMounted(async () => {
      // Personalize before the fetches so team/league auto-selection resolves
      // against the viewer's own age group rather than the U14 fallback
      // (SB-599): their preference first, then their team's (SB-1286).
      // Checked against the real list once it has loaded, below.
      const early =
        authStore.preferredAgeGroupId?.value ?? authStore.userAgeGroupId?.value;
      if (early && !props.initialAgeGroupId) {
        selectedAgeGroupId.value = early;
      }

      // Pre-select user's club if they have one (club fans, club managers).
      // Done before the fetches so the selectedClubId watcher can't clear the
      // team that fetchTeams auto-selects.
      if (authStore.userClubId.value) {
        selectedClubId.value = authStore.userClubId.value;
      }

      // Seasons first: fetchLeagues asks about the selected season, so
      // fetching them together would race.
      await Promise.all([
        fetchAgeGroups(),
        fetchSeasons(),
        fetchGameTypes(),
        fetchClubs(),
        fetchTeams(),
      ]);
      await fetchLeagues();

      // A preference is stored without a foreign key, so it can name an age
      // group that is gone. Fall through to the next rung rather than leave
      // the dropdown on something it cannot show (SB-1286).
      if (
        !props.initialAgeGroupId &&
        !ageGroups.value.some(ag => ag.id === selectedAgeGroupId.value)
      ) {
        const pick = pickDefaultAgeGroupId({
          preferred: authStore.preferredAgeGroupId?.value,
          team: authStore.userAgeGroupId?.value,
          ageGroups: ageGroups.value,
        });
        if (pick !== null) selectedAgeGroupId.value = pick;
      }

      // Apply initial filters from props if provided (navigation from FanProfile
      // or from clicking a team on the League Table)
      if (props.filterKey > 0) {
        // The address's view; a link to a team's schedule opens My Club.
        if (props.initialViewTab) {
          selectedViewTab.value = props.initialViewTab;
        } else if (
          props.initialTeamId ||
          props.initialClubId ||
          props.initialLeagueId ||
          props.initialDivisionId
        ) {
          selectedViewTab.value = 'myclub';
        }

        if (props.initialAgeGroupId) {
          selectedAgeGroupId.value = props.initialAgeGroupId;
        }
        if (props.initialSeasonId) {
          selectedSeasonId.value = props.initialSeasonId;
        }
        if (props.initialMatchTypeId !== undefined) {
          selectedMatchTypeId.value = props.initialMatchTypeId;
        }
        if (props.initialLeagueId) {
          selectedLeagueId.value = props.initialLeagueId;
        }
        // initialDivisionId deliberately does NOT become a filter (SB-1116).
        //
        // A conference scopes a *table*; this lands on My Club, which is one
        // team's schedule, and that schedule is the same one whichever table
        // you arrived from. Pinning it hid Metropolitan Oval's five Flex
        // fixtures — they sit in the Empire conference, the chips are built
        // from the rows that survive the conference filter, and a competition
        // with no rows gets no chip. Five fixtures gone, and no Flex chip to
        // reveal them.
        //
        // The same trap SB-849 fixed one filter over: handleNavigateToTeam
        // sends matchTypeId: null because "pinning League here hid their Flex
        // fixtures behind a filter they had not chosen".
        //
        // The prop still arrives, and team resolution below still reads it —
        // a club can field more than one team at an age group.
        if (props.initialClubId) {
          selectedClubId.value = props.initialClubId;
        }

        // Resolve team. Prefer explicit team id; fall back to
        // (club_id, age_group_id, league_id, division_id) lookup.
        let resolvedTeam = null;
        if (props.initialTeamId) {
          resolvedTeam = teams.value.find(
            t => Number(t.id) === Number(props.initialTeamId)
          );
        }
        if (!resolvedTeam && selectedClubId.value && props.initialLeagueId) {
          resolvedTeam = teams.value.find(team => {
            if (Number(team.club_id) !== Number(selectedClubId.value))
              return false;
            return teamDivisions(team, selectedAgeGroupId.value).some(
              division =>
                Number(division.league_id) === Number(props.initialLeagueId) &&
                (!props.initialDivisionId ||
                  Number(division.id) === Number(props.initialDivisionId))
            );
          });
        }
        if (resolvedTeam) {
          if (!selectedClubId.value) {
            selectedClubId.value = resolvedTeam.club_id;
          }
          selectedTeam.value = String(resolvedTeam.id);
        }
      }

      // Restore what the viewer last had, unless they arrived here by
      // clicking a specific team — that means *that* team, not where they
      // were last (SB-1112). Split around fetchMatches because age group and
      // season drive the query, while the division chips and the competition
      // filter the rows it returns and cannot be checked until they exist.
      //
      // An address that names filters wins (SB-2172). One that names a team
      // — directly, or by club / league / conference as a profile's link
      // does — means that schedule, so memory is not read at all; otherwise
      // memory fills in only what the address leaves out.
      const linked = props.filterKey > 0;
      const namesSchedule =
        props.initialTeamId ||
        props.initialClubId ||
        props.initialLeagueId ||
        props.initialDivisionId;
      const saved = linked && namesSchedule ? null : filterMemory.load();
      const named = {
        ageGroupId: linked && props.initialAgeGroupId != null,
        seasonId: linked && props.initialSeasonId != null,
        viewTab: linked && !!props.initialViewTab,
        divisionIds: linked && props.initialDivisionIds != null,
        matchTypeId: linked && props.initialMatchTypeId !== undefined,
      };

      if (saved) {
        const ageGroupId = named.ageGroupId
          ? null
          : knownId(saved.ageGroupId, ageGroups.value);
        if (ageGroupId !== null) {
          selectedAgeGroupId.value = ageGroupId;
          // Otherwise SB-599's late-profile watcher yanks it back to the
          // viewer's own age group a beat after it restores.
          ageGroupTouched.value = true;
        }

        const seasonId = named.seasonId
          ? null
          : knownId(saved.seasonId, seasons.value);
        if (seasonId !== null) selectedSeasonId.value = seasonId;

        if (
          !named.viewTab &&
          (saved.viewTab === 'myclub' || saved.viewTab === 'all')
        ) {
          selectedViewTab.value = saved.viewTab;
        }

        const clubId = knownId(saved.clubId, clubs.value);
        if (clubId !== null) selectedClubId.value = clubId;

        const teamId = knownId(saved.teamId, teams.value);
        if (teamId !== null) selectedTeam.value = String(teamId);
      }

      // Fetch matches for the default "All Matches" tab with current week
      await fetchMatches();

      // Divisions come from the matches on screen, so an id from a season
      // the viewer no longer has simply is not there — drop it and keep the
      // rest. All of them gone lands on [], which is every division.
      if (named.divisionIds) {
        selectedDivisionIds.value = keepKnownIds(
          props.initialDivisionIds,
          visibleDivisions.value
        );
      } else if (saved) {
        selectedDivisionIds.value = keepKnownIds(
          saved.divisionIds,
          visibleDivisions.value
        );
      }

      // A competition with no chip has no matches here, and selecting it
      // would filter the list to nothing with no chip lit to explain why.
      const chipValues = matchTypeChips.value.map(chip => chip.value);
      if (named.matchTypeId) {
        if (!chipValues.includes(selectedMatchTypeId.value)) {
          selectedMatchTypeId.value = null;
        }
      } else if (saved && chipValues.includes(saved.matchTypeId ?? null)) {
        selectedMatchTypeId.value = saved.matchTypeId ?? null;
      }

      filtersRestored.value = true;
      emitFilters();
      // Not awaited: the hero is decoration on top of the schedule, and the
      // table should never wait on it to paint.
      fetchMotw();
    });

    const currentFilters = () => ({
      ageGroupId: selectedAgeGroupId.value,
      seasonId: selectedSeasonId.value,
      divisionIds: selectedDivisionIds.value,
      matchTypeId: selectedMatchTypeId.value,
      viewTab: selectedViewTab.value,
      clubId: selectedClubId.value,
      teamId: selectedTeam.value ? Number(selectedTeam.value) : null,
    });
    const emitFilters = () => emit('filters-changed', currentFilters());

    // Remember the filters for the next visit. Not the week: opening the app
    // on a matchday and being shown a fortnight ago is not a memory anyone
    // asked for, and the date is the one filter with a sane default (SB-1112).
    watch(
      [
        selectedAgeGroupId,
        selectedSeasonId,
        selectedDivisionIds,
        selectedMatchTypeId,
        selectedViewTab,
        selectedClubId,
        selectedTeam,
      ],
      () => {
        if (!filtersRestored.value) return;
        filterMemory.save(currentFilters());
        emitFilters();
      },
      { deep: true }
    );

    // ── SB-66: Realtime updates for in-progress match rows ──
    // The existing 10s polling fallback (above) is kept for safety, but
    // realtime gives instant updates when another device posts a goal /
    // card / clock event, so a second device showing the schedule no
    // longer needs a manual refresh during a live game.
    const realtimeMatchSubs = new Map(); // matchId → handle

    function applyMatchUpdate(newRow) {
      const idx = matches.value.findIndex(m => m.id === newRow.id);
      if (idx !== -1) {
        // Preserve joined display fields (home_team_name etc.) — the
        // payload only carries raw `matches` row columns.
        matches.value[idx] = { ...matches.value[idx], ...newRow };
      }
    }

    function reconcileRealtimeSubs(currentMatches) {
      const liveIds = new Set(
        (currentMatches || [])
          .filter(m => m.match_status === 'in_progress' && m.id)
          .map(m => m.id)
      );
      // Drop subscriptions for matches no longer live or no longer in view.
      for (const [id, handle] of realtimeMatchSubs) {
        if (!liveIds.has(id)) {
          handle.unsubscribe();
          realtimeMatchSubs.delete(id);
        }
      }
      // Add subscriptions for newly-live matches.
      for (const id of liveIds) {
        if (!realtimeMatchSubs.has(id)) {
          realtimeMatchSubs.set(id, subscribeToMatch(id, applyMatchUpdate));
        }
      }
    }

    watch(matches, reconcileRealtimeSubs, { deep: false });

    // Clean up interval + realtime subs on component unmount
    onUnmounted(() => {
      if (liveMatchRefreshInterval) {
        clearInterval(liveMatchRefreshInterval);
        liveMatchRefreshInterval = null;
      }
      for (const handle of realtimeMatchSubs.values()) {
        handle.unsubscribe();
      }
      realtimeMatchSubs.clear();
    });

    // The closed filter panel's one line (SB-1714): only what narrows the
    // list. "All" competitions and no conference picked narrow nothing.
    const filterSummaryText = computed(() => {
      const nameOf = (list, id) =>
        (list || []).find(item => item.id === id)?.name ?? null;
      const myClub = selectedViewTab.value === 'myclub';
      const team = myClub
        ? teams.value.find(t => t.id === parseInt(selectedTeam.value))
        : null;
      const chip = matchTypeChips.value.find(isChipSelected);
      const conferences = visibleDivisions.value
        .filter(d => selectedDivisionIds.value.includes(d.id))
        .map(d => d.name);
      return filterSummary([
        myClub ? nameOf(clubs.value, selectedClubId.value) : null,
        team?.name ?? null,
        nameOf(seasons.value, selectedSeasonId.value),
        nameOf(ageGroups.value, selectedAgeGroupId.value),
        chip && chip.value !== null ? chip.label : null,
        listSummary(conferences, 'conferences'),
      ]);
    });

    return {
      VIEW_TABS,
      authStore,
      teams,
      matchTypes,
      ageGroups,
      seasons,
      sortedGames,
      homegrownMatches,
      academyMatches,
      otherMatches,
      filteredAgeGroups,
      filteredClubs,
      selectedViewTab,
      selectedTeam,
      selectedTeamId,
      selectedClubId,
      selectedLeagueId,
      selectedAgeGroupId,
      selectAgeGroup,
      selectedSeasonId,
      selectedMatchTypeId,
      matchTypeChips,
      selectedDivisionIds,
      conferenceGroups,
      weekOffset,
      weekRangeDisplay,
      filteredTeamsByLeague,
      selectedTeamLeagueInfo,
      selectedSeasonName,
      error,
      loading,
      filterSummaryText,
      seasonStats,
      getSelectedTeamName,
      getTeamDisplayWithContext,
      matchSections,
      canEditGame,
      editMatch,
      viewMatch,
      closeEditModal,
      onGameUpdated,
      showEditModal,
      editingMatch,
      isMotw,
      ...matchOfTheWeek,
    };
  },
};
</script>
