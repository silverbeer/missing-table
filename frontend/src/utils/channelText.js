/** What a notification channel's row says (SB-1605). Pure: no API, no Vue. */

/** Event ids in the server's order, whatever order they were ticked in. */
export const inEventOrder = (types, eventTypes) => {
  const order = eventTypes.map(e => e.id);
  const rank = t => (order.includes(t) ? order.indexOf(t) : order.length);
  return [...types].sort((a, b) => rank(a) - rank(b));
};

/** null = every event; [] = none. Never collapse the two. */
export const eventsSummary = (types, eventTypes) => {
  if (types === null || types === undefined) return 'Every match event';
  if (!types.length) return 'Nothing: no events are selected';
  const names = Object.fromEntries(eventTypes.map(e => [e.id, e.label]));
  return inEventOrder(types, eventTypes)
    .map(t => names[t] || t)
    .join(', ');
};

export const timeAgo = (iso, now = Date.now()) => {
  const seconds = Math.round((new Date(iso).getTime() - now) / 1000);
  if (Number.isNaN(seconds)) return '';
  const rtf = new Intl.RelativeTimeFormat('en', { numeric: 'auto' });
  const units = [
    ['day', 86400],
    ['hour', 3600],
    ['minute', 60],
  ];
  for (const [unit, size] of units) {
    if (Math.abs(seconds) >= size)
      return rtf.format(Math.round(seconds / size), unit);
  }
  return 'just now';
};

export const deliverySummary = (channel, now) => {
  if (!channel.last_delivery_known) return 'Delivery history unavailable';
  const last = channel.last_delivery;
  if (!last) return 'Nothing posted yet';
  const when = last.at ? ` ${timeAgo(last.at, now)}` : '';
  if (last.status === 'failed')
    return `Failed${when}${last.error ? `: ${last.error}` : ''}`;
  if (last.status === 'pending') return `Sending${when}`;
  return `Posted${when}`;
};
