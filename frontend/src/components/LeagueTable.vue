<template>
  <div>
    <TableFilters
      v-model:match-type="selectedMatchType"
      v-model:season-id="selectedSeasonId"
      v-model:division-id="selectedDivisionId"
      :summary="filterSummaryText"
      :age-groups="ageGroups"
      :age-group-id="selectedAgeGroupId"
      :leagues="leagues"
      :league-id="selectedLeagueId"
      :competition-chips="competitionChips"
      :seasons="seasons"
      :divisions="divisions"
      @select-age-group="selectAgeGroup"
      @select-league="selectLeague"
    />

    <!-- Playoff bracket toggle -->
    <div v-if="bracketExists" class="mb-4 flex justify-end">
      <AppButton @click="showBracket = !showBracket">
        {{ showBracket ? 'Show Table' : 'Show Play-off Bracket' }}
      </AppButton>
    </div>

    <!-- Playoff Bracket View -->
    <PlayoffBracket
      v-if="
        showBracket &&
        selectedLeagueId &&
        selectedSeasonId &&
        selectedAgeGroupId
      "
      :leagueId="selectedLeagueId"
      :seasonId="selectedSeasonId"
      :ageGroupId="selectedAgeGroupId"
    />

    <!--
      A combined view is a record, not a standing: Flex brackets cut across
      Homegrown divisions, so a team's Qualifying points include results
      against opponents this table does not list. SB-834 returns the count;
      rendering it is what keeps the table honest, per CLAUDE.md — a cross-team
      statistic ships with its coverage or it does not ship.
    -->
    <div
      v-if="!showBracket && coverageLabel"
      class="mb-3 px-3 py-2 rounded-md bg-surface-alt text-fg-muted text-sm"
      data-testid="coverage-note"
    >
      {{ coverageLabel }}
    </div>

    <!--
      Flex has no draws: a match level after regulation goes to penalties, and
      the shootout is worth points (winner 2, loser 1). Which competitions do
      that comes from the API, so a table showing 1W 2D = 7 can say why
      (SB-1027).
    -->
    <div
      v-if="!showBracket && shootoutCompetitions.length > 0"
      class="mb-3 px-3 py-2 rounded-md bg-surface-alt text-fg-muted text-sm"
      data-testid="shootout-note"
    >
      {{ shootoutLabel }}
    </div>

    <div v-if="!showBracket" class="overflow-x-auto">
      <!-- Loading State -->
      <EmptyState v-if="loading" role="status" data-testid="loading-indicator"
        >Loading table data...</EmptyState
      >

      <!-- Error State -->
      <EmptyState v-else-if="error" role="alert" data-testid="error-message"
        >Error: {{ error }}</EmptyState
      >

      <!--
        Empty table (SB-1043). A bare header is the loading-skeleton failure:
        it promises rows that are not coming. Say which of the two empties
        this is — fixtures exist and none are played, or there are none.
      -->
      <EmptyState
        v-else-if="tableData.length === 0"
        data-testid="empty-table"
        >{{ emptyTableLabel }}</EmptyState
      >

      <StandingsTable
        v-else
        :rows="tableData"
        :show-qop="hasQopData"
        :team-label="getTeamDisplayName"
        @select-team="handleTeamClick"
      />
    </div>
  </div>
</template>

<script>
import { computed, onMounted, ref, watch } from 'vue';
import { useAuthStore } from '../stores/auth';
import { getApiBaseUrl } from '../config/api';
import { pickDefaultAgeGroupId } from '../utils/defaultAgeGroup';
import { useFilterMemory, knownId } from '../composables/useFilterMemory';
import { useStandings } from '../composables/useStandings';
import PlayoffBracket from './PlayoffBracket.vue';
import StandingsTable from './table/StandingsTable.vue';
import TableFilters from './table/TableFilters.vue';
import AppButton from './ui/AppButton.vue';
import EmptyState from './ui/EmptyState.vue';
import { defaultLeagueId } from '../utils/referenceLists';
import { filterSummary } from '../utils/filterSummary';
import {
  coverageText,
  emptyTableText,
  shootoutText,
} from '../utils/tableLabels';
import { teamDivisionFor } from '../utils/teamDivisions';

/**
 * The Table tab. Where the selection starts — the address, what this viewer
 * had last, their own team — and what goes back to the address. The requests
 * behind it are useStandings, the filters TableFilters (SB-2269).
 */
