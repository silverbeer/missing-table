/**
 * Tournament matches composable (SB-1749).
 *
 * Owns how the Tournaments page gets a tournament's matches, and the one
 * decision behind it — the scale switch:
 *
 * - **Small** (up to LARGE_TOURNAMENT_MATCH_THRESHOLD matches): one call to
 *   `GET /api/tournaments/{id}`, every match in the response. Unchanged.
 * - **Large** (more than that — MLS NEXT Fest is ~2,400): one response cannot
 *   hold it, so matches are paged and filtered server-side. An age group is
 *   always selected and a page is never more than TOURNAMENT_PAGE_SIZE rows.
 *
 * Backend endpoints (large mode):
 *   GET /api/tournaments/{id}/matches?age_group_id=&group=&round=&on_date=
 *        &conference_id=&limit=&offset=
 *        → { matches, total, limit, offset }
 *   GET /api/tournaments/{id}/filters?age_group_id=&on_date=
 *        → { facets_available, age_groups: [{ id, name, matches, matches_on_date }],
 *            groups: [{ key, division, label, matches }] | null,
 *            days: [{ date, count }], conferences: [{ id, name, league,
 *            team_count }], unplaced: { count, total } | null, today }
 *
 * Day and conference (SB-1865): a large tournament is read one day at a time
 * once the server lists its days, and can be narrowed to one conference. An
 * API without `days` / `conferences` leaves both off — the list is then the
 * whole age group, exactly as before.
 *
 * The filters are decoration on the list: when that request fails, or the
 * server cannot count (`matches: null`, `groups: null`), the list still loads
 * and the controls show no numbers — unknown is not zero.
 *
 * Not a singleton: each caller gets its own state.
 */

import { ref, computed } from 'vue';
import { useAuthStore } from '../stores/auth';
import { getApiBaseUrl } from '../config/api';
import { localDateKey } from '../utils/tournamentStatus';
import {
  dateKeyInZone,
  groupsForConference,
  isDateKey,
  pickDefaultDay,
  venueTimeZone,
} from '../utils/tournamentDays';

// The scale switch. A tournament with more matches than this is "large".
export const LARGE_TOURNAMENT_MATCH_THRESHOLD = 300;

// Rows per request in large mode. The API caps a page at 500. Must equal the
// API's default page size (DEFAULT_LIMIT in backend/dao/tournament_filters.py):
// only pages of that size, at a multiple of it, are cached by the server.
export const TOURNAMENT_PAGE_SIZE = 200;

// A group is a group-stage pool, and the Group control's counts are counts of
// group-stage matches. The API treats `group` and `round` as independent, so
// a Group filter is sent with this round to make the list what was counted.
export const GROUP_FILTER_ROUND = 'group_stage';

/** True when the tournament's exact `match_count` puts it past the switch. */
export function isLargeTournament(tournament) {
  return Number(tournament?.match_count) > LARGE_TOURNAMENT_MATCH_THRESHOLD;
}

/**
 * The age group a large tournament opens on: the first one playing today,
 * else the first with any matches, else the first listed. `matches: null`
 * (not counted) is not "no matches", so it does not rule an age group out.
 */
export function pickDefaultAgeGroupId(ageGroups) {
  const list = ageGroups || [];
  const today = list.find(ag => ag.matches_on_date > 0);
  if (today) return today.id;
  const withMatches = list.find(ag => ag.matches == null || ag.matches > 0);
  return (withMatches ?? list[0])?.id ?? null;
}

