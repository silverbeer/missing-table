/** How many of a list match, or null while the list is not known. */
export const countWhere = (list, test) =>
  list ? list.filter(test).length : null;

/**
 * Why a record cannot be deleted, or null when it can. `count` is what still
 * hangs on it; null means nobody knows, so it is kept.
 */
export const whyKeep = (count, things) => {
  if (count === null) return `Can't tell yet whether it still has ${things}`;
  return count > 0 ? `It still has ${things}` : null;
};
