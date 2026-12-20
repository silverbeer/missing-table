/** What a person types about a match, and what the API is sent (SB-2264). */

export const MATCH_STATUSES = {
  scheduled: 'Scheduled',
  live: 'Live',
  completed: 'Completed',
  postponed: 'Postponed',
  cancelled: 'Cancelled',
  forfeit: 'Forfeit',
};

const STATUS_TONES = {
  live: 'danger',
  in_progress: 'danger',
  completed: 'success',
  postponed: 'warning',
  cancelled: 'warning',
  forfeit: 'warning',
};
export const statusTone = status => STATUS_TONES[status] || 'neutral';
export const statusLabel = status =>
  status === 'in_progress' ? 'Live' : MATCH_STATUSES[status] || 'Unknown';

const pad = n => String(n).padStart(2, '0');

/** "14:30" on this device's clock, for a time box. Empty without a time. */
export const localTime = iso => {
  if (!iso) return '';
  const date = new Date(iso);
  return `${pad(date.getHours())}:${pad(date.getMinutes())}`;
};

/** The same day and time as the API stores it; null without both. */
export const kickoffIso = (day, time) =>
  day && time ? new Date(`${day}T${time}`).toISOString() : null;

/** A date as a date box wants it, on this device's calendar. */
export const dateInput = date =>
  `${date.getFullYear()}-${pad(date.getMonth() + 1)}-${pad(date.getDate())}`;

/** An empty box is "no score", which is not 0. */
export const scoreOrNull = value =>
  value === '' || value === null || value === undefined ? null : Number(value);

/** Why these two boxes cannot be saved, or null. */
export const scoreProblem = (home, away, { required = false } = {}) => {
  const missing = [home, away].filter(s => scoreOrNull(s) === null).length;
  if (required && missing) return 'Enter a score for both teams.';
  return missing === 1
    ? 'Enter a score for both teams, or leave both empty.'
    : null;
};

/**
 * The result, for a list. Older fixtures were stored as 0-0 before anyone
 * played them, so a scheduled 0-0 is not a result.
 */
export const resultText = match => {
  const { home_score: home, away_score: away, match_status: status } = match;
  if (scoreOrNull(home) === null || scoreOrNull(away) === null) return null;
  if (status === 'scheduled' && !home && !away) return null;
  return `${home} - ${away}`;
};

/** The edit form for a match that exists. */
export const matchForm = match => ({
  match_date: match.match_date,
  kickoff_time: localTime(match.scheduled_kickoff),
  home_team_id: match.home_team_id,
  away_team_id: match.away_team_id,
  home_score: match.home_score ?? null,
  away_score: match.away_score ?? null,
  match_type_id: match.match_type_id,
  season_id: match.season_id,
  age_group_id: match.age_group_id,
  division_id: match.division_id,
  match_status: match.match_status || 'scheduled',
  // '' = the match's own age group (SB-1444)
  home_age_group_id: match.home_age_group_id || '',
  away_age_group_id: match.away_age_group_id || '',
});

/**
 * What PATCH is sent. Null clears a score. A side's own age group is sent only
 * when its picker is on screen: left out, the API keeps what it has.
 */
export const matchPatch = (form, { playsAt = false } = {}) => {
  const { kickoff_time, home_age_group_id, away_age_group_id, ...rest } = form;
  return {
    ...rest,
    home_score: scoreOrNull(form.home_score),
    away_score: scoreOrNull(form.away_score),
    scheduled_kickoff: kickoffIso(form.match_date, kickoff_time),
    ...(playsAt && {
      home_age_group_id: home_age_group_id || null,
      away_age_group_id: away_age_group_id || null,
    }),
  };
};
