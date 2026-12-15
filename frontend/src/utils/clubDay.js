/**
 * Club Day (SB-1953): one club's matches at a tournament on one day, across
 * every age group and stage — the "IFA today" / "IFA results" post. Pure
 * functions only: the view fetches `GET /api/tournaments/{id}/matches
 * ?club_id=&on_date=`, these shape it, and the Instagram card is the Team
 * Schedule card (IgFestSchedule, SB-1917) drawn with a club's day in it.
 */
import { festKickoff } from './festCard';
import { leagueBadge } from './tournamentDays';
import {
  opponentInitials,
  rowDensity,
  scheduleRecord,
  scheduleRows,
  schedulePhase,
} from './festSchedule';

/** Rows one card holds; past it the card shows MAX - 1 and "+N more". */
export const CLUB_DAY_MAX_ROWS = 8;

const clubOf = (match, side) => match?.[`${side}_team_club`]?.id ?? null;

/**
 * Which side of `match` is the club's: 'home', 'away', 'both' (two of its own
 * teams meet — no W/D/L for either) or null.
 */
export function clubSide(match, clubId) {
  const home = clubOf(match, 'home') === clubId;
  const away = clubOf(match, 'away') === clubId;
  if (home && away) return 'both';
  if (home) return 'home';
  if (away) return 'away';
  return null;
}

const ageOf = m => m?.age_group?.name || m?.age_group_name || null;

/**
 * One row per club match, kickoff order, shaped like `scheduleRows` so the
 * Team Schedule card draws it: the age group stands where a team's card puts
 * the date (`date`), and the stage is every row's sub line. A match between
 * two of the club's own teams keeps its score but has no result letter.
 */
export function clubDayRows(matches, clubId, tournamentLocation = null) {
  const rows = [];
  for (const m of matches || []) {
    const side = clubSide(m, clubId);
    if (!side) continue;
    const ours = side === 'away' ? m.away_team : m.home_team;
    const [row] = scheduleRows([m], ours?.id, tournamentLocation);
    if (!row) continue;
    const age = ageOf(m);
    const stage = m.stage_label || row.stage || null;
    // SB-1968: a club can field several teams at one age (IFA, IFA Academy,
    // IFA West), each in its own league's showcase. The row names the team
    // and the league so the card says which one played.
    const league = leagueBadge(
      side === 'away' ? m.away_team_league : m.home_team_league
    );
    const stageLine = [league, stage].filter(Boolean).join(' ') || null;
    const out = {
      ...row,
      day: '',
      date: age || '—',
      ageGroup: age,
      team: ours?.name || null,
      league,
      stage,
      stageLine,
      label: [ours?.name, stageLine].filter(Boolean).join(' · ') || null,
      stageKey: m.stage_key || '',
      isNext: false,
    };
    if (side === 'both') {
      const opp = m.away_team;
      out.vs = 'VS';
      out.opponent = {
        name: opp?.name || 'TBD',
        logoUrl: m.away_team_club?.logo_url || null,
        initials: opponentInitials(opp?.name),
      };
      if (out.result)
        out.result = { ...out.result, letter: '', internal: true };
    }
    rows.push(out);
  }
  // scheduleRows sorted each on its own; the day is sorted here.
  rows.sort((a, b) => kickoffKey(a, matches) - kickoffKey(b, matches));
  const next = rows.find(r => r.status !== 'final');
  if (next && rows.some(r => r.status === 'final')) next.isNext = true;
  return rows;
}

function kickoffKey(row, matches) {
  const m = (matches || []).find(x => x.id === row.id);
  const t = Date.parse(m?.scheduled_kickoff || '');
  return Number.isNaN(t) ? Number.MAX_SAFE_INTEGER - (m?.id ?? 0) : t;
}

/**
 * The view's sections: one per stage, in first-kickoff order, when the day
 * has more than one stage; else a single unheaded section.
 */
export function clubDaySections(rows) {
  const stages = [];
  const byStage = new Map();
  for (const r of rows || []) {
    const key = r.stageKey || r.stage || '';
    if (!byStage.has(key)) {
      byStage.set(key, { key, label: r.stage || 'Stage not set', rows: [] });
      stages.push(key);
    }
    byStage.get(key).rows.push(r);
  }
  const sections = stages.map(k => byStage.get(k));
  if (sections.length <= 1) {
    return [{ key: 'all', label: null, rows: [...(rows || [])] }];
  }
  return sections;
}

/** "WED DEC 2" for a YYYY-MM-DD day, in no time zone (it is a date). */
export function clubDayLabel(day) {
  const k = festKickoff({ match_date: day });
  return [k.day, k.date].filter(Boolean).join(' ');
}

/**
 * The record over the club's decided matches: a match between two of its own
 * teams is left out, since it is a win and a loss for the same club.
 */
export function clubDayRecord(rows) {
  return scheduleRecord((rows || []).filter(r => !r.result?.internal));
}

export function clubDayEyebrow(phase, rows) {
  if (phase === 'recap') return 'Day results';
  if (phase === 'progress') {
    const played = rows.filter(r => r.status === 'final').length;
    return `Day so far · ${played} of ${rows.length}`;
  }
  return rows.length === 1 ? 'Match day' : `Match day · ${rows.length} matches`;
}

/**
 * The Team Schedule card's `schedule` prop for a club's day. Over
 * CLUB_DAY_MAX_ROWS the card shows the first MAX - 1 and `more`.
 */
export function clubDaySchedule(rows, club, day) {
  const all = rows || [];
  const phase = schedulePhase(all);
  const fits = all.length <= CLUB_DAY_MAX_ROWS;
  const shown = fits ? all : all.slice(0, CLUB_DAY_MAX_ROWS - 1);
  return {
    teamName: club?.name || 'Club',
    teamLogoUrl: club?.logo_url || null,
    teamInitials: opponentInitials(club?.name),
    ageGroup: clubDayLabel(day),
    phase,
    eyebrow: clubDayEyebrow(phase, all),
    rows: shown,
    more: all.length - shown.length,
    record: clubDayRecord(all),
    finish: null,
    group: null,
    scorers: null,
    density: rowDensity(shown.length + (fits ? 0 : 1)),
  };
}

/** The club of a picked team (search result or a match side), or null. */
export function clubFromTeam(team) {
  if (team?.club_id == null) return null;
  return {
    id: team.club_id,
    name: team.club_name || team.name || '',
    logo_url: team.logo_url || null,
  };
}