export function useTournamentMatches() {
  const authStore = useAuthStore();

  // The tournament with its loaded matches: the whole list in small mode, the
  // pages loaded so far in large mode. Null until the first load.
  const tournament = ref(null);
  const isLarge = ref(false);

  // ── large mode only ──
  const ageGroups = ref([]);
  // null = unknown (do not offer the control); [] = this age has no groups.
  const groups = ref(null);
  const selectedAgeGroupId = ref(null);
  const selectedGroup = ref(null);
  // [{ date, count }] ascending; null = the API does not list days, so the
  // list is not narrowed to one.
  const days = ref(null);
  // [{ id, name, league, team_count }]; null = unknown (no control).
  const conferences = ref(null);
  // { count, total } of teams with no known conference; null = not known,
  // which is never shown as 0.
  const unplaced = ref(null);
  // The server's venue day (`today` on the filters response); null until it
  // says. The server knows one venue, so a tournament whose own zone is known
  // uses that zone's date instead — see `today` below.
  const serverToday = ref(null);
  // The open tournament's venue zone, read off its summary.
  const zone = ref(null);
  // Today where the tournament is played: its own zone's date, else the
  // server's, else the browser's.
  const today = () =>
    dateKeyInZone(zone.value) ?? serverToday.value ?? localDateKey();
  const venueToday = computed(() =>
    zone.value || serverToday.value ? today() : null
  );
  const selectedDay = ref(null);
  const selectedConferenceId = ref(null);
  // Exact number of matches the current filters select; null until known.
  const total = ref(null);
  const pageLoading = ref(false);
  const loadingMore = ref(false);
  const pageError = ref(null);

  // Bumped on every tournament load and every filter change, so an answer
  // that arrives for something the visitor has already left is dropped.
  let loadSeq = 0;
  let pageSeq = 0;
  // Filters answers have their own sequence: a page reload (a conference or
  // group change) must not throw away facets that are still for the same
  // age group and day.
  let filtersSeq = 0;
  // Loads that have not settled, and the tournament the latest one asked for.
  // While either disagrees with what is on screen, `tournament` is not the
  // tournament the visitor selected and must not be refreshed.
  let loadsInFlight = 0;
  let wantedId = null;

  const get = url => authStore.apiRequest(url, { method: 'GET' });

  const loadedCount = computed(() => tournament.value?.matches?.length ?? 0);
  const hasMore = computed(
    () =>
      isLarge.value && total.value != null && loadedCount.value < total.value
  );

  const fetchPage = (id, offset) => {
    const params = new URLSearchParams();
    if (selectedAgeGroupId.value != null) {
      params.set('age_group_id', selectedAgeGroupId.value);
    }
    if (selectedGroup.value != null) {
      params.set('group', selectedGroup.value);
      params.set('round', GROUP_FILTER_ROUND);
    }
    if (selectedDay.value) params.set('on_date', selectedDay.value);
    if (selectedConferenceId.value != null) {
      params.set('conference_id', selectedConferenceId.value);
    }
    params.set('limit', TOURNAMENT_PAGE_SIZE);
    params.set('offset', offset);
    return get(`${getApiBaseUrl()}/api/tournaments/${id}/matches?${params}`);
  };

  // Never throws: a failed filters request resolves to null. `onDate` is the
  // day the age groups' `matches_on_date` counts; today when none is open.
  const fetchFilters = async (id, ageGroupId, onDate = null) => {
    const params = new URLSearchParams();
    if (ageGroupId != null) params.set('age_group_id', ageGroupId);
    params.set('on_date', onDate || today());
    try {
      return await get(
        `${getApiBaseUrl()}/api/tournaments/${id}/filters?${params}`
      );
    } catch (err) {
      console.error('Error fetching tournament filters:', err);
      return null;
    }
  };

  // `keepGroups`: an answer without groups (failed, or not counted) leaves
  // the groups already known in place instead of making them unknown.
  const applyFilters = (
    data,
    { fallbackAgeGroups = null, keepGroups = false } = {}
  ) => {
    if (Array.isArray(data?.age_groups) && data.age_groups.length > 0) {
      ageGroups.value = data.age_groups;
    } else if (fallbackAgeGroups) {
      // No counts: `matches` stays null, never 0.
      ageGroups.value = fallbackAgeGroups.map(ag => ({
        id: ag.id,
        name: ag.name,
        matches: null,
        matches_on_date: null,
      }));
    }
    if (Array.isArray(data?.groups)) groups.value = data.groups;
    else if (!keepGroups) groups.value = null;
    // A failed request (no answer) leaves the day and conference facets as
    // they were; an answer without them means the API does not offer them.
    if (data == null && keepGroups) return;
    days.value = Array.isArray(data?.days)
      ? data.days.filter(d => isDateKey(d?.date))
      : null;
    conferences.value = Array.isArray(data?.conferences)
      ? data.conferences
      : null;
    unplaced.value =
      data?.unplaced && typeof data.unplaced.count === 'number'
        ? data.unplaced
        : null;
    if (isDateKey(data?.today)) serverToday.value = data.today;
  };

  // The groups the Group control offers: a chosen conference narrows them
  // to its side (SB-1753).
  const offeredGroups = () =>
    groupsForConference(
      groups.value,
      (conferences.value || []).find(c => c.id === selectedConferenceId.value)
    );

  // After the facets change, drop any selection they no longer offer: a day
  // this age does not play, a conference or group it does not have. Returns
  // true when the page on screen no longer matches the selection.
  const reconcile = () => {
    let changed = false;
    const day = pickDefaultDay(days.value, today(), selectedDay.value);
    if (day !== selectedDay.value) {
      selectedDay.value = day;
      changed = true;
    }
    if (
      selectedConferenceId.value != null &&
      !(conferences.value || []).some(c => c.id === selectedConferenceId.value)
    ) {
      selectedConferenceId.value = null;
      changed = true;
    }
    if (
      selectedGroup.value != null &&
      !(offeredGroups() || []).some(g => g.key === selectedGroup.value)
    ) {
      selectedGroup.value = null;
      changed = true;
    }
    return changed;
  };

  const setMatches = matches => {
    tournament.value = { ...tournament.value, matches };
  };

  /**
   * Load a tournament. `summary` is its row from `GET /api/tournaments` —
   * `match_count` decides the mode, and in large mode it is also the header
   * (name, dates, age groups), since the detail endpoint is never called.
   * Throws when the matches cannot be loaded.
   *
   * `wanted`: { day, ageGroupId, conferenceId, group } from a link. Each is
   * honoured when the tournament offers it, and quietly dropped when not.
   */
  const load = async (summary, wanted = {}) => {
    wantedId = summary.id;
    loadsInFlight += 1;
    try {
      await loadTournament(summary, wanted || {});
    } finally {
      loadsInFlight -= 1;
    }
  };

  const loadTournament = async (summary, wanted) => {
    const seq = ++loadSeq;
    pageSeq += 1;
    filtersSeq += 1;
    const id = summary.id;
    zone.value = venueTimeZone(summary);
    const large = isLargeTournament(summary);

    if (!large) {
      const data = await get(`${getApiBaseUrl()}/api/tournaments/${id}`);
      if (seq !== loadSeq) return;
      isLarge.value = false;
      ageGroups.value = [];
      groups.value = null;
      selectedAgeGroupId.value = null;
      selectedGroup.value = null;
      days.value = null;
      conferences.value = null;
      unplaced.value = null;
      selectedDay.value = null;
      selectedConferenceId.value = null;
      total.value = null;
      pageError.value = null;
      pageLoading.value = false;
      tournament.value = data;
      return;
    }

    const all = await fetchFilters(id, null);
    if (seq !== loadSeq) return;
    // Filters failed or came back empty: the tournament's own age groups
    // still make the Age Group control possible.
    applyFilters(all, { fallbackAgeGroups: summary.age_groups || [] });
    selectedAgeGroupId.value = ageGroups.value.some(
      ag => ag.id === wanted.ageGroupId
    )
      ? wanted.ageGroupId
      : pickDefaultAgeGroupId(ageGroups.value);
    // That answer's groups span every age; the scoped one below replaces it.
    groups.value = null;
    // A first guess at the day from every age's days, so the page and the
    // scoped filters can be asked for together; corrected below if this age
    // does not play it.
    selectedDay.value = pickDefaultDay(days.value, today(), wanted.day);
    selectedConferenceId.value = wanted.conferenceId ?? null;
    selectedGroup.value = wanted.group ?? null;

    const [scoped, page] = await Promise.all([
      fetchFilters(id, selectedAgeGroupId.value, selectedDay.value),
      fetchPage(id, 0),
    ]);
    if (seq !== loadSeq) return;
    applyFilters(scoped);
    const dayAsked = selectedDay.value;
    const stale = reconcile();
    isLarge.value = true;
    pageError.value = null;
    pageLoading.value = false;
    total.value = page?.total ?? null;
    tournament.value = { ...summary, matches: page?.matches ?? [] };
    if (stale) await settle(dayAsked);
  };

  // First page for the current filters, replacing what is on screen.
  const reloadPage = async () => {
    const id = tournament.value?.id;
    if (id == null) return;
    const seq = ++pageSeq;
    pageLoading.value = true;
    pageError.value = null;
    total.value = null;
    // The rows on screen belong to the previous filter.
    setMatches([]);
    try {
      const page = await fetchPage(id, 0);
      if (seq !== pageSeq) return;
      total.value = page?.total ?? null;
      setMatches(page?.matches ?? []);
    } catch (err) {
      if (seq !== pageSeq) return;
      console.error('Error fetching tournament matches:', err);
      pageError.value = 'Could not load these matches.';
    } finally {
      if (seq === pageSeq) pageLoading.value = false;
    }
  };

  // Groups already known survive an answer that has none to give: after an
  // age-group change they were cleared and stay unknown, and on a refresh the
  // Group control stays on screen — a group may be selected, and hiding the
  // control would leave the list narrowed with nothing to clear it.
  // Resolves true when the answer was applied.
  // Dropped only when a newer filters request has gone out, or the age group
  // or day it was for is no longer the one selected.
  const reloadFilters = async () => {
    const id = tournament.value?.id;
    if (id == null) return false;
    const seq = ++filtersSeq;
    const ageGroupId = selectedAgeGroupId.value;
    const day = selectedDay.value;
    const data = await fetchFilters(id, ageGroupId, day);
    if (
      seq !== filtersSeq ||
      ageGroupId !== selectedAgeGroupId.value ||
      day !== selectedDay.value
    ) {
      return false;
    }
    if (tournament.value?.id !== id) return false;
    applyFilters(data, { keepGroups: true });
    return true;
  };

  // After `reconcile()` dropped part of the selection: ask again for what
  // changed. A different day means the facets on screen were counted for the
  // old day, so they are asked for again too — once; `days` does not depend
  // on the day asked for, so the day cannot move twice.
  const settle = async dayAsked => {
    if (selectedDay.value === dayAsked) {
      await reloadPage();
      return;
    }
    const [, applied] = await Promise.all([reloadPage(), reloadFilters()]);
    if (applied && reconcile()) await reloadPage();
  };

  // Page and filters together; when the new facets drop part of the
  // selection, the page is asked for again with what is left.
  const reloadBoth = async () => {
    const dayAsked = selectedDay.value;
    const [, applied] = await Promise.all([reloadPage(), reloadFilters()]);
    if (applied && reconcile()) await settle(dayAsked);
  };

  const setAgeGroup = async ageGroupId => {
    if (!isLarge.value || ageGroupId === selectedAgeGroupId.value) return;
    selectedAgeGroupId.value = ageGroupId;
    selectedGroup.value = null;
    // The old age's groups are not this age's; unknown until they arrive.
    groups.value = null;
    await reloadBoth();
  };

  const setGroup = async groupKey => {
    const next = groupKey || null;
    if (!isLarge.value || next === selectedGroup.value) return;
    selectedGroup.value = next;
    await reloadPage();
  };

  // A day the age does not play stays selectable from a link only until the
  // facets say otherwise; the list for it is simply empty meanwhile.
  const setDay = async day => {
    if (!isLarge.value || !isDateKey(day) || day === selectedDay.value) return;
    selectedDay.value = day;
    await Promise.all([reloadPage(), reloadFilters()]);
  };

  const setConference = async conferenceId => {
    const next = conferenceId ?? null;
    if (!isLarge.value || next === selectedConferenceId.value) return;
    selectedConferenceId.value = next;
    // A group on the other side of the new conference goes with it.
    if (
      selectedGroup.value != null &&
      !(offeredGroups() || []).some(g => g.key === selectedGroup.value)
    ) {
      selectedGroup.value = null;
    }
    await reloadPage();
  };

  /**
   * Put the whole selection back at once — back / forward to a URL. Values
   * the tournament does not offer are dropped once its facets say so.
   */
  const applyView = async ({
    day = null,
    ageGroupId = null,
    conferenceId = null,
    group = null,
  } = {}) => {
    if (!isLarge.value) return;
    const age = ageGroups.value.some(ag => ag.id === ageGroupId)
      ? ageGroupId
      : selectedAgeGroupId.value;
    const ageChanged = age !== selectedAgeGroupId.value;
    if (
      !ageChanged &&
      (day ?? selectedDay.value) === selectedDay.value &&
      conferenceId === selectedConferenceId.value &&
      group === selectedGroup.value
    ) {
      return;
    }
    selectedAgeGroupId.value = age;
    if (day) selectedDay.value = day;
    selectedConferenceId.value = conferenceId;
    selectedGroup.value = group;
    if (ageChanged) groups.value = null;
    await reloadBoth();
  };

  const loadMore = async () => {
    const id = tournament.value?.id;
    if (id == null || !hasMore.value || loadingMore.value) return;
    const seq = pageSeq;
    loadingMore.value = true;
    pageError.value = null;
    try {
      const page = await fetchPage(id, loadedCount.value);
      if (seq !== pageSeq) return;
      const seen = new Set(tournament.value.matches.map(m => m.id));
      total.value = page?.total ?? total.value;
      setMatches([
        ...tournament.value.matches,
        ...(page?.matches ?? []).filter(m => !seen.has(m.id)),
      ]);
    } catch (err) {
      if (seq !== pageSeq) return;
      console.error('Error fetching more tournament matches:', err);
      pageError.value = 'Could not load more matches.';
    } finally {
      loadingMore.value = false;
    }
  };

  /**
   * Refetch what is on screen without disturbing it: the detail in small
   * mode, the pages already loaded in large mode. Throws on failure and
   * leaves the current rows in place.
   *
   * Does nothing while a tournament is loading, or when the last one asked
   * for is not the one on screen: `tournament` is then the previous
   * selection, and refetching it would put it back under the new one.
   */
  const refresh = async () => {
    const id = tournament.value?.id;
    if (id == null || loadsInFlight > 0 || id !== wantedId) return;
    const seq = loadSeq;
    // Still the tournament that was fetched, with no load started since.
    const current = () =>
      seq === loadSeq &&
      loadsInFlight === 0 &&
      wantedId === id &&
      tournament.value?.id === id;
    if (!isLarge.value) {
      const data = await get(`${getApiBaseUrl()}/api/tournaments/${id}`);
      if (current()) tournament.value = data;
      return;
    }
    const pSeq = pageSeq;
    const wanted = Math.max(loadedCount.value, 1);
    const rows = [];
    let newTotal = total.value;
    for (let offset = 0; offset < wanted; offset += TOURNAMENT_PAGE_SIZE) {
      const page = await fetchPage(id, offset);
      if (!current() || pSeq !== pageSeq) return;
      newTotal = page?.total ?? newTotal;
      rows.push(...(page?.matches ?? []));
      if (rows.length >= (newTotal ?? 0)) break;
    }
    total.value = newTotal;
    setMatches(rows);
    reloadFilters();
  };

  return {
    tournament,
    isLarge,
    ageGroups,
    groups,
    selectedAgeGroupId,
    selectedGroup,
    days,
    conferences,
    unplaced,
    venueToday,
    selectedDay,
    selectedConferenceId,
    total,
    loadedCount,
    hasMore,
    pageLoading,
    loadingMore,
    pageError,
    load,
    refresh,
    reloadPage,
    setAgeGroup,
    setGroup,
    setDay,
    setConference,
    applyView,
    loadMore,
  };
}
