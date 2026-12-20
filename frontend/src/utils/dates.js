/** When something happened, for lists. An absent date is "—", never today. */

const valid = iso => {
  const date = new Date(iso || '');
  return Number.isNaN(date.getTime()) ? null : date;
};

/** The date and the time, as the reader's browser writes them. */
export const dateTime = iso => valid(iso)?.toLocaleString() ?? '—';

/** "Dec 2, 2026" */
export const dayMonthYear = iso =>
  valid(iso)?.toLocaleDateString('en-US', {
    month: 'short',
    day: 'numeric',
    year: 'numeric',
  }) ?? '—';

/** "Dec 2, 2026" for a day without a time, such as a match date. */
export const calendarDay = day => (day ? dayMonthYear(`${day}T00:00:00`) : '—');

/** "2:30 PM" on this device's clock. */
export const clock = iso =>
  valid(iso)?.toLocaleTimeString('en-US', {
    hour: 'numeric',
    minute: '2-digit',
  }) ?? '—';
