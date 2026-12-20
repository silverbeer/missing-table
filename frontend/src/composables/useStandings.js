import { computed, ref, watch } from 'vue';
import { getApiBaseUrl } from '@/config/api';
import {
  useAgeGroups,
  useLeagues,
  useSeasons,
} from '@/composables/useFilterLists';
import { useAuthStore } from '@/stores/auth';
import { defaultLeagueId } from '@/utils/referenceLists';
import { competitionChipsFor, defaultMatchTypeFor } from '@/utils/tableLabels';

/**
 * The Table's selection and what it asks the API for (SB-2269): division,
 * competition, conference, season and age group, the lists offered for each,
 * and the table itself. LeagueTable decides where the selection starts — an
 * address, what the viewer had last, their own team — and this keeps it
 * consistent as it changes.
 *
 * Call once, from setup: it registers the watchers that run the cascade.
 */
export function useStandings() {
  const authStore = useAuthStore();
  const tableData = ref([]);

  const { ageGroups, load: loadAgeGroups } = useAgeGroups();
  const leagues = ref([]); // top-level divisions offered as chips
  // every league, sub-leagues too, for child → parent mapping
  const {
    leagues: allLeagues,
    offered: offeredLeagues,
    load: loadLeagues,
  } = useLeagues();
  const divisions = ref([]);
  const { seasons, load: loadSeasons } = useSeasons();
  const selectedAgeGroupId = ref(2); // Default to U14 (anonymous fallback)
  const selectedLeagueId = ref(null); // Default to first league
  const selectedDivisionId = ref(1); // Default to Northeast
  const selectedSeasonId = ref(2); // Default to 2024-2025

  const error = ref(null);
  const loading = ref(true);

  // Competition state (SB-835). `selectedMatchType` is a match_type name or
  // the string 'qualifying' — never a hardcoded id, and never derived from
  // the league's name.
  const competitions = ref([]);
  const selectedMatchType = ref('League');
  const competitionChips = computed(() =>
    competitionChipsFor(competitions.value)
  );

  // Coverage returned with the table: how much of it was played against
  // teams outside it.
  const coverage = ref(null);

  // QoP state
  const hasQopData = ref(false);
  const qopWeekOf = ref(null);

  // Playoff bracket state
  const bracketExists = ref(false);
  const showBracket = ref(false);

  // Only leagues worth offering for the season being viewed: active, or with
  // matches in it (SB-851). Kick Futsal is inactive and its 24 matches are
  // all 2025-2026, so it used to appear on every season and yield an empty
  // table on all but one of them.
  const fetchLeagues = async () => {
    if (!(await loadLeagues(selectedSeasonId.value))) return;
    // Already in display_order; a sub-league is not a chip (SB-1035,
    // SB-1039). A season change keeps the league while it is still offered.
    leagues.value = offeredLeagues.value;
    selectedLeagueId.value = defaultLeagueId(
      leagues.value,
      selectedLeagueId.value
    );
  };

  // A competition the next fetchCompetitions() should select, by match type
  // id — set when a child league (Flex) was asked for by id, from a team
  // card or a viewer's profile, and resolved to its parent + competition.
  let requestedMatchTypeId = null;

  // Select a league by id. A child league resolves to its parent division
  // with its competition queued: asking for "Flex" means Homegrown with the
  // Flex chip, since that is where its conferences now live (SB-1039).
  const selectLeague = leagueId => {
    const league = allLeagues.value.find(l => l.id === leagueId);
    const target = league?.parent_league_id ?? leagueId;
    if (league?.parent_league_id) {
      requestedMatchTypeId = league.match_type_id ?? null;
    }
    if (selectedLeagueId.value === target) {
      // Already on that division, so no watcher will fire; a queued
      // competition still has to be applied.
      if (requestedMatchTypeId !== null) refresh();
      return;
    }
    selectedLeagueId.value = target;
  };

  // Only the conferences of the selected division that have fixtures for
  // the season and age group being viewed (SB-1035), and of the selected
  // competition (SB-1039): Homegrown + Flex is the 13 Flex conferences,
  // Homegrown + League the regional and Pro Player Pathway conferences.
  // The combined view keeps the division's own conferences — its table is
  // a conference's teams across the competitions they play.
  //
  // Reconciles the selection: keep the current conference when it is still
  // offered; otherwise Northeast if present, else the first. A conference
  // asked for explicitly (a team card, a viewer's own team) that has no
  // fixtures at this age group falls through the same way — there is
  // nothing to show there, so nothing is lost by moving.
  const COMBINED_VIEWS = new Set(['qualifying', 'all']);

  // Several refreshes can overlap: on mount, setting the season and league
  // starts one before an address's conference and competition are applied
  // (SB-2178). Only the newest request may reconcile the selection; an older
  // list would move it off a conference the newer one offers.
  let divisionsRequestSeq = 0;
  let competitionsRequestSeq = 0;

  const fetchDivisions = async () => {
    const seq = ++divisionsRequestSeq;
    if (!selectedLeagueId.value) {
      divisions.value = [];
      selectedDivisionId.value = null;
      return;
    }
    try {
      const params = new URLSearchParams({
        league_id: selectedLeagueId.value,
      });
      if (selectedSeasonId.value)
        params.set('season_id', selectedSeasonId.value);
      if (selectedAgeGroupId.value)
        params.set('age_group_id', selectedAgeGroupId.value);
      if (
        selectedMatchType.value &&
        !COMBINED_VIEWS.has(selectedMatchType.value)
      )
        params.set('match_type', selectedMatchType.value);
      const data = await authStore.apiRequest(
        `${getApiBaseUrl()}/api/divisions/available?${params}`
      );
      if (seq !== divisionsRequestSeq) return; // superseded
      divisions.value = data;
    } catch (err) {
      if (seq !== divisionsRequestSeq) return;
      console.error('Error fetching divisions:', err);
      return;
    }

    if (divisions.value.some(d => d.id === selectedDivisionId.value)) return;
    const northeast = divisions.value.find(d => d.name === 'Northeast');
    selectedDivisionId.value = northeast?.id ?? divisions.value[0]?.id ?? null;
  };

  // Which competitions this division plays at this age group, across the
  // division and its child leagues (SB-1039): Homegrown at U15 is League and
  // Flex; at U13 it is League alone, so there is no control to show.
  const fetchCompetitions = async () => {
    const seq = ++competitionsRequestSeq;
    if (!selectedLeagueId.value) {
      competitions.value = [];
      return;
    }
    try {
      const params = new URLSearchParams({
        season_id: selectedSeasonId.value,
        age_group_id: selectedAgeGroupId.value,
        league_id: selectedLeagueId.value,
      });
      const data = await authStore.apiRequest(
        `${getApiBaseUrl()}/api/match-types/available?${params}`
      );
      if (seq !== competitionsRequestSeq) return; // superseded
      competitions.value = data;
    } catch (err) {
      if (seq !== competitionsRequestSeq) return;
      console.error('Error fetching competitions:', err);
      competitions.value = [];
    }

    // A competition asked for by id (a child league resolved in
    // selectLeague) wins when it is present. Otherwise keep the selection
    // only if this division still plays it, and fall back to the
    // division's own competition rather than leaving a filter set to
    // something with no matches.
    if (requestedMatchTypeId !== null) {
      const wanted = (competitions.value || []).find(
        c => c.id === requestedMatchTypeId
      );
      requestedMatchTypeId = null;
      if (wanted) {
        selectedMatchType.value = wanted.name;
        return;
      }
    }
    const values = new Set(competitionChips.value.map(c => c.value));
    if (!values.has(selectedMatchType.value)) {
      selectedMatchType.value = defaultMatchTypeFor(competitions.value);
    }
  };

  // Filters change in cascades — a division change re-reads competitions,
  // which can move the competition, which re-reads conferences, which can
  // move the conference — and each step is watched. Two guards keep that
  // honest: an identical request already in flight is not repeated, and
  // only the newest request's answer is shown.
  let tableRequestSeq = 0;
  let tableUrlInFlight = null;

  const fetchTableData = async () => {
    if (!selectedDivisionId.value) {
      // No conference offered for this selection: nothing to ask for, and
      // a table left over from another selection would be a lie.
      tableData.value = [];
      coverage.value = null;
      loading.value = false;
      return;
    }
    // match_type is sent explicitly. Omitting it let the API default to
    // League, so picking a Flex bracket asked for League matches in a
    // division that has none and rendered an empty table (SB-835).
    const url =
      `${getApiBaseUrl()}/api/table?season_id=${selectedSeasonId.value}` +
      `&age_group_id=${selectedAgeGroupId.value}` +
      `&division_id=${selectedDivisionId.value}` +
      `&match_type=${encodeURIComponent(selectedMatchType.value)}`;
    if (url === tableUrlInFlight) return;
    tableUrlInFlight = url;
    const seq = ++tableRequestSeq;

    loading.value = true;
    console.log('Fetching table data...', {
      seasonId: selectedSeasonId.value,
      ageGroupId: selectedAgeGroupId.value,
      divisionId: selectedDivisionId.value,
    });
    try {
      const data = await authStore.apiRequest(url);
      if (seq !== tableRequestSeq) return; // superseded by a newer request
      console.log('Table data received:', data);

      // Unwrap new response shape: { has_qop_data, qop_week_of, standings: [...] }
      if (data && typeof data === 'object' && 'standings' in data) {
        tableData.value = data.standings;
        hasQopData.value = data.has_qop_data ?? false;
        qopWeekOf.value = data.qop_week_of ?? null;
        coverage.value = data.coverage ?? null;
      } else {
        // Fallback for bare-array responses (backwards compat)
        tableData.value = data;
        hasQopData.value = false;
        qopWeekOf.value = null;
        coverage.value = null;
      }
      console.log('Table data set:', tableData.value);
    } catch (err) {
      if (seq !== tableRequestSeq) return;
      console.error('Error fetching table data:', err);
      error.value = err.message;
    } finally {
      if (tableUrlInFlight === url) tableUrlInFlight = null;
      if (seq === tableRequestSeq) loading.value = false;
    }
  };

  // The cascade in one place: competitions for the division, then the
  // conferences of the chosen competition, then the table.
  const refresh = async () => {
    // A conference list still on its way was asked for the selection before
    // this one. Retire it now, not when refresh asks again: it could land
    // while the competitions load, miss a conference just set from a link,
    // and move the viewer off it (SB-2178, SB-2268).
    divisionsRequestSeq += 1;
    await fetchCompetitions();
    await fetchDivisions();
    await fetchTableData();
  };

  const checkBracketExists = async () => {
    bracketExists.value = false;
    showBracket.value = false;
    if (
      !selectedLeagueId.value ||
      !selectedSeasonId.value ||
      !selectedAgeGroupId.value
    )
      return;
    try {
      const params = new URLSearchParams({
        league_id: selectedLeagueId.value,
        season_id: selectedSeasonId.value,
        age_group_id: selectedAgeGroupId.value,
      });
      const data = await authStore.apiRequest(
        `${getApiBaseUrl()}/api/playoffs/bracket?${params}`,
        { method: 'GET' }
      );
      bracketExists.value = Array.isArray(data) && data.length > 0;
    } catch {
      // Bracket check is non-critical — ignore errors
    }
  };

  // Declared before the cascade watcher so a season change re-reads the
  // divisions offered, and any resulting change cascades before the table
  // is asked for.
  watch(selectedSeasonId, async () => {
    await fetchLeagues();
  });

  // Division, season or age group: everything below them is re-read.
  watch([selectedLeagueId, selectedSeasonId, selectedAgeGroupId], async () => {
    await refresh();
    checkBracketExists();
  });

  // Competition: the conferences offered depend on it (Flex has its own),
  // so they are re-read before the table is.
  watch(selectedMatchType, async () => {
    await fetchDivisions();
    fetchTableData();
  });

  watch(selectedDivisionId, () => {
    fetchTableData();
  });

  return {
    tableData,
    ageGroups,
    loadAgeGroups,
    leagues,
    allLeagues,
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
  };
}
