/**
 * The Monday-to-Sunday week `offset` weeks from the one holding `now`. The
 * match fetch, the heading and Match of the Week all read it, so they cannot
 * disagree about which week is on screen.
 */
export const weekBoundaries = (offset = 0, now = new Date()) => {
  const daysFromMonday = (now.getDay() + 6) % 7;
  const start = new Date(now);
  start.setDate(now.getDate() - daysFromMonday + offset * 7);
  start.setHours(0, 0, 0, 0);

  const end = new Date(start);
  end.setDate(start.getDate() + 6);
  end.setHours(23, 59, 59, 999);

  return {
    start_date: start.toISOString().split('T')[0],
    end_date: end.toISOString().split('T')[0],
    start,
    end,
  };
};

/** "Dec 14 - Dec 20, 2026" */
export const weekLabel = ({ start, end }) => {
  const short = date =>
    date.toLocaleDateString('en-US', { month: 'short', day: 'numeric' });
  return `${short(start)} - ${short(end)}, ${start.getFullYear()}`;
};
