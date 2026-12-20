/** "34'" or "45+2'" for a match event; blank when no minute was recorded. */
export function formatMinute(event) {
  if (!event.match_minute) return '';
  return event.extra_time
    ? `${event.match_minute}+${event.extra_time}'`
    : `${event.match_minute}'`;
}
