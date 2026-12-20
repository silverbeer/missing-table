import { kickoffIso, localTime, scoreOrNull } from './matchEdit';

// Mirror the tournaments_announcement_check and TournamentCreate (SB-1797,
// SB-1973): up to 5 lines, each one line on a phone.
export const ANNOUNCEMENT_MAX = 160;
export const ANNOUNCEMENT_MAX_LINES = 5;

const lines = list => list.map(l => (l || '').trim()).filter(Boolean);

/** The stored text as a list. With none, one empty box to type into. */
export const announcementList = text => {
  const found = lines((text || '').split('\n'));
  return found.length ? found : [''];
};

/** The season that started last: the default for a new tournament. */
export const newestSeasonId = seasons =>
  [...(seasons || [])].sort(
    (a, b) => new Date(b.start_date) - new Date(a.start_date)
  )[0]?.id ?? null;

export const tournamentForm = (tournament, seasons) => ({
  name: tournament?.name || '',
  season_id: tournament
    ? (tournament.season_id ?? null)
    : newestSeasonId(seasons),
  start_date: tournament?.start_date || '',
  end_date: tournament?.end_date || '',
  location: tournament?.location || '',
  description: tournament?.description || '',
  announcements: announcementList(tournament?.announcement),
  age_group_ids: (tournament?.age_groups || []).map(ag => ag.id),
  is_active: tournament?.is_active ?? true,
});

export const tournamentPayload = ({ announcements, ...form }) => ({
  ...form,
  end_date: form.end_date || null,
  location: form.location || null,
  description: form.description || null,
  // Always sent: an empty text clears it on the server (SB-1797).
  announcement: lines(announcements).join('\n'),
});

/** A new match starts with what its tournament already says. */
export const tournamentMatchForm = (match, tournament) => {
  const ages = tournament?.age_groups || [];
  return {
    home_team_id: null,
    home_team_name: '',
    away_team_id: null,
    away_team_name: '',
    match_date: match?.match_date || '',
    kickoff_time: localTime(match?.scheduled_kickoff),
    tournament_round: match?.tournament_round || '',
    tournament_group: match?.tournament_group || '',
    age_group_id: ages.length === 1 ? ages[0].id : null,
    season_id: tournament?.season_id ?? null,
    home_score: match?.home_score ?? null,
    away_score: match?.away_score ?? null,
    home_penalty_score: match?.home_penalty_score ?? null,
    away_penalty_score: match?.away_penalty_score ?? null,
    match_status: match?.match_status || 'scheduled',
  };
};

/** Penalties only settle a draw. */
export const isDraw = form => {
  const home = scoreOrNull(form.home_score);
  return home !== null && home === scoreOrNull(form.away_score);
};

/** The other side at home, with everything that belongs to each side. */
export const swapSides = form => ({
  ...form,
  home_score: form.away_score,
  away_score: form.home_score,
  home_penalty_score: form.away_penalty_score,
  away_penalty_score: form.home_penalty_score,
});

const details = form => ({
  match_date: form.match_date,
  scheduled_kickoff: kickoffIso(form.match_date, form.kickoff_time),
  tournament_round: form.tournament_round || null,
  tournament_group: form.tournament_group || null,
  home_score: scoreOrNull(form.home_score),
  away_score: scoreOrNull(form.away_score),
  home_penalty_score: isDraw(form)
    ? scoreOrNull(form.home_penalty_score)
    : null,
  away_penalty_score: isDraw(form)
    ? scoreOrNull(form.away_penalty_score)
    : null,
  match_status: form.match_status,
});

export const tournamentMatchUpdate = (form, swapped) => ({
  ...details(form),
  ...(swapped && { swap_home_away: true }),
});

/** One field per side: a picked team, or the name of a new one (SB-817). */
const side = (form, which) =>
  form[`${which}_team_id`] != null
    ? { [`${which}_team_id`]: form[`${which}_team_id`] }
    : { [`${which}_team_name`]: form[`${which}_team_name`] };

export const newTournamentMatch = form => ({
  ...side(form, 'home'),
  ...side(form, 'away'),
  ...details(form),
  age_group_id: form.age_group_id,
  season_id: form.season_id,
});
