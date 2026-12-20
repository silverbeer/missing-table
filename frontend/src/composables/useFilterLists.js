import { computed } from 'vue';
import { useReferenceList } from '@/composables/useReferenceList';
import {
  byName,
  currentSeason,
  newestFirst,
  topLeagues,
} from '@/utils/referenceLists';

/**
 * The lists behind the Table, Matches and Tournaments filters (SB-2268). Each
 * screen used to load and sort its own copy. Choosing what is selected stays
 * with the screen: their rules differ, on purpose.
 *
 * A failed load keeps what was there and returns false; the error is logged.
 */

/** Seasons, newest first. `load` resolves to the current season, or null. */
export function useSeasons() {
  const { list, load: fetch } = useReferenceList('seasons');
  const seasons = computed(() => newestFirst(list.value));
  const load = async () => ((await fetch()) ? currentSeason(list.value) : null);
  return { seasons, load };
}

/** Age groups by name. `load` resolves to whether they arrived. */
export function useAgeGroups() {
  const { list, load } = useReferenceList('age-groups');
  const ageGroups = computed(() => byName(list.value));
  return { ageGroups, load };
}

/**
 * The leagues worth offering for a season: active, or with matches in it
 * (SB-851). `leagues` is every one, sub-leagues included, for working out a
 * match's competition; `offered` only those shown as a choice.
 */
export function useLeagues() {
  const { list, load: fetch } = useReferenceList('leagues/available');
  const leagues = computed(() => list.value || []);
  const offered = computed(() => topLeagues(list.value));
  const load = seasonId =>
    fetch(new URLSearchParams({ season_id: seasonId ?? '' }));
  return { leagues, offered, load };
}
