/**
 * A conference's Fest day (SB-2102): every match of one age group, stage and
 * conference on one day — "U15 · Showcase · Northeast HG · Sat Dec 5". Posted
 * twice: the schedule before play, the results after. Pure functions only;
 * RenderDayCard.vue fetches, these shape, IgFestConferenceDay.vue draws.
 */
import { festKickoff } from './festCard';
import { leagueBadge } from './tournamentDays';
import { opponentInitials, scoresShootouts } from './festSchedule';
import { matchStage } from './tournamentStages';

/** Rows one 9:16 card holds; past it the card shows MAX - 1 and "+N more". */
export const CONFERENCE_DAY_MAX_ROWS = 10;

const FINAL = new Set(['completed', 'forfeit']);

const side = (m, s, conferenceId) => {
  const team = m[`${s}_team`] || {};
  const club = m[`${s}_team_club`] || {};
  const name = team.name || m[`${s}_team_name`] || 'TBD';
  return {
    name,
    logoUrl: club.logo_url || null,
    initials: opponentInitials(name),
    ours: (m[`${s}_team_conference_ids`] || []).includes(conferenceId),
  };
};

const hasScore = m => m.home_score != null && m.away_score != null;

/**
 * Matches → rows in kickoff order. A row's `score` is null until the match
 * has one: absent is never 0-0 (CLAUDE.md rule 2). `status` is final, live
 * or upcoming.
 */
export function conferenceDayRows(matches, conferenceId) {
  const rows = (matches || [])
    .filter(m => m && m.id != null)
    .map(m => {
      const scored = hasScore(m);
      const status = FINAL.has(m.match_status)
        ? 'final'
        : m.match_status === 'live'
          ? 'live'
          : 'upcoming';
      const pens =
        m.home_penalty_score != null && m.away_penalty_score != null
          ? `${m.home_penalty_score}–${m.away_penalty_score} ${
              // Worth points at Fest, so said as on the other cards (SB-2122).
              scoresShootouts(m) ? 'PK' : 'pens'
            }`
          : null;
      return {
        id: m.id,
        time: festKickoff(m).time || 'TBD',
        kickoff:
          Date.parse(m.scheduled_kickoff || '') || Number.MAX_SAFE_INTEGER,
        home: side(m, 'home', conferenceId),
        away: side(m, 'away', conferenceId),
        status: scored ? status : status === 'final' ? 'upcoming' : status,
        score: scored ? `${m.home_score}–${m.away_score}` : null,
        pens: scored ? pens : null,
      };
    });
  rows.sort((a, b) => a.kickoff - b.kickoff || a.id - b.id);
  return rows;
}

/** "SAT DEC 5" for a YYYY-MM-DD day (a date: no time zone). */
export function conferenceDayLabel(day) {
  const m = /^(\d{4})-(\d{2})-(\d{2})/.exec(String(day || ''));
  if (!m) return '';
  const d = new Date(Date.UTC(+m[1], +m[2] - 1, +m[3]));
  return d
    .toLocaleDateString('en-US', {
      weekday: 'short',
      month: 'short',
      day: 'numeric',
      timeZone: 'UTC',
    })
    .replace(',', '')
    .toUpperCase();
}

/**
 * The card's model. `mode` is preview (the schedule) or result (the
 * results). `conference` is `{id, name}`, `league` "Homegrown" / "Academy".
 */
export function conferenceDayCard(
  matches,
  { conference, league, anchor, mode = 'preview' } = {}
) {
  const all = conferenceDayRows(matches, conference?.id);
  if (!all.length) return null;
  let rows = all;
  let more = 0;
  if (all.length > CONFERENCE_DAY_MAX_ROWS) {
    rows = all.slice(0, CONFERENCE_DAY_MAX_ROWS - 1);
    more = all.length - rows.length;
  }
  const age = anchor?.age_group?.name || anchor?.age_group_name;
  const stage = matchStage(anchor || {})?.label || anchor?.stage_label || null;
  const result = mode === 'result';
  const played = all.filter(r => r.score).length;
  return {
    eyebrow: result ? 'Results' : 'Schedule',
    title: [age && age !== 'Unknown' ? age : null, stage]
      .filter(Boolean)
      .join(' · '),
    conference: [conference?.name, leagueBadge(league)]
      .filter(Boolean)
      .join(' '),
    day: conferenceDayLabel(anchor?.match_date),
    rows,
    more,
    mode: result ? 'result' : 'preview',
    // A results card states how much of the day it covers (rule 3).
    coverageText:
      result && played < all.length
        ? `${played} of ${all.length} matches played`
        : null,
  };
}
