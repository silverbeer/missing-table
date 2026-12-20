import { computed, ref } from 'vue';
import { compareByColumn } from '../utils/standingsFormat';

/**
 * Column sorting for the league table (SB-427). No sort key means league
 * position, so the standings read as standings until asked otherwise.
 */
export function useTableSort(rows) {
  const sortKey = ref(null);
  const sortDir = ref('desc');

  // Stamp league position before any re-ordering, so the rank column keeps
  // showing where a team actually sits in the table.
  const rankedRows = computed(() =>
    rows.value.map((row, index) => ({ ...row, standingsRank: index + 1 }))
  );

  const sortedRows = computed(() => {
    if (!sortKey.value) return rankedRows.value;
    const direction = sortDir.value === 'asc' ? 1 : -1;
    // Ties fall back to league position, so equal rows never shuffle.
    return [...rankedRows.value].sort((a, b) =>
      compareByColumn(a, b, sortKey.value, direction)
    );
  });

  // desc (answers "who has the most") -> asc -> back to league position.
  const toggleSort = key => {
    if (sortKey.value !== key) {
      sortKey.value = key;
      sortDir.value = 'desc';
    } else if (sortDir.value === 'desc') {
      sortDir.value = 'asc';
    } else {
      sortKey.value = null;
      sortDir.value = 'desc';
    }
  };

  const ariaSort = key => {
    if (sortKey.value !== key) return 'none';
    return sortDir.value === 'asc' ? 'ascending' : 'descending';
  };

  const sortCaret = key => {
    if (sortKey.value !== key) return '';
    return sortDir.value === 'asc' ? ' ▲' : ' ▼';
  };

  return { sortedRows, toggleSort, ariaSort, sortCaret };
}
