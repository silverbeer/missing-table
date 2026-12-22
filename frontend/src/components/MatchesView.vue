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
import { ref, onMounted, computed, watch, nextTick } from 'vue';
import {
  byTopLeague,
  conferenceGroupsOf,
  matchInType,
  matchTypeChipsFor,
  qualifyingTypeIdsOf,
  visibleDivisionsOf,
} from '@/utils/matchFilters';
import {
  ageGroupsWithTeams,
  clubsSharingLeagues,
  sortTeamsByLeague as sortByLeague,
  teamLabelFor,
  teamLeagueInfo,
} from '@/utils/teamPicker';
import { useAuthStore } from '@/stores/auth';
import { getApiBaseUrl } from '../config/api';
import { pickDefaultAgeGroupId } from '../utils/defaultAgeGroup';
import {
  addressFromProps,
  earlyFilters,
  readsMemory,
  rowFilters,
  startFilters,
} from '../utils/matchesStartFilters';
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
import {
  useAgeGroups,
  useLeagues,
  useSeasons,
} from '@/composables/useFilterLists';
import { useMatchOfTheWeek } from '@/composables/useMatchOfTheWeek';
import { useLiveRows } from '@/composables/useLiveRows';
import { canEditMatch } from '@/utils/matchPermissions';
import { useFilterMemory } from '@/composables/useFilterMemory';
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
    const { ageGroups, load: loadAgeGroups } = useAgeGroups();
    const { seasons, load: loadSeasons } = useSeasons();
    const matchTypes = ref([]);
    const { leagues, load: loadLeagues } = useLeagues();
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
      qualifyingTypeIdsOf(matchTypes.value)
    );
    // One predicate for the match list and the season summary.
    const matchInSelectedType = match =>
      matchInType(match, selectedMatchTypeId.value, qualifyingTypeIds.value);

    // Matches for the current team/age/season, before any competition filter —
    // the population the chip counts describe.
    const matchesBeforeTypeFilter = computed(() => {
      if (!matches.value || !Array.isArray(matches.value)) return [];
      return matches.value.filter(
        m => m && m.match_date && matchInSelectedDivisions(m)
      );
    });

    // One chip per competition present, plus Qualifying, Power Rating and All.
    const matchTypeChips = computed(() =>
      matchTypeChipsFor(matchesBeforeTypeFilter.value, matchTypes.value)
    );

    const isChipSelected = chip => selectedMatchTypeId.value === chip.value;

    const weekOffset = ref(0); // 0 = current week, -1 = last week, +1 = next week

    const error = ref(null);
    const loading = ref(true);
    const showEditModal = ref(false);
    const editingMatch = ref(null);

    const fetchAgeGroups = () => loadAgeGroups();

    const fetchSeasons = async () => {
      // Default to the admin-set current season (falls back to newest).
      const current = await loadSeasons();
      if (current) selectedSeasonId.value = current.id;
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
    const fetchLeagues = () => loadLeagues(selectedSeasonId.value);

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

    // The conferences of the matches on screen.
    const visibleDivisions = computed(() => visibleDivisionsOf(matches.value));

    // Conferences by competition, League first (utils/matchFilters).
    const conferenceGroups = computed(() =>
      conferenceGroupsOf(
        visibleDivisions.value,
        leagues.value,
        matchTypes.value
      )
    );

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
      return clubsSharingLeagues(clubs.value, teams.value, clubId);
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

            // Fetch matches for the user's team, unless start-up is still
            // settling the filters: onMounted fetches once they have.
            if (matchesStarted.value) await fetchMatches();
          }
        }
      } catch (err) {
        console.error('Error fetching teams:', err);
        error.value = err.message;
      } finally {
        loading.value = false;
      }
    };

    // Which /api/matches query the filters describe. The filter watchers fetch
    // only when it changes, so start-up and a filter that lands on the same
    // query make one request, not one per watcher (SB-2282).
    const matchesQueryKey = computed(() =>
      selectedViewTab.value === 'all'
        ? `all:${weekOffset.value}:${selectedSeasonId.value}:${selectedAgeGroupId.value}`
        : `myclub:${selectedTeam.value}:${selectedSeasonId.value}:${selectedAgeGroupId.value}`
    );
    // Set when onMounted has applied the start-up filters; before then the
    // watchers leave fetching to onMounted.
    const matchesStarted = ref(false);
    let requestedQueryKey = null;
    let matchesRequestSeq = 0;

    // Only the newest request's rows are applied: a slow, older response
    // must not overwrite a newer one (SB-2282).
    const fetchMatches = async () => {
      requestedQueryKey = matchesQueryKey.value;
      const seq = ++matchesRequestSeq;
      const rows = await requestMatches();
      if (rows !== undefined && seq === matchesRequestSeq) matches.value = rows;
    };

    const fetchMatchesIfQueryChanged = () => {
      if (!matchesStarted.value) return;
      if (matchesQueryKey.value === requestedQueryKey) return;
      fetchMatches();
    };

    // The rows for the current filters, or undefined when the request failed.
    const requestMatches = async () => {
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
          return await authStore.apiRequest(url);
        } catch (err) {
          error.value = err.message;
          return undefined;
        }
      }

      // My Club view - fetch team-specific matches
      if (!selectedTeam.value) {
        // No team selected yet in My Club tab
        return [];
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
        return await authStore.apiRequest(url);
      } catch (err) {
        error.value = err.message;
        return undefined;
      }
    };

    const onTeamChange = () => {
      fetchMatchesIfQueryChanged();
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
    const filteredAgeGroups = computed(() =>
      ageGroupsWithTeams(ageGroups.value, teams.value)
    );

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
    const getTeamDisplayWithContext = team =>
      teamLabelFor(team, selectedAgeGroupId.value, selectedLeagueId.value);

    // Sort teams by league name, then by team name
    const sortTeamsByLeague = list =>
      sortByLeague(list, selectedAgeGroupId.value, selectedLeagueId.value);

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
    const selectedTeamLeagueInfo = computed(() =>
      selectedTeam.value
        ? teamLeagueInfo(
            teams.value.find(t => t.id === parseInt(selectedTeam.value)),
            selectedAgeGroupId.value,
            selectedLeagueId.value
          )
        : null
    );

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
    const leagueGroups = computed(() =>
      selectedViewTab.value === 'all'
        ? byTopLeague(getFilteredGames(), leagues.value)
        : { homegrown: [], academy: [], other: [] }
    );
    const homegrownMatches = computed(() => leagueGroups.value.homegrown);
    const academyMatches = computed(() => leagueGroups.value.academy);
    const otherMatches = computed(() => leagueGroups.value.other);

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

    // One watcher over the query the filters describe (tab, week, team,
    // season, age group) fetches matches when it changes (SB-2282).
    watch(matchesQueryKey, fetchMatchesIfQueryChanged);

    // Which leagues are worth offering depends on the season, and so does
    // which of a club's teams are worth showing.
    watch(selectedSeasonId, () => {
      fetchLeagues();
    });

    watch(weekOffset, () => {
      if (selectedViewTab.value === 'all') fetchMotw();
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

    // Polling and realtime while a match is on (composables/useLiveRows).
    useLiveRows({ matches, hasLiveMatches, selectedTeam, fetchMatches });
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

    // Apply what a start-up rule decided (SB-2281). Absent keys stay as they
    // are; the rules themselves live in utils/matchesStartFilters.js.
    const applyFilters = patch => {
      if ('ageGroupId' in patch) selectedAgeGroupId.value = patch.ageGroupId;
      if (patch.ageGroupTouched) ageGroupTouched.value = true;
      if ('seasonId' in patch) selectedSeasonId.value = patch.seasonId;
      if ('viewTab' in patch) selectedViewTab.value = patch.viewTab;
      if ('matchTypeId' in patch) selectedMatchTypeId.value = patch.matchTypeId;
      if ('leagueId' in patch) selectedLeagueId.value = patch.leagueId;
      if ('clubId' in patch) selectedClubId.value = patch.clubId;
      if ('teamId' in patch) selectedTeam.value = patch.teamId;
      if ('divisionIds' in patch) selectedDivisionIds.value = patch.divisionIds;
    };

    const viewerProfile = () => ({
      preferredAgeGroupId: authStore.preferredAgeGroupId?.value,
      teamAgeGroupId: authStore.userAgeGroupId?.value,
      clubId: authStore.userClubId.value,
    });

    onMounted(async () => {
      const address = addressFromProps(props);

      // Before the fetches, so team and league auto-selection resolve
      // against the viewer's own age group and club.
      applyFilters(earlyFilters({ address, profile: viewerProfile() }));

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

      // The address, then memory, then the profile. Split around
      // fetchMatches: age group and season drive the query, while the
      // division chips and the competition filter the rows it returns.
      const saved = readsMemory(address) ? filterMemory.load() : null;
      applyFilters(
        startFilters({
          address,
          saved,
          profile: viewerProfile(),
          current: {
            ageGroupId: selectedAgeGroupId.value,
            clubId: selectedClubId.value,
          },
          ageGroups: ageGroups.value,
          seasons: seasons.value,
          clubs: clubs.value,
          teams: teams.value,
        })
      );

      // The one start-up fetch, for the filters as start-up left them.
      matchesStarted.value = true;
      await fetchMatches();

      applyFilters(
        rowFilters({
          address,
          saved,
          matchTypeId: selectedMatchTypeId.value,
          visibleDivisions: visibleDivisions.value,
          chipValues: matchTypeChips.value.map(chip => chip.value),
        })
      );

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
