/** "45'", "45+3'", or "—" when nobody logged the minute. */
export const goalMinute = ({ match_minute: minute, extra_time: extra }) => {
  if (minute === null || minute === undefined) return '—';
  return extra ? `${minute}+${extra}'` : `${minute}'`;
};

export const goalFixture = goal =>
  `${goal?.match?.home_team?.name || 'Unknown'} vs ${goal?.match?.away_team?.name || 'Unknown'}`;

/**
 * What an edit sends: only what changed. An emptied box is left out, because
 * the server reads a missing value as "leave it".
 */
export const goalChanges = (form, goal) =>
  Object.fromEntries(
    ['match_minute', 'extra_time', 'player_name']
      .map(key => [key, form[key]])
      .filter(
        ([key, value]) => value !== null && value !== '' && value !== goal[key]
      )
  );
