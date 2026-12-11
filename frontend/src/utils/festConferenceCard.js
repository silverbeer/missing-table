/**
 * The Fest conference table Story (SB-2019): one league's conference-vs-
 * conference standings at an age group (SB-1971 data), with the team's own
 * conference picked out. Pure functions only; RenderConferenceTable.vue
 * fetches, these shape, IgFestConference.vue draws.
 */
import { dayChipParts, isDateKey, leagueBadge } from './tournamentDays';

/** Rows the 9:16 card holds before it trims. */
export const CONFERENCE_CARD_MAX_ROWS = 12;

/**
 * A match list's league for `teamId` ("Homegrown" / "Academy") → the
 * conference-standings `league` query value, or null when the team plays
 * in neither (no conference table exists for it).
 */
export function conferenceLeagueOf(matches, teamId) {
  for (const m of matches || []) {
    const league =
      m.home_team_id === teamId || m.home_team?.id === teamId
        ? m.home_team_league
        : m.away_team_id === teamId || m.away_team?.id === teamId
          ? m.away_team_league
          : null;
    if (league === 'Homegrown') return 'homegrown';
    if (league === 'Academy') return 'academy';
  }
  return null;
}

const signed = n => (n > 0 ? `+${n}` : String(n));

/**
 * Points per match for the card (SB-2112): the column the table is ranked by.
 * No counted match is no rate: an em dash, never 0.00.
 */
export const formatPpg = ppg =>
  ppg == null || Number.isNaN(Number(ppg)) ? '—' : Number(ppg).toFixed(2);

/**
 * "After Day 1 · Sat Dec 5" for a table cut off after that day (SB-2112);
 * "After Sat Dec 5" when the tournament's day number is unknown; null for
 * the table now, which says nothing.
 */
export function throughLabel(through, dayNumber = null) {
  if (!isDateKey(through)) return null;
  const { weekday, month, day } = dayChipParts(through);
  const date = `${weekday} ${month} ${day}`;
  return Number.isInteger(dayNumber) && dayNumber > 0
    ? `After Day ${dayNumber} · ${date}`
    : `After ${date}`;
}

/**
 * Standings `data` → the card's model, or null when there is no table to
 * show (no conference, or the team's conference is not in it).
 * `conferenceId` lights that conference instead of the team's (SB-2103).
 * `through` (YYYY-MM-DD) labels a table cut off after that day (SB-2112).
 *
 * Public copy says HG / AD, never the league's full name.
 */
export function conferenceCard(
  data,
  {
    ageGroup = null,
    league,
    conferenceId = null,
    allAges = false,
    through = null,
  } = {}
) {
  const all = data?.conferences || [];
  // The conference to light: a chosen one (SB-2103), else the team's own.
  const ours = conferenceId ?? data?.team_conference_id ?? null;
  if (!all.length || ours == null || !all.some(c => c.id === ours)) return null;

  const rows = all.map((c, i) => ({
    rank: i + 1,
    id: c.id,
    name: c.name,
    mp: c.mp,
    w: c.w,
    d: c.d,
    l: c.l,
    gd: signed(c.gd ?? 0),
    pts: c.pts,
    ppg: formatPpg(c.ppg),
    ours: c.id === ours,
  }));
  let shown = rows;
  if (rows.length > CONFERENCE_CARD_MAX_ROWS) {
    shown = rows.slice(0, CONFERENCE_CARD_MAX_ROWS);
    if (!shown.some(r => r.ours)) {
      shown = [
        ...rows.slice(0, CONFERENCE_CARD_MAX_ROWS - 1),
        rows.find(r => r.ours),
      ];
    }
  }

  const badge = leagueBadge(
    league === 'homegrown' ? 'Homegrown' : league === 'academy' ? 'Academy' : ''
  );
  const coverage = data?.coverage || {};
  // An aggregate states its denominator (CLAUDE.md rule 3).
  const coverageText =
    coverage.total != null && coverage.counted != null
      ? `From ${coverage.counted} of ${coverage.total} matches: those between two conferences`
      : null;

  return {
    title: [allAges ? 'All ages' : ageGroup, badge, 'Conferences']
      .filter(Boolean)
      .join(' '),
    rows: shown,
    // The table is ranked by PPM, so a fuller table can sit below a smaller one.
    rankedBy: 'Ranked by points per match',
    asOf: throughLabel(through, data?.through_day ?? null),
    oursName: rows.find(r => r.ours)?.name || null,
    coverageText,
  };
}
