import { computed, ref, watch } from 'vue';

const byName = (a, b) => a.localeCompare(b);

/**
 * One age group and one group of a tournament's matches, for the views that
 * draw a single bracket or a single table at a time.
 *
 * @param {import('vue').Ref<Array>} matches - every loaded match
 * @param {(match: object) => boolean} belongs - is it one of this view's rounds
 * @param {(a: string, b: string) => number} [compareGroups]
 */
export function useRoundPicker(matches, belongs, compareGroups = byName) {
  const ageGroupId = ref(null);
  const group = ref(null);

  const rows = computed(() => matches.value.filter(belongs));
  const isOffered = computed(() => rows.value.length > 0);

  const ageGroups = computed(() => {
    const seen = new Map();
    for (const m of rows.value) {
      if (m.age_group) seen.set(m.age_group.id, m.age_group);
    }
    return [...seen.values()].sort((a, b) => a.name.localeCompare(b.name));
  });
  const atAge = computed(() =>
    ageGroupId.value == null
      ? rows.value
      : rows.value.filter(m => m.age_group?.id === ageGroupId.value)
  );
  const groups = computed(() =>
    [...new Set(atAge.value.map(m => m.tournament_group).filter(Boolean))].sort(
      compareGroups
    )
  );
  const shown = computed(() =>
    group.value == null
      ? atAge.value
      : atAge.value.filter(m => m.tournament_group === group.value)
  );

  // The first of each, until the viewer picks; and again when what they picked
  // is not here (another age group, or another tournament).
  watch(
    matches,
    () => {
      if (!isOffered.value) return;
      if (!ageGroups.value.some(ag => ag.id === ageGroupId.value)) {
        ageGroupId.value = ageGroups.value[0]?.id ?? null;
      }
    },
    { immediate: true }
  );
  watch(
    groups,
    offered => {
      if (isOffered.value && !offered.includes(group.value)) {
        group.value = offered[0] ?? null;
      }
    },
    { immediate: true }
  );

  return { isOffered, ageGroups, ageGroupId, groups, group, matches: shown };
}
