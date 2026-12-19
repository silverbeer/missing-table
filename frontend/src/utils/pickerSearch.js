/**
 * Text search for the club and team pickers (SB-2230).
 *
 * Every typed word has to appear somewhere in the text, in any order, so
 * "albion u15" and "u15 albion" find the same teams. Case and accents are
 * ignored: nobody types the é in "CF Montréal".
 */
export const normalise = text =>
  String(text ?? '')
    .normalize('NFD')
    .replace(/[\u0300-\u036f]/g, '')
    .toLowerCase()
    .trim();

/**
 * The items matching `query`, those whose name starts with it first. The given
 * order is kept otherwise. `textOf` is everything searchable about an item.
 */
export const searchItems = (
  items,
  query,
  { textOf = item => item.name, nameOf = item => item.name } = {}
) => {
  const q = normalise(query);
  if (!q) return [...items];
  const words = q.split(/\s+/);
  const found = items.filter(item => {
    const text = normalise(textOf(item));
    return words.every(word => text.includes(word));
  });
  const leads = item => normalise(nameOf(item)).startsWith(q);
  return [...found.filter(leads), ...found.filter(item => !leads(item))];
};

/** '' and null both mean nothing is chosen: form defaults use either. */
export const isEmptyId = id => id == null || id === '';

/** Ids arrive as numbers or, from some forms, numeric strings. */
export const sameId = (a, b) =>
  !isEmptyId(a) && !isEmptyId(b) && String(a) === String(b);

/**
 * The first `max` items. A chosen item past the cut is moved to the top, so an
 * opened list always contains what is selected.
 */
export const capOptions = (items, max, selectedId) => {
  const shown = items.slice(0, max);
  if (isEmptyId(selectedId) || shown.some(i => sameId(i.id, selectedId))) {
    return shown;
  }
  const selected = items.find(i => sameId(i.id, selectedId));
  return selected ? [selected, ...shown.slice(0, max - 1)] : shown;
};
