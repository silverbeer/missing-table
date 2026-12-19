/**
 * Drive ClubCombobox and TeamCombobox in a screen's tests (SB-2230).
 * `testid` is the one the screen gives the picker.
 */
const inputOf = (wrapper, testid) =>
  wrapper.get(`[data-testid="${testid}"] input[role="combobox"]`);

const rowsOf = (wrapper, testid) =>
  wrapper.get(`[data-testid="${testid}"]`).findAll('[role="option"]');

/** Open the list, optionally searching, and return its rows. */
export const openPicker = async (wrapper, testid, search = '') => {
  const input = inputOf(wrapper, testid);
  await input.trigger('focus');
  if (search) await input.setValue(search);
  return rowsOf(wrapper, testid);
};

/** Pick the first row whose text contains `text`, searching for it. */
export const pickOption = async (wrapper, testid, text) => {
  const rows = await openPicker(wrapper, testid, text);
  const row = rows.find(r => r.text().includes(text));
  if (!row) throw new Error(`No "${text}" in ${testid}`);
  await row.trigger('mousedown');
  await inputOf(wrapper, testid).trigger('blur');
};

/** What the picker shows as chosen. */
export const pickedText = (wrapper, testid) =>
  inputOf(wrapper, testid).element.value;