export default {
  name: 'LeagueTable',
  components: {
    AppButton,
    EmptyState,
    PlayoffBracket,
    StandingsTable,
    TableFilters,
  },
  props: {
    initialAgeGroupId: {
      type: Number,
      default: null,
    },
    initialLeagueId: {
      type: Number,
      default: null,
    },
    initialDivisionId: {
      type: Number,
      default: null,
    },
    // From the address (SB-2172): `/?season=&type=`.
    initialSeasonId: {
      type: Number,
      default: null,
    },
    initialMatchType: {
      type: String,
      default: null,
    },
    // > 0 when the address (or a link) names filters.
    filterKey: {
      type: Number,
      default: 0,
    },
  },
  // `filters-changed`: what is on screen, for the address (SB-2172).
  emits: ['navigate-to-team', 'filters-changed'],
  setup(props, { emit }) {
    const authStore = useAuthStore();
    // Registers the cascade's watchers, so it comes before this tab's own.
    const {
      tableData,
      ageGroups,
      loadAgeGroups,
      leagues,
      divisions,
      seasons,
      loadSeasons,
      selectedAgeGroupId,
      selectedLeagueId,
      selectedDivisionId,
      selectedSeasonId,
      error,
      loading,
      competitions,
      selectedMatchType,
      competitionChips,
      coverage,
      hasQopData,
      qopWeekOf,
      bracketExists,
      showBracket,
      fetchLeagues,
      selectLeague,
      refresh,
      checkBracketExists,
    } = useStandings();

    const teams = ref([]); // Store all teams for name→id mapping
    // True once the viewer picks an age group themselves, so a late-arriving
    // profile can't yank the table back to their own age group (SB-599).
    const ageGroupTouched = ref(false);
    const selectAgeGroup = id => {
      ageGroupTouched.value = true;
      selectedAgeGroupId.value = id;
    };

    // What this viewer last had on this tab (SB-1112). Written only after the
    // restore has run, so the defaults this component mounts with cannot
    // overwrite the memory before anyone sees it.
    const filterMemory = useFilterMemory(
      'table',
      () => authStore.state?.profile?.id ?? authStore.state?.user?.id ?? null
    );
    const filtersRestored = ref(false);

    // Computed property for selected league name
    const selectedLeagueName = computed(() => {
      const league = leagues.value.find(l => l.id === selectedLeagueId.value);
      return league ? league.name : '';
    });

    const fetchAgeGroups = async () => {
      if (!(await loadAgeGroups())) return;
      // The viewer's preference, then their team's age group, then U14
      // (SB-1286). A remembered pick overrides this later in onMounted.
      const pick = pickDefaultAgeGroupId({
        preferred: authStore.preferredAgeGroupId?.value,
        team: authStore.userAgeGroupId?.value,
        ageGroups: ageGroups.value,
      });
      if (pick !== null) selectedAgeGroupId.value = pick;
    };

    const fetchTeams = async () => {
      try {
        const data = await authStore.apiRequest(`${getApiBaseUrl()}/api/teams`);
        teams.value = data;
      } catch (err) {
        console.error('Error fetching teams:', err);
      }
    };

    // Filter leagues to only those where the user's club has teams
    const filterLeaguesByClub = () => {
      const clubId = authStore.userClubId.value;
      if (authStore.isAdmin.value || !clubId) return;

      const clubLeagueIds = new Set(
        teams.value
          .filter(t => t.club_id === clubId && t.league_id)
          .map(t => t.league_id)
      );

      if (clubLeagueIds.size > 0) {
        leagues.value = leagues.value.filter(l => clubLeagueIds.has(l.id));
        // Re-select default if current selection was filtered out
        selectedLeagueId.value = defaultLeagueId(
          leagues.value,
          selectedLeagueId.value
        );
      }
    };

    const fetchSeasons = async () => {
      // Default to the admin-set current season (falls back to newest).
      const current = await loadSeasons();
      if (current) selectedSeasonId.value = current.id;
    };

    const getTeamDisplayName = teamName => {
      return teamName;
    };

    const handleTeamClick = row => {
      if (!row.team_id) return;
      emit('navigate-to-team', {
        teamId: row.team_id,
        clubId: row.club_id,
        ageGroupId: selectedAgeGroupId.value,
        leagueId: selectedLeagueId.value,
        divisionId: selectedDivisionId.value,
        seasonId: selectedSeasonId.value,
        // The competition on screen carries to Fixtures (SB-2187): the
        // combined chip as 'qualifying', one competition as its id.
        matchTypeId:
          selectedMatchType.value === 'qualifying'
            ? 'qualifying'
            : ((competitions.value || []).find(
                c => c.name === selectedMatchType.value
              )?.id ?? null),
      });
    };

    const outsideTableMatches = computed(
      () => coverage.value?.matches_vs_outside_table || 0
    );
    const shootoutCompetitions = computed(
      () => coverage.value?.shootout_points || []
    );
    const shootoutLabel = computed(() =>
      shootoutText(shootoutCompetitions.value)
    );
    const coverageLabel = computed(() => coverageText(coverage.value));
    const emptyTableLabel = computed(() => emptyTableText(coverage.value));

    // Watch for filterKey changes to apply external filters (from team card clicks)
    watch(
      () => props.filterKey,
      async newKey => {
        if (newKey > 0 && props.initialLeagueId) {
          console.log('Applying external filters:', {
            ageGroupId: props.initialAgeGroupId,
            leagueId: props.initialLeagueId,
            divisionId: props.initialDivisionId,
          });

          if (props.initialAgeGroupId) {
            selectedAgeGroupId.value = props.initialAgeGroupId;
          }
          // League and conference, then re-read what is offered; the
          // requested conference is kept when it has fixtures.
          selectLeague(props.initialLeagueId);
          if (props.initialDivisionId) {
            selectedDivisionId.value = props.initialDivisionId;
          }
          await refresh();
        }
      }
    );

    // On a cold load the profile can resolve after this component mounts, so the
    // personalization in fetchAgeGroups() has nothing to read. Re-apply it when the
    // profile lands — but never over a choice the viewer already made (SB-599).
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

        // The roster row's league/division belong to the team's age group;
        // applied to a different preferred age group they would mismatch.
        const personalLeagueId = authStore.userLeagueId?.value;
        const personalDivisionId = authStore.userDivisionId?.value;
        if (
          personalLeagueId &&
          personalDivisionId &&
          selectedAgeGroupId.value === team
        ) {
          selectLeague(personalLeagueId);
          selectedDivisionId.value = personalDivisionId;
          refresh();
        }
      }
    );

    onMounted(async () => {
      console.log('LeagueTable component mounted');
      console.log('Initial props:', {
        initialAgeGroupId: props.initialAgeGroupId,
        initialLeagueId: props.initialLeagueId,
        initialDivisionId: props.initialDivisionId,
        filterKey: props.filterKey,
      });

      // Seasons first: which leagues are worth offering depends on the season,
      // so fetching them together would race.
      await Promise.all([fetchAgeGroups(), fetchSeasons(), fetchTeams()]);
      await fetchLeagues();

      // Filter leagues to user's club before selecting defaults
      filterLeaguesByClub();

      // What the viewer last had here, unless they arrived by clicking a
      // specific team — that means *that* team, not where they were last
      // (SB-1112). Division and competition are set raw: fetchDivisions and
      // fetchCompetitions, which refresh() runs below, already drop a
      // selection this division no longer offers, so a stale one falls back
      // the same way any other does.
      //
      // An address that names filters wins (SB-2172). One that names a
      // league means that table, so memory is not read at all; otherwise
      // memory fills in what the address leaves out.
      const linked = props.filterKey > 0;
      const saved =
        linked && props.initialLeagueId ? null : filterMemory.load();
      let restoredLeague = false;

      if (saved) {
        const ageGroupId = knownId(saved.ageGroupId, ageGroups.value);
        if (ageGroupId !== null) {
          selectedAgeGroupId.value = ageGroupId;
          // Otherwise SB-599's late-profile watcher yanks it back to the
          // viewer's own age group a beat after it restores.
          ageGroupTouched.value = true;
        }

        const seasonId = knownId(saved.seasonId, seasons.value);
        if (seasonId !== null) selectedSeasonId.value = seasonId;

        const leagueId = knownId(saved.leagueId, leagues.value);
        if (leagueId !== null) {
          selectLeague(leagueId);
          restoredLeague = true;
          if (saved.divisionId) selectedDivisionId.value = saved.divisionId;
          if (saved.matchType) selectedMatchType.value = saved.matchType;
        }
      }

      // The address's age group and season, over anything remembered.
      if (linked) {
        const ageGroupId = knownId(props.initialAgeGroupId, ageGroups.value);
        if (ageGroupId !== null) {
          selectedAgeGroupId.value = ageGroupId;
          ageGroupTouched.value = true;
        }
        const seasonId = knownId(props.initialSeasonId, seasons.value);
        if (seasonId !== null) selectedSeasonId.value = seasonId;
      }

      // Apply initial filters from props if provided (e.g., from team card click)
      if (linked && props.initialLeagueId) {
        console.log('Applying initial filters from props');
        if (props.initialAgeGroupId) {
          selectedAgeGroupId.value = props.initialAgeGroupId;
        }
        selectLeague(props.initialLeagueId);
        if (props.initialDivisionId) {
          selectedDivisionId.value = props.initialDivisionId;
        }
        // refresh() drops a competition this division does not play.
        if (props.initialMatchType) {
          selectedMatchType.value = props.initialMatchType;
        }
      } else if (restoredLeague) {
        // Restored. Personalizing on top would undo the viewer's own pick.
      } else if (
        !authStore.isAdmin.value &&
        authStore.userCurrentTeamId?.value
      ) {
        // For non-admins without explicit filters, auto-select based on their team.
        // The league/division on their current-season roster row is authoritative
        // (it is age-specific), so prefer it over the team-level lookup (SB-599).
        // Only when the selected age group is the roster row's own: with a
        // different preferred age group, look the division up per age group.
        const personalLeagueId = authStore.userLeagueId?.value;
        const personalDivisionId = authStore.userDivisionId?.value;
        if (
          personalLeagueId &&
          personalDivisionId &&
          selectedAgeGroupId.value === authStore.userAgeGroupId?.value
        ) {
          selectLeague(personalLeagueId);
          selectedDivisionId.value = personalDivisionId;
        } else {
          try {
            // The user's team, for its league and division. The list loaded
            // on mount has it: a second GET /api/teams cost 1.7 MB (SB-2286).
            const allTeams = teams.value.length
              ? teams.value
              : await authStore.apiRequest(`${getApiBaseUrl()}/api/teams`);
            const userTeam = allTeams.find(
              t => t.id === authStore.userCurrentTeamId?.value
            );

            if (userTeam) {
              // Primary division for this age group (home league first);
              // the team may play several (SB-1468).
              const division = teamDivisionFor(
                userTeam,
                selectedAgeGroupId.value
              );
              if (division) {
                selectLeague(division.league_id);
                selectedDivisionId.value = division.id;
              }
            }
          } catch (err) {
            console.error('Error fetching user team info:', err);
          }
        }
      }

      // Competitions for the division, conferences for the competition, then
      // the table — so the first request asks for something this selection
      // actually plays rather than defaulting to League.
      await refresh();
      checkBracketExists();
      filtersRestored.value = true;
      emitFilters();
    });

    const currentFilters = () => ({
      ageGroupId: selectedAgeGroupId.value,
      seasonId: selectedSeasonId.value,
      leagueId: selectedLeagueId.value,
      divisionId: selectedDivisionId.value,
      matchType: selectedMatchType.value,
    });
    const emitFilters = () => emit('filters-changed', currentFilters());

    // Remember the filters for the next visit (SB-1112). Runs after refresh()
    // has reconciled them, so what is stored is what is actually on screen —
    // never a division this competition does not offer.
    watch(
      [
        selectedAgeGroupId,
        selectedSeasonId,
        selectedLeagueId,
        selectedDivisionId,
        selectedMatchType,
      ],
      () => {
        if (!filtersRestored.value) return;
        filterMemory.save(currentFilters());
        emitFilters();
      }
    );

    // The closed filter panel's one line (SB-1714). Every Table filter is
    // single-select and always set, so every part narrows the table.
    const nameOf = (list, id) =>
      (list || []).find(item => item.id === id)?.name ?? null;
    const filterSummaryText = computed(() =>
      filterSummary([
        nameOf(seasons.value, selectedSeasonId.value),
        nameOf(ageGroups.value, selectedAgeGroupId.value),
        nameOf(leagues.value, selectedLeagueId.value),
        competitionChips.value.find(c => c.value === selectedMatchType.value)
          ?.label ?? null,
        nameOf(divisions.value, selectedDivisionId.value),
      ])
    );

    return {
      filterSummaryText,
      tableData,
      hasQopData,
      qopWeekOf,
      competitions,
      competitionChips,
      selectedMatchType,
      coverage,
      outsideTableMatches,
      coverageLabel,
      emptyTableLabel,
      shootoutCompetitions,
      shootoutLabel,
      ageGroups,
      leagues,
      divisions,
      seasons,
      selectedAgeGroupId,
      selectAgeGroup,
      selectedLeagueId,
      selectedLeagueName,
      selectLeague,
      refresh,
      selectedDivisionId,
      selectedSeasonId,
      getTeamDisplayName,
      handleTeamClick,
      error,
      loading,
      bracketExists,
      showBracket,
      authStore,
    };
  },
};
</script>
